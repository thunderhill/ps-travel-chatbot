# User Guide

For anyone using the IndiWings Support chatbot — as a demo participant, a
reviewer, or a stand-in for the customer this prototype is built for. No
technical background needed.

---

## 1 · Logging in

Open the app (`http://localhost:5173`) and you'll see a list of demo
customer profiles — this is a **demo login**, not a real identity check, so
just pick any profile to start a session:

| Name | Loyalty tier | Has a booking history |
|---|---|---|
| Rohit Bhatia | Gold | Yes — 7 bookings, several with delays/cancellations |
| Anjali Menon | Silver | Yes — 1 confirmed booking |
| Karthik Subramaniam | Platinum | Yes — 1 delayed booking |
| Priya Deshmukh | (none) | Yes — 1 cancelled booking |
| Sunita Rao | Silver | Yes — 1 confirmed booking |

Rohit Bhatia has the richest history and is the best profile for exploring
multiple scenarios in one session; the other four are good for a quick,
single-question check.

## 2 · What you can ask

The assistant handles three kinds of questions:

- **Booking status** — "What's the status of booking BK4821?" You can name
  the booking directly (its ID or PNR), or describe it loosely — "my flight
  to Dubai," "the Goa to Bangalore one" — and it will match it against your
  own bookings.
- **Delays & disruptions** — "Is my flight delayed?", "Did I miss my
  connection?" It reports the actual recorded delay/cancellation cause and
  whether it was within the airline's control.
- **Policy & compensation** — "Am I entitled to a hotel voucher?", "Can I
  get reimbursed for the hotel I booked myself?" It cites the specific
  policy clause that applies to your situation — it will not state an
  entitlement or amount it can't back up from a real record.

If a question is ambiguous (you own more than one booking and it's not
clear which you mean), it will ask a clarifying question rather than
guessing.

## 3 · When it hands off to a human

Emotionally charged, high-stakes, or compound complaints (e.g. a
compensation demand tied to a missed international connection) get routed
to a human agent — in India-specific terms, the airline's **Nodal Officer**.
You'll see "Escalated to Nodal Officer" with a short handoff summary; the
assistant will not attempt to resolve or quote a number for that part
itself.

## 4 · Your data is protected

Don't paste real payment details or ID documents into the chat — but if you
do (by accident or to test it), here's what happens:

- Card numbers, CVVs, and passport numbers are **redacted before they ever
  reach the AI model or get logged**, and the chat responds by pointing you
  to a secure channel instead of processing the change in-chat.
- Every drafted reply is separately checked for unsupported claims (facts
  not backed by an actual record) and for accidentally leaked PII before it
  reaches you — this is the "Output Guardrail" you'll see in the side
  panel.

## 5 · Reading the Agent Activity panel

The right-hand panel is what makes the AI's reasoning visible instead of a
black box. After each reply, three tabs appear:

- **Trace** — the step-by-step path the request took: which specialist
  "agents" fired (Router, Booking Status, Disruption, Policy/FAQ,
  Escalation), what they looked up, and their reasoning.
- **Cost** — the token usage and (reference) dollar cost of every AI call
  that turn, plus a running total for your whole session shown in the
  header chip.
- **Evaluation** — an independent AI judge's score for that reply on three
  axes (groundedness, relevance, tone) and whether it actually resolved
  your question or left you stuck.

Guardrail verdicts (Input Guardrail, Output Guardrail — claims, Output
Guardrail — PII leak) are always shown above the tabs, since they're the
safety-critical signal.

## 6 · Known limits of this prototype

- All booking/customer/policy data is **synthetic demo data**, not a real
  airline's records (see `domain-notes.md` for how it was constructed).
- There's no real payment or identity-document processing — those flows are
  intentionally redirected to "a secure channel" rather than completed.
- Conversation history lives only in memory for the length of your session;
  logging out or restarting the server clears it.
- English only, desktop only — no mobile layout or other languages in this
  build.
