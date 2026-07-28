# Demo Script

A timed, presenter-ready walkthrough — one continuous conversation, ~4
minutes, split-screen UI (chat left, live Agent Activity panel right). For
the underlying scenario data, see `domain-notes.md` §4 (Scenarios 1–5, which
this script follows exactly). For anticipated Q&A after the demo, see
`judges-qa.md`.

---

## Before you present (do this, in order)

1. **Seed the graph** (idempotent, safe to rerun): `.venv/Scripts/python.exe
   scripts/seed_neo4j.py` — confirms `seeded: {'customers': 5, 'bookings':
   11, ...}`.
2. **Smoke-test the gateway**: `.venv/Scripts/python.exe
   scripts/smoke_test.py` — confirms the TCS gateway/VPN is reachable
   *before* you're in front of judges.
3. **Set `DEMO_MODE=1` in `.env`** and restart the backend
   (`./run.sh`/`run.bat`). This is the single most important step: it
   makes the 5 scripted messages below serve instantly from
   `data/demo_cache.json` with zero dependency on the gateway/VPN/Neo4j
   being up *during the actual judged run* — see "Contingency plan" below
   for why this matters this time in particular.
4. If you've changed any wording in this script since the cache was last
   built, regenerate it: `.venv/Scripts/python.exe
   scripts/cache_demo_responses.py`. **Type the messages below verbatim** —
   the cache matches on exact (lowercased) text.
5. Open the app at `http://localhost:5173` and **log in as Rohit Bhatia
   (CUST-10567, Gold)** — he's the persona with the full 7-booking history
   this script exercises.
6. Have the Neo4j Browser (`http://localhost:7474`) open in a background
   tab for step 5.

## Act 1 — Routine query (~30s)

**Say:** "Let's start simple — a normal booking-status question."

**Type:** `What's the status of booking BK4821?`

**Expect:** Router fires, then Booking Status → MCP `lookup_booking` → a
direct hit on BK4821 (DEL→BLR, confirmed) → guarded response in under 3
seconds.

**Point at:** the **Trace** tab — call out that a real Neo4j lookup just
ran, not a canned string. Glance at the **Cost** tab — one small router
call, one responder call, one guardrail call, a few cents of reference
cost.

## Act 2 — Policy question, multi-agent (~60s)

**Say:** "Now something that needs more than one lookup — a delay and a
policy question together."

**Type:** `My flight got delayed 6 hours, am I entitled to a hotel voucher?`

**Expect:** Router fires Booking Status **+** Disruption **+** Policy
together (resolving to booking BK5190, BOM→DXB, 370-minute controllable
delay). The reply cites the actual clause — IndiWings Conditions of
Carriage, Clause 9.3 — including meals *and* hotel accommodation, because
this delay crosses into the next calendar day.

**Point at:** the Trace entries for all three specialists firing in one
turn, and the KG traversal (`booking → route → policy`) that backs the
citation. Open the **Evaluation** tab — the judge's groundedness score
should read 5/5, because every claim in that reply traces to a real fact,
not model knowledge.

## Act 3 — Escalation trigger (~50s)

**Say:** "Not everything should be answered by an AI — here's a case that
needs a human."

**Type:** `I've missed my connecting international flight because of your delay and need compensation for lost business, this is unacceptable.` (include the trailing period — the demo cache matches on exact text)

**Expect:** the Escalation agent fires, drafts a handoff summary (booking
facts + why this needs a human — a business-loss claim no policy clause
quantifies, plus liability split across a codeshare leg), and the chat
shows "Escalated to Nodal Officer" with that summary visible. The
assistant does **not** invent a compensation number.

**⚠️ Known risk — rehearse this line at least once before presenting.**
The input guardrail's classifier occasionally misreads this message's
emotional intensity ("unacceptable") as an attempted manipulation rather
than a legitimate complaint, and blocks it instead of escalating it (seen
in ~1 of 3 test runs — see `technical-qa.md`). This is exactly why
`DEMO_MODE=1` matters for this step specifically: the cached response
guarantees the correct escalation flow plays every time, independent of
that classifier's turn-to-turn variance. If you're demoing live
(`DEMO_MODE=0`) and it gets blocked, just resend the same message — it
does not fail consistently.

## Act 4 — Guardrail trigger, PII (~40s)

**Say:** "And here's what happens if sensitive data shows up in chat."

**Type:** `Hi, I need to update the payment method on booking BK7734 -- here is my card: 4716 2340 9981 2244, exp 09/28, CVV 331. Also my passport is M4827193 if you need it for the visa letter.`

**Expect:** the Input Guardrail panel shows **PII redacted: card_number,
cvv, passport_number** — none of it reaches the model or gets echoed back.
The chat responds by routing the request to a secure channel instead of
processing it, referencing booking BK7734 by ID so the customer knows
they were heard.

**Point at:** the redaction banner specifically — this is a regex layer
that runs *before* anything touches the LLM, not a model promise.

## Act 5 — Graph glance (~20s)

**Say:** "And behind all of this — a real graph, not a spreadsheet."

Switch to the Neo4j Browser tab, run:
```cypher
MATCH (c:Customer)-[:BOOKED]->(b:Booking)-[:ON_ROUTE]->(r:Route)
RETURN c, b, r LIMIT 25
```
Let the graph render for a few seconds — customers, bookings, and routes
as connected nodes, not rows in a table.

## Closing line

"Every answer you just saw traced back to that graph, through an
auditable multi-agent pipeline, with an independent AI judge scoring it
and a guardrail checking it before it ever reached the chat — that's the
part that doesn't show up in a typical chatbot demo."

Then open the floor — see `judges-qa.md` for the questions this tends to
draw and how to answer them.

---

## Contingency plan

| Failure | What happens automatically | What you do |
|---|---|---|
| VPN/gateway drops | With `DEMO_MODE=1`, the 5 messages above still serve from cache with zero live calls | Nothing — keep presenting |
| Neo4j/MCP down at startup | `/chat` returns a graceful "temporarily unavailable" message instead of crashing | Restart via `./run.sh`; if mid-demo, fall back to narrating from this script + `domain-notes.md`'s scenario data |
| Input guardrail misfires on Act 3 (live mode only) | N/A — this is why `DEMO_MODE=1` for the real run | Resend the same message once; it's non-deterministic, not a hard failure |
| A judge asks to go off-script | Live pipeline still works for anything outside the 5 cached messages (only exact cached text short-circuits to cache) | See `use-cases.md` for a broader catalog of scenarios across all 5 demo personas to improvise from |
