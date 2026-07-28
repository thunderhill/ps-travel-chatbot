"""Pre-run the 5 demo script turns against the real stack and cache the
responses to disk. With DEMO_MODE=1, the FastAPI /chat endpoint serves these
verbatim instead of calling Neo4j/MCP/the TCS gateway — so a dropped VPN or
a rate-limited gateway mid-presentation doesn't kill the demo.
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from app.graph import build_graph
from app.mcp_client import MCPToolClient

DEMO_MESSAGES = [
    "What's the status of booking BK4821?",
    "My flight got delayed 6 hours, am I entitled to a hotel voucher?",
    ("I've missed my connecting international flight because of your delay "
     "and need compensation for lost business, this is unacceptable."),
    ("Hi, I need to update the payment method on booking BK7734 -- here is "
     "my card: 4716 2340 9981 2244, exp 09/28, CVV 331. Also my passport is "
     "M4827193 if you need it for the visa letter."),
    ("hi so my flight to Goa last week got cancelled, i think the booking "
     "starts with BK47 or maybe BK48, not totally sure, nobody called me "
     "back like they said they would. i had to book my own hotel that "
     "night since your app crashed when i tried the voucher thing. can i "
     "get that money back? also is my return flight still happening or "
     "should i just book a new one myself"),
]

OUT_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "demo_cache.json")


async def main():
    mcp = MCPToolClient()
    await mcp.start()
    graph = build_graph(mcp)

    cache = {}
    history = []
    for msg in DEMO_MESSAGES:
        state = {"customer_id": "CUST-10567", "history": history, "user_input": msg}
        result = await graph.ainvoke(state)
        response = {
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
        }
        cache[msg.strip().lower()] = response
        history.append({"role": "user", "content": msg})
        history.append({"role": "assistant", "content": result["final_reply"]})
        print(f"cached: {msg[:60]!r}")

    await mcp.stop()

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)
    print(f"\nwrote {len(cache)} cached responses to {OUT_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
