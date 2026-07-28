"""Token/cost observability for every LLM call the agent graph makes.

The TCS gateway itself is free to this project, so there is no real invoice
to read costs off of. `MODEL_PRICING` below is a reference table (approximate
public per-1M-token rates for comparably-tiered models) so the demo can show
*relative* cost-awareness — which agent step is expensive, which model choice
would save money — not an exact bill.
"""
import time
from contextlib import contextmanager

from prometheus_client import Counter, Histogram

# Prometheus series — scraped from /metrics (wired in main.py) by the
# kube-prometheus-stack running in the local `infra/kind-config.yaml`
# cluster. Labels are kept low-cardinality (agent/step/model, not raw
# customer/session IDs) since these are unbounded label values that would
# blow up Prometheus's series count.
LLM_CALLS_TOTAL = Counter(
    "llm_calls_total", "Total LLM calls made by the agent graph",
    ["agent", "step", "model"],
)
LLM_PROMPT_TOKENS_TOTAL = Counter(
    "llm_prompt_tokens_total", "Total prompt tokens sent",
    ["agent", "step", "model"],
)
LLM_COMPLETION_TOKENS_TOTAL = Counter(
    "llm_completion_tokens_total", "Total completion tokens received",
    ["agent", "step", "model"],
)
LLM_COST_USD_TOTAL = Counter(
    "llm_cost_usd_total",
    "Reference cost in USD (illustrative pricing — see MODEL_PRICING; the "
    "TCS gateway itself is free to this project)",
    ["agent", "step", "model"],
)
LLM_CALL_LATENCY_SECONDS = Histogram(
    "llm_call_latency_seconds", "LLM call latency in seconds",
    ["agent", "step", "model"],
    buckets=(0.25, 0.5, 1, 2, 3, 5, 8, 13, 21, 34),
)
LLM_EVAL_SCORE = Histogram(
    "llm_eval_score", "Evaluator score per axis (1-5)", ["axis"],
    buckets=(1, 2, 3, 4, 5),
)
LLM_EVAL_RESOLVED_TOTAL = Counter(
    "llm_eval_resolved_total", "Turns scored by the evaluator, by resolved outcome",
    ["resolved"],
)
GUARDRAIL_VERDICT_TOTAL = Counter(
    "guardrail_verdict_total", "Guardrail verdicts", ["guardrail", "verdict"],
)

# (input $ / 1M tokens, output $ / 1M tokens) — illustrative reference rates,
# not the TCS gateway's actual (internal, free) pricing.
MODEL_PRICING: dict[str, tuple[float, float]] = {
    "genailab-maas-gpt-5.4": (5.00, 15.00),
    "genailab-maas-gpt-5.4-mini": (0.40, 1.60),
    "genailab-maas-gpt-5.4-nano": (0.10, 0.40),
    "genailab-maas-gpt-5.2": (3.00, 12.00),
    "genailab-maas-gpt-5.1": (3.00, 12.00),
    "genailab-maas-gpt-5.0": (3.00, 12.00),
    "genailab-maas-gpt-4o": (2.50, 10.00),
    "azure/genailab-maas-gpt-4o-mini": (0.15, 0.60),
    "azure/genailab-maas-gpt-4.1": (2.00, 8.00),
    "azure/genailab-maas-gpt-4.1-mini": (0.40, 1.60),
    "azure/genailab-maas-gpt-4.1-nano": (0.10, 0.40),
    "gemini-3-flash-preview": (0.15, 0.60),
    "gemini-3.1-pro-preview": (1.25, 5.00),
}
_DEFAULT_PRICING = (1.00, 3.00)  # unlisted model fallback


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    in_rate, out_rate = MODEL_PRICING.get(model, _DEFAULT_PRICING)
    return (prompt_tokens / 1_000_000) * in_rate + (completion_tokens / 1_000_000) * out_rate


def record_call(agent: str, step: str, model: str, usage, elapsed_s: float) -> dict:
    """Build one observability entry from an OpenAI-shaped `usage` object
    (may be None if the call failed before a response came back), and push
    the same numbers into the Prometheus series above."""
    prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
    completion_tokens = getattr(usage, "completion_tokens", 0) or 0
    cost = estimate_cost_usd(model, prompt_tokens, completion_tokens)

    LLM_CALLS_TOTAL.labels(agent, step, model).inc()
    LLM_PROMPT_TOKENS_TOTAL.labels(agent, step, model).inc(prompt_tokens)
    LLM_COMPLETION_TOKENS_TOTAL.labels(agent, step, model).inc(completion_tokens)
    LLM_COST_USD_TOTAL.labels(agent, step, model).inc(cost)
    LLM_CALL_LATENCY_SECONDS.labels(agent, step, model).observe(elapsed_s)

    return {
        "agent": agent,
        "step": step,
        "model": model,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": prompt_tokens + completion_tokens,
        "cost_usd": round(cost, 6),
        "latency_s": round(elapsed_s, 2),
    }


def record_evaluation(evaluation: dict | None) -> None:
    """Push one turn's LLM-judge scores into Prometheus. No-op if the turn
    never reached the evaluator (blocked/sensitive-data paths)."""
    if not evaluation:
        return
    for axis in ("groundedness", "relevance", "tone"):
        value = evaluation.get(axis)
        if value is not None:
            LLM_EVAL_SCORE.labels(axis=axis).observe(value)
    resolved = evaluation.get("resolved")
    if resolved is not None:
        LLM_EVAL_RESOLVED_TOTAL.labels(resolved=str(bool(resolved))).inc()


def record_guardrail_verdict(guardrail: str, verdict: str | None) -> None:
    if verdict:
        GUARDRAIL_VERDICT_TOTAL.labels(guardrail=guardrail, verdict=verdict).inc()


def summarize(calls: list[dict]) -> dict:
    return {
        "calls": len(calls),
        "prompt_tokens": sum(c["prompt_tokens"] for c in calls),
        "completion_tokens": sum(c["completion_tokens"] for c in calls),
        "total_tokens": sum(c["total_tokens"] for c in calls),
        "cost_usd": round(sum(c["cost_usd"] for c in calls), 6),
        "latency_s": round(sum(c["latency_s"] for c in calls), 2),
    }


@contextmanager
def timed():
    t = time.time()
    box = {"elapsed_s": 0.0}
    try:
        yield box
    finally:
        box["elapsed_s"] = time.time() - t
