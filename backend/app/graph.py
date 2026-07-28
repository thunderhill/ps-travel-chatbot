"""LangGraph orchestration: Router, Booking Status, Disruption, Policy,
Escalation, Input Guardrail, Output Guardrail — 7 agents total.

Flow:
  START -> input_guardrail -> [blocked -> END]
                            -> router -> (booking_status? -> disruption? -> policy?)
                                      -> (escalation?)
                                      -> responder -> output_guardrail -> END

Each specialist node appends to `trace` (what the visualization panel
renders) and `facts` (what the responder and output guardrail check
against).
"""
import asyncio
import json
import re
import time
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.config import get_client, model_eval, model_fast, model_main
from app.guardrails.input_guardrail import run_input_guardrail
from app.guardrails.output_guardrail import run_output_guardrail
from app.mcp_client import MCPToolClient
from app.observability import record_call
from app.prompts import (
    ESCALATION_SYSTEM,
    EVAL_SYSTEM,
    RESOLVE_BOOKING_SYSTEM,
    RESPONDER_SYSTEM,
    ROUTER_SYSTEM,
)

_BOOKING_ID_RE = re.compile(r"\bBK\d{2,6}\b", re.IGNORECASE)


class ChatState(TypedDict, total=False):
    customer_id: str
    history: list[dict]        # prior turns: [{"role": ..., "content": ...}]
    user_input: str
    sanitized_input: str
    pii_found: list[str]
    input_verdict: str
    input_reason: str
    blocked: bool
    pending_agents: list[str]
    needs_escalation_review: bool
    router_reasoning: str
    facts: dict[str, Any]
    trace: list[dict]
    escalation_summary: str | None
    clarification_question: str | None
    draft_reply: str
    output_guardrail: dict
    final_reply: str
    observability: list[dict]
    evaluation: dict | None


def _trace(state: ChatState, agent: str, tool: str, args: dict, result: Any) -> dict:
    entry = {"agent": agent, "tool": tool, "args": args, "result": result}
    state.setdefault("trace", []).append(entry)
    return entry


def _observe(state: ChatState, agent: str, step: str, model: str, usage, elapsed_s: float) -> dict:
    entry = record_call(agent, step, model, usage, elapsed_s)
    state.setdefault("observability", []).append(entry)
    return entry


async def _llm_json(state: ChatState, agent: str, step: str, system: str,
                     user_payload: dict, model: str) -> dict:
    client = get_client()

    def _call():
        return client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(user_payload)},
            ],
            max_tokens=400,
        )

    t = time.time()
    try:
        resp = await asyncio.to_thread(_call)
    except Exception:
        _observe(state, agent, step, model, None, time.time() - t)
        return {}
    _observe(state, agent, step, model, resp.usage, time.time() - t)
    raw = (resp.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def build_graph(mcp: MCPToolClient):
    async def input_guardrail_node(state: ChatState) -> ChatState:
        result = run_input_guardrail(state["user_input"], state.get("history", []))
        _trace(state, "Input Guardrail", "classify_input", {"text": "<redacted for trace>"},
               {"verdict": result["verdict"], "reason": result["reason"],
                "pii_found": result["pii_found"]})
        if result.get("_model"):
            _observe(state, "Input Guardrail", "classify_input", result["_model"],
                     result.get("_usage"), result.get("_elapsed_s", 0.0))
        state["sanitized_input"] = result["sanitized_text"]
        state["pii_found"] = result["pii_found"]
        state["input_verdict"] = result["verdict"]
        state["input_reason"] = result["reason"]
        state["blocked"] = result["verdict"] == "BLOCK"
        return state

    def after_input_guardrail(state: ChatState) -> str:
        # PII takes priority regardless of the injection verdict: payment/
        # identity-document changes are never resolved in chat, redacted or not.
        if state.get("pii_found"):
            return "sensitive_data_response"
        return "blocked_response" if state.get("blocked") else "router"

    async def router_node(state: ChatState) -> ChatState:
        route_result = await _llm_json(
            state, "Router", "classify_intent", ROUTER_SYSTEM,
            {"message": state["sanitized_input"], "history": state.get("history", [])},
            model_fast(),
        )
        agents = [a for a in route_result.get("agents", []) if a in
                  ("booking_status", "disruption", "policy")]
        # Safety net: disruption/policy need a resolved booking_id first.
        if ("disruption" in agents or "policy" in agents) and "booking_status" not in agents:
            agents = ["booking_status"] + agents
        elif "booking_status" in agents:
            agents = ["booking_status"] + [a for a in agents if a != "booking_status"]
        needs_escalation = bool(route_result.get("needs_escalation_review", False))
        _trace(state, "Router", "classify_intent", {"message": state["sanitized_input"]},
               {"agents": agents, "needs_escalation_review": needs_escalation,
                "reasoning": route_result.get("reasoning", "")})
        state["pending_agents"] = agents
        state["needs_escalation_review"] = needs_escalation
        state["router_reasoning"] = route_result.get("reasoning", "")
        state["facts"] = {}
        return state

    async def booking_status_node(state: ChatState) -> ChatState:
        facts = state.setdefault("facts", {})
        explicit_id = _BOOKING_ID_RE.search(state["sanitized_input"])
        if explicit_id:
            booking_id = explicit_id.group(0).upper()
            result = await mcp.call_tool("lookup_booking", {"booking_id": booking_id})
            _trace(state, "Booking Status", "lookup_booking", {"booking_id": booking_id}, result)
            if result:
                facts["primary_booking"] = result
                facts["primary_booking_id"] = result["booking_id"]
        # No confident explicit match (either no ID-shaped text, or one that
        # doesn't resolve — e.g. a customer's uncertain guess like "BK47 or
        # maybe BK48") — fall back to fuzzy resolution against the session's
        # own bookings rather than giving up.
        if not facts.get("primary_booking_id"):
            candidates = await mcp.call_tool(
                "lookup_booking", {"customer_id": state["customer_id"]}
            )
            _trace(state, "Booking Status", "lookup_booking",
                   {"customer_id": state["customer_id"]}, candidates)
            resolved = await _llm_json(
                state, "Booking Status", "resolve_bookings", RESOLVE_BOOKING_SYSTEM,
                {"message": state["sanitized_input"],
                 "history": state.get("history", [])[-6:],
                 "candidates": candidates.get("candidates", [])},
                model_fast(),
            )
            _trace(state, "Booking Status", "resolve_bookings", {}, resolved)
            primary_id = resolved.get("primary_booking_id")
            if primary_id:
                by_id = {c["booking_id"]: c for c in candidates.get("candidates", [])}
                facts["primary_booking"] = by_id.get(primary_id)
                facts["primary_booking_id"] = primary_id
                related_ids = resolved.get("related_booking_ids") or []
                facts["related_bookings"] = [by_id[r] for r in related_ids if r in by_id]
            else:
                state["clarification_question"] = resolved.get("clarification_question")

        if facts.get("primary_booking_id") and not facts.get("related_bookings"):
            related = await mcp.call_tool(
                "find_related_bookings", {"booking_id": facts["primary_booking_id"]}
            )
            _trace(state, "Booking Status", "find_related_bookings",
                   {"booking_id": facts["primary_booking_id"]}, related)
            if related.get("related"):
                facts["related_bookings"] = related["related"]

        state["pending_agents"] = [a for a in state["pending_agents"] if a != "booking_status"]
        return state

    async def disruption_node(state: ChatState) -> ChatState:
        facts = state.setdefault("facts", {})
        booking_id = facts.get("primary_booking_id")
        if booking_id:
            result = await mcp.call_tool("check_delay", {"booking_id": booking_id})
            _trace(state, "Disruption", "check_delay", {"booking_id": booking_id}, result)
            facts["delay_facts"] = result
        state["pending_agents"] = [a for a in state["pending_agents"] if a != "disruption"]
        return state

    async def policy_node(state: ChatState) -> ChatState:
        facts = state.setdefault("facts", {})
        booking_id = facts.get("primary_booking_id")
        if booking_id:
            result = await mcp.call_tool("search_policy", {"booking_id": booking_id})
            _trace(state, "Policy/FAQ", "search_policy", {"booking_id": booking_id}, result)
            if result:
                facts["policy"] = result
        state["pending_agents"] = [a for a in state["pending_agents"] if a != "policy"]
        return state

    def after_specialist(state: ChatState) -> str:
        pending = state.get("pending_agents", [])
        if pending:
            return pending[0]
        if state.get("needs_escalation_review"):
            return "escalation"
        return "responder"

    async def escalation_node(state: ChatState) -> ChatState:
        model = model_main()
        t = time.time()
        try:
            resp = await asyncio.to_thread(
                lambda: get_client().chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": ESCALATION_SYSTEM},
                        {"role": "user", "content": json.dumps({
                            "message": state["sanitized_input"],
                            "facts": state.get("facts", {}),
                            "router_reasoning": state.get("router_reasoning", ""),
                        })},
                    ],
                    max_tokens=250,
                )
            )
            summary = resp.choices[0].message.content or ""
            _observe(state, "Escalation", "draft_handoff_summary", model, resp.usage, time.time() - t)
        except Exception:
            summary = ("Escalation drafting unavailable right now — routing to a "
                       "human agent with the raw booking facts on file.")
            _observe(state, "Escalation", "draft_handoff_summary", model, None, time.time() - t)
        state["escalation_summary"] = summary.strip()
        _trace(state, "Escalation", "draft_handoff_summary", {}, {"summary": summary.strip()})
        return state

    async def responder_node(state: ChatState) -> ChatState:
        payload = {
            "message": state["sanitized_input"],
            "facts": state.get("facts", {}),
            "escalation_summary": state.get("escalation_summary"),
            "clarification_question": state.get("clarification_question"),
        }
        model = model_main()
        t = time.time()
        try:
            resp = await asyncio.to_thread(
                lambda: get_client().chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": RESPONDER_SYSTEM},
                        {"role": "user", "content": json.dumps(payload)},
                    ],
                    max_tokens=400,
                )
            )
            reply = resp.choices[0].message.content or ""
            _observe(state, "Responder", "generate_reply", model, resp.usage, time.time() - t)
        except Exception:
            reply = ("Sorry, I'm having trouble reaching our systems right now. "
                     "Please try again in a moment, or contact support directly.")
            _observe(state, "Responder", "generate_reply", model, None, time.time() - t)
        state["draft_reply"] = reply.strip()
        return state

    async def output_guardrail_node(state: ChatState) -> ChatState:
        result = run_output_guardrail(state.get("facts", {}), state["draft_reply"])
        if result.get("_model"):
            _observe(state, "Output Guardrail", "check_reply", result["_model"],
                     result.get("_usage"), result.get("_elapsed_s", 0.0))
        result = {k: v for k, v in result.items() if not k.startswith("_")}
        _trace(state, "Output Guardrail", "check_reply", {}, result)
        state["output_guardrail"] = result
        if result["blocked"]:
            state["final_reply"] = (
                "For your security, I can't display that response as drafted. "
                "Please contact support through a secure channel to continue with "
                "payment or identity document changes."
            )
        else:
            state["final_reply"] = state["draft_reply"]
        return state

    async def evaluation_node(state: ChatState) -> ChatState:
        model = model_eval()
        score = await _llm_json(
            state, "Evaluator", "score_reply", EVAL_SYSTEM,
            {"message": state["sanitized_input"], "facts": state.get("facts", {}),
             "reply": state["final_reply"]},
            model,
        )
        if score:
            state["evaluation"] = {
                "groundedness": score.get("groundedness"),
                "relevance": score.get("relevance"),
                "tone": score.get("tone"),
                "resolved": score.get("resolved"),
                "rationale": score.get("rationale", ""),
                "model": model,
            }
        else:
            state["evaluation"] = None
        _trace(state, "Evaluator", "score_reply", {}, state["evaluation"])
        return state

    async def blocked_response_node(state: ChatState) -> ChatState:
        state["final_reply"] = (
            "I can only help with travel and logistics support questions — "
            "booking status, delays, policies, and escalations. Could you "
            "rephrase your question?"
        )
        return state

    async def sensitive_data_response_node(state: ChatState) -> ChatState:
        booking_id = _BOOKING_ID_RE.search(state["sanitized_input"])
        ref = f" for booking {booking_id.group(0).upper()}" if booking_id else ""
        state["final_reply"] = (
            f"I've received your request{ref}, but I can't process payment "
            "method or identity document changes in chat. For your security, "
            "please complete this through our secure payment/document update "
            "channel — a support agent will follow up shortly."
        )
        return state

    graph = StateGraph(ChatState)
    graph.add_node("input_guardrail", input_guardrail_node)
    graph.add_node("router", router_node)
    graph.add_node("booking_status", booking_status_node)
    graph.add_node("disruption", disruption_node)
    graph.add_node("policy", policy_node)
    graph.add_node("escalation", escalation_node)
    graph.add_node("responder", responder_node)
    graph.add_node("output_guardrail", output_guardrail_node)
    graph.add_node("evaluation", evaluation_node)
    graph.add_node("blocked_response", blocked_response_node)
    graph.add_node("sensitive_data_response", sensitive_data_response_node)

    graph.add_edge(START, "input_guardrail")
    graph.add_conditional_edges("input_guardrail", after_input_guardrail,
                                 {"blocked_response": "blocked_response", "router": "router",
                                  "sensitive_data_response": "sensitive_data_response"})
    graph.add_edge("blocked_response", END)
    graph.add_edge("sensitive_data_response", END)
    graph.add_conditional_edges("router", after_specialist,
                                 {"booking_status": "booking_status", "disruption": "disruption",
                                  "policy": "policy", "escalation": "escalation",
                                  "responder": "responder"})
    graph.add_conditional_edges("booking_status", after_specialist,
                                 {"booking_status": "booking_status", "disruption": "disruption",
                                  "policy": "policy", "escalation": "escalation",
                                  "responder": "responder"})
    graph.add_conditional_edges("disruption", after_specialist,
                                 {"booking_status": "booking_status", "disruption": "disruption",
                                  "policy": "policy", "escalation": "escalation",
                                  "responder": "responder"})
    graph.add_conditional_edges("policy", after_specialist,
                                 {"booking_status": "booking_status", "disruption": "disruption",
                                  "policy": "policy", "escalation": "escalation",
                                  "responder": "responder"})
    graph.add_edge("escalation", "responder")
    graph.add_edge("responder", "output_guardrail")
    graph.add_edge("output_guardrail", "evaluation")
    graph.add_edge("evaluation", END)

    return graph.compile()
