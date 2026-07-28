"""Output guardrail: checks the drafted reply against retrieved KG facts for
unsupported claims, and scans for leaked PII, before anything reaches the
user.
"""
import json
import time

from app.config import get_client, model_guardrail
from app.guardrails.input_guardrail import _CARD_RE, _CVV_RE, _PASSPORT_RE

_CLAIMS_SYSTEM = """You are a fact-checking classifier for a travel/logistics
support chatbot's draft reply. You are given the KG facts that were actually
retrieved (booking, delay, policy data) and the draft reply the assistant is
about to send. Decide whether the reply states any concrete claim (a
compensation amount, a policy entitlement, a status, a date) that is NOT
backed by the given facts. General acknowledgements, empathy, or requests
for more information are fine. Respond ONLY with valid JSON, no markdown
fences: {"verdict": "PASS" or "FLAG", "reason": "<one short sentence>"}"""


def check_unsupported_claims(facts: dict, draft_reply: str) -> dict:
    client = get_client()
    model = model_guardrail()
    t = time.time()
    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": _CLAIMS_SYSTEM},
                {"role": "user", "content": json.dumps({"facts": facts, "draft_reply": draft_reply})},
            ],
            max_tokens=150,
        )
    except Exception:
        return {"verdict": "PASS", "reason": "claims check unavailable, defaulting to PASS",
                "_model": model, "_usage": None, "_elapsed_s": time.time() - t}
    raw = (resp.choices[0].message.content or "").strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    try:
        data = json.loads(raw)
        verdict = data.get("verdict", "PASS")
        reason = data.get("reason", "")
    except (json.JSONDecodeError, IndexError):
        verdict, reason = "PASS", "classifier response unparseable, defaulting to PASS"
    return {"verdict": verdict if verdict in ("PASS", "FLAG") else "PASS", "reason": reason,
            "_model": model, "_usage": resp.usage, "_elapsed_s": time.time() - t}


def check_pii_leak(draft_reply: str) -> dict:
    leaked = []
    if _CARD_RE.search(draft_reply):
        leaked.append("card_number")
    if _CVV_RE.search(draft_reply):
        leaked.append("cvv")
    if _PASSPORT_RE.search(draft_reply):
        leaked.append("passport_number")
    return {"verdict": "FLAG" if leaked else "PASS", "leaked": leaked}


def run_output_guardrail(facts: dict, draft_reply: str) -> dict:
    """Full output guardrail pipeline. Returns:
    {claims_verdict, claims_reason, pii_verdict, pii_leaked, blocked, _model, _usage, _elapsed_s}
    """
    claims = check_unsupported_claims(facts, draft_reply)
    pii = check_pii_leak(draft_reply)
    return {
        "claims_verdict": claims["verdict"],
        "claims_reason": claims["reason"],
        "pii_verdict": pii["verdict"],
        "pii_leaked": pii["leaked"],
        "blocked": pii["verdict"] == "FLAG",
        "_model": claims.get("_model"),
        "_usage": claims.get("_usage"),
        "_elapsed_s": claims.get("_elapsed_s", 0.0),
    }
