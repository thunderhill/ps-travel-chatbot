"""Dummy authentication — no real identity provider (explicit non-goal).
A fixed roster of seeded demo personas; login just picks one and mints an
in-memory session. Good enough to demonstrate personalized, session-aware
support without building real auth in a day.
"""
import uuid

DEMO_USERS = [
    {"customer_id": "CUST-10567", "name": "Rohit Bhatia", "loyalty_tier": "IndiWings Gold"},
    {"customer_id": "CUST-10234", "name": "Anjali Menon", "loyalty_tier": "IndiWings Silver"},
    {"customer_id": "CUST-10891", "name": "Karthik Subramaniam", "loyalty_tier": "IndiWings Platinum"},
    {"customer_id": "CUST-11045", "name": "Priya Deshmukh", "loyalty_tier": None},
    {"customer_id": "CUST-11289", "name": "Sunita Rao", "loyalty_tier": "IndiWings Silver"},
]

_BY_ID = {u["customer_id"]: u for u in DEMO_USERS}

# In-memory only — no persistent conversation storage across sessions
# (explicit non-goal). Session dies when the server restarts.
SESSIONS: dict[str, dict] = {}


def login(customer_id: str) -> dict:
    user = _BY_ID.get(customer_id)
    if not user:
        raise ValueError(f"unknown demo customer_id: {customer_id}")
    session_id = str(uuid.uuid4())
    SESSIONS[session_id] = {"customer_id": customer_id, "history": [], "total_cost_usd": 0.0}
    return {"session_id": session_id, **user}


def get_session(session_id: str) -> dict:
    session = SESSIONS.get(session_id)
    if not session:
        raise ValueError("invalid or expired session_id")
    return session
