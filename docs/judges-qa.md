# Judges' Q&A

Anticipated questions from a hackathon judge panel, with straight answers.
Cross-references the acceptance criteria and demo script in
[`brief.md`](brief.md).

---

### "What problem does this actually solve?"

Travel/logistics support centers get flooded with three repetitive question
types — booking status, delay/disruption status, and policy/compensation
entitlement — because today's chatbots either don't understand the domain
or can't resolve anything beyond FAQ-matching, so everything escalates to a
human anyway. This prototype answers all three from a real knowledge graph
of booking data, cites the actual policy clause instead of a generic
answer, and only escalates when a question genuinely needs human judgment
(ambiguous liability, emotionally-charged compound complaints) — see
`brief.md`'s demo script for the four scenario types this is built to
handle.

### "How do we know it's actually accurate, not just good-looking in a demo?"

`scripts/evaluate.py` runs 11 fixed test cases through the full pipeline
(not the demo script's cherry-picked 5) and scores every answer with an
independent LLM judge on groundedness (does every claim trace to a real
fact?), relevance, and whether the customer's question was actually
resolved. It writes a report (`data/eval_report.json`) with a pass rate and
average groundedness score — a number you can ask to see re-run live,
not a claimed figure. See `technical-qa.md` for exactly how "resolved" and
"groundedness" are defined and judged.

### "Isn't this just ChatGPT with a system prompt?"

No — the model never answers from its own knowledge. Every factual claim
in a reply has to trace back through a real Neo4j lookup (booking, delay,
policy data) via MCP tools, and a *second*, independent model call checks
the drafted reply against those exact facts before it's ever shown to the
customer (the Output Guardrail). If the knowledge graph doesn't have a
fact, the assistant is instructed to say so or ask, not invent it. A raw
LLM wrapper has none of that — no fact-gating, no independent verification
step, no visible reasoning trail.

### "What's the 'wow moment' here, live?"

The right-hand panel. As a normal-looking conversation happens on the
left, the panel shows in real time: which of the specialist agents fired,
which knowledge-graph lookups ran and what they returned, what each
guardrail decided and why, what each AI call cost in tokens, and an
independent AI judge's score for the reply that just appeared — turning a
multi-agent system that's normally a black box into something you can
watch reason, in front of you.

### "How does this handle India-specific regulation, versus just copying a US/EU chatbot pattern?"

The policy layer is explicitly modeled on **DGCA CAR Section 3, Series M,
Part IV** — India's actual delay/cancellation/denied-boarding compensation
rules — not a generic Western template. Concretely: the `cause_type`
(controllable vs. uncontrollable) field gates every compensation answer,
matching how DGCA rules distinguish airline-fault delays from weather/ATC;
the escalation target is named "Nodal Officer," DGCA's mandated first-line
grievance role, not a generic "manager"; and the input guardrail's PII
redaction is framed around India's **DPDP Act, 2023** ("data fiduciary"/
"data principal" language, not GDPR's "controller"/"subject"). See
`domain-notes.md` §3 for the researched citations behind each of these,
including how India's fault-gated, ₹-capped compensation regime differs
from EU261's fixed-fee model and the US DOT's refund-only approach — a
judge asking "why not just copy EU261" gets a real, cited answer, not a
guess.

### "What happens to a customer's card number or passport if they paste it in?"

It's redacted by regex *before* it reaches any AI model — card numbers,
CVVs, and passport numbers never leave the input guardrail in raw form,
and the chat routes those requests to "a secure channel" instead of
processing them. This is deliberately not "the AI promises not to look" —
the raw values are structurally removed from the pipeline before any model
sees them.

### "How would this scale from a hackathon demo to production?"

The brief is explicit about what's cut for the prototype (mocked booking
data instead of a real GDS/airline API integration, dummy auth, in-memory
sessions only, no real ticketing system for escalations). None of those are
architectural dead ends: the MCP tool boundary (`lookup_booking`,
`check_delay`, `search_policy`, `find_related_bookings`) is exactly the
seam where a real booking-system integration would slot in without
touching any agent logic, since agents only ever call named tools, never
raw queries. The guardrail/evaluation layers are already
provider-agnostic (any OpenAI-compatible endpoint). The gaps that would
need real engineering: a real MCP session pool (today's stdio session is
single-flight), persistent conversation storage, and a real
human-agent ticketing integration behind the Escalation node.

### "What was the hardest technical problem, and how did you solve it?"

Preventing hallucinated compensation figures while still sounding like a
helpful, fluent agent rather than a rigid form. The solution is layered,
not a single prompt trick: the responder only ever sees pre-resolved facts
(never raw KG rows), a second independent model call specifically checks
the drafted reply for claims unsupported by those facts, and a third
independent evaluation pass scores groundedness after the fact — three
separately-prompted checks rather than trusting one model not to make
things up about itself. See `technical-qa.md` for the exact mechanism.

### "What does this cost to run?"

The TCS GenAI Lab gateway used for this hackathon is free to the project,
so there's no real invoice — but every LLM call is instrumented with token
counts and an illustrative reference cost (comparable public per-1M-token
pricing for similarly-tiered models), visible per-turn and accumulated
per-session in the UI. That's a deliberate design choice: cost-awareness
as a first-class, visible metric (like the reasoning trace), not an
afterthought bolted on for this question.

### "What would you build next with another week?"

In priority order: (1) tighten the input guardrail's classification of
emotionally-charged-but-legitimate complaints — testing surfaced it
occasionally misrouting one of the brief's own demo-script escalation
lines to a hard block instead of escalation, a good example of exactly the
kind of thing the evaluation harness is meant to catch; (2) a real MCP
session pool so KG access isn't single-flight; (3) persistent conversation
storage across sessions; (4) wire the UI's thumbs-up/down feedback capture
(currently UI-only per the brief's explicit cut) to the evaluation
pipeline so real user feedback and the LLM judge's scores can be compared.

### "Why a knowledge graph instead of a normal database — isn't that overkill for a demo?"

Because the actual questions this bot answers are graph-shaped, not
row-shaped: "what policy governs *this* booking's *this* route," "what's
the *other* leg of this same trip," "which of my bookings does 'my flight
to Dubai' refer to." Those are traversals (`Booking -> Route`,
`Booking -> Policy`, `Booking -> LINKED_TRIP -> Booking`), not lookups by a
single foreign key — modeling them as SQL joins would work but would bury
the actual domain relationships in join syntax instead of making them
explicit, inspectable graph structure. It also demonstrates a real,
running Neo4j instance behind the demo, not a hardcoded JSON fixture
pretending to be a database.
