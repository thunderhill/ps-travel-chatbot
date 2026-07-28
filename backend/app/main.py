import os
import ssl
import warnings

os.environ["PYTHONHTTPSVERIFY"] = "0"
os.environ["REQUESTS_CA_BUNDLE"] = ""
os.environ["CURL_CA_BUNDLE"] = ""
ssl._create_default_https_context = ssl._create_unverified_context
warnings.filterwarnings("ignore", message="Unverified HTTPS request")

import asyncio
import json
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel

from app import auth
from app.graph import build_graph
from app.mcp_client import MCPToolClient
from app.observability import record_evaluation, record_guardrail_verdict, summarize

_state: dict = {}

_DEMO_CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "demo_cache.json")


def _load_demo_cache() -> dict:
    try:
        with open(_DEMO_CACHE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    _state["demo_cache"] = _load_demo_cache()
    _state["demo_mode"] = os.environ.get("DEMO_MODE", "0") == "1"
    mcp = None
    try:
        mcp = MCPToolClient()
        await mcp.start()
        _state["graph"] = build_graph(mcp)
    except Exception as e:
        # Even Neo4j/MCP (both local) can be down — DEMO_MODE can still
        # serve the cached demo script with zero live components.
        print(f"WARNING: live agent stack unavailable at startup: {e}")
        _state["graph"] = None
    _state["mcp"] = mcp
    # A single stdio MCP session handles one in-flight call at a time;
    # serialize so concurrent chat requests don't interleave on the wire.
    _state["mcp_lock"] = asyncio.Lock()
    yield
    if mcp:
        await mcp.stop()


app = FastAPI(title="Travel & Logistics Support Chatbot", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Standard HTTP request metrics (count/latency/status per route) at /metrics,
# in addition to the custom llm_*/guardrail_* series recorded in
# app/observability.py. Scraped by the kube-prometheus-stack Prometheus
# running in the local kind cluster (see infra/).
Instrumentator().instrument(app).expose(app)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/auth/demo-users")
def demo_users():
    return auth.DEMO_USERS


class LoginRequest(BaseModel):
    customer_id: str


@app.post("/auth/login")
def login(req: LoginRequest):
    try:
        return auth.login(req.customer_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class ChatRequest(BaseModel):
    session_id: str
    message: str


def _cached_response(message: str) -> dict | None:
    return _state["demo_cache"].get(message.strip().lower())


def _empty_observability_summary() -> dict:
    return {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0,
            "total_tokens": 0, "cost_usd": 0.0, "latency_s": 0.0}


def _with_observability_defaults(payload: dict, session: dict) -> dict:
    """Cached/fallback replies predate observability tracking — backfill
    zeroed fields so the frontend's cost/eval panels never see a missing key.
    """
    return {
        "observability": [],
        "observability_summary": _empty_observability_summary(),
        "evaluation": None,
        "session_total_cost_usd": round(session.get("total_cost_usd", 0.0), 6),
        **payload,
    }


@app.post("/chat")
async def chat(req: ChatRequest):
    try:
        session = auth.get_session(req.session_id)
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))

    # Seeded fallback: in DEMO_MODE, a cached demo-script turn is served
    # instantly with zero calls to Neo4j/MCP/the TCS gateway — survives a
    # dropped VPN or a rate-limited gateway mid-presentation.
    if _state["demo_mode"]:
        cached = _cached_response(req.message)
        if cached:
            session["history"].append({"role": "user", "content": req.message})
            session["history"].append({"role": "assistant", "content": cached["reply"]})
            return _with_observability_defaults(cached, session)

    if _state["graph"] is None:
        return _with_observability_defaults({
            "reply": ("Sorry, our support systems are temporarily unavailable. "
                      "Please try again shortly or contact support directly."),
            "trace": [],
            "escalation_summary": None,
            "clarification_question": None,
            "input_guardrail": {},
            "output_guardrail": {},
        }, session)

    graph_state = {
        "customer_id": session["customer_id"],
        "history": session["history"],
        "user_input": req.message,
    }

    try:
        async with _state["mcp_lock"]:
            result = await _state["graph"].ainvoke(graph_state)
    except Exception as e:
        print(f"WARNING: /chat live pipeline failed: {e}")
        cached = _cached_response(req.message)
        if cached:
            session["history"].append({"role": "user", "content": req.message})
            session["history"].append({"role": "assistant", "content": cached["reply"]})
            return _with_observability_defaults(cached, session)
        return _with_observability_defaults({
            "reply": ("Sorry, I'm having trouble reaching our systems right now. "
                      "Please try again in a moment, or contact support directly."),
            "trace": [],
            "escalation_summary": None,
            "clarification_question": None,
            "input_guardrail": {},
            "output_guardrail": {},
        }, session)

    session["history"].append({"role": "user", "content": req.message})
    session["history"].append({"role": "assistant", "content": result["final_reply"]})

    observability = result.get("observability", [])
    obs_summary = summarize(observability)
    session["total_cost_usd"] = session.get("total_cost_usd", 0.0) + obs_summary["cost_usd"]

    output_guardrail = result.get("output_guardrail", {})
    record_guardrail_verdict("input", result.get("input_verdict"))
    record_guardrail_verdict("output_claims", output_guardrail.get("claims_verdict"))
    record_guardrail_verdict("output_pii", output_guardrail.get("pii_verdict"))
    record_evaluation(result.get("evaluation"))

    return {
        "reply": result["final_reply"],
        "trace": result.get("trace", []),
        "escalation_summary": result.get("escalation_summary"),
        "clarification_question": result.get("clarification_question"),
        "input_guardrail": {
            "verdict": result.get("input_verdict"),
            "reason": result.get("input_reason"),
            "pii_found": result.get("pii_found", []),
        },
        "output_guardrail": result.get("output_guardrail", {}),
        "observability": observability,
        "observability_summary": obs_summary,
        "evaluation": result.get("evaluation"),
        "session_total_cost_usd": round(session["total_cost_usd"], 6),
    }
