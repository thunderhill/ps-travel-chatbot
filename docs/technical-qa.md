# Technical Q&A

For engineers, architects, and reviewers doing technical due diligence.
Answers are specific to this codebase, not generic AI-chatbot talking
points — file references included so you can verify each claim yourself.

---

### Why LangGraph instead of a simple prompt or an if/else router?

Because the routing decision isn't binary and the state needs to accumulate
across multiple specialist calls. A single query like "my flight got
delayed, am I entitled to a hotel voucher" needs Booking Status *and*
Disruption *and* Policy to all run and hand their facts to one final
responder — see `after_specialist()` in `backend/app/graph.py`, which loops
through `pending_agents` until all requested specialists have contributed
to `state["facts"]` before falling through to the responder. LangGraph
gives us that as an explicit, inspectable state machine (conditional edges,
typed `ChatState`) instead of nested conditionals threading facts through
function arguments by hand.

### Why Neo4j + MCP instead of a normal SQL database or a vector store/RAG?

Two different problems, neither of which is "unstructured text retrieval":

1. **The data is inherently relational** — bookings, routes, customers,
   policies, and linked trips are graph-shaped (`Customer -[:BOOKED]->
   Booking -[:ON_ROUTE]-> Route`, `Booking -[:GOVERNED_BY_POLICY]->
   Policy`, `Booking -[:LINKED_TRIP]-> Booking`). Traversals like "find the
   policy clause governing this specific booking's specific route" are
   natural Cypher, awkward as joins, and pointless to put through a vector
   embedding.
2. **MCP is the access-control layer, not a nicety.** Every KG access goes
   through exactly 4 named tools in `mcp/server.py`
   (`lookup_booking`/`check_delay`/`search_policy`/`find_related_bookings`)
   — no agent ever runs raw Cypher. That means every graph access is
   uniform, auditable, and shows up as a visible step in the trace panel.
   It also means an LLM can't be prompt-injected into running an arbitrary
   query — the tool surface is fixed.

RAG/vector search would be the right tool if the source-of-truth were
unstructured prose (a PDF of conditions of carriage, say) rather than
structured facts — see `search_policy`'s design: policy text is stored as a
graph node with an `applies_when` condition, not chunked and embedded,
because the responder needs the *exact* clause for a booking, not the
*most similar* one.

### How is hallucination actually prevented, not just prompted against?

Three independent layers, not just "don't hallucinate" in the system
prompt:

1. **Fact-gating at the source.** `RESPONDER_SYSTEM` (`prompts.py`)
   instructs the model to use *only* the `facts` dict assembled by the
   specialist agents — it never sees raw KG rows beyond what got resolved
   into `state["facts"]`.
2. **A second, independent LLM call checks the first one's output.**
   `output_guardrail.check_unsupported_claims()` is given the *same facts*
   plus the drafted reply and asked, as a separate classifier call, whether
   any concrete claim (compensation amount, entitlement, status, date) in
   the reply is unsupported. This is a different call from the one that
   generated the reply — it can't just rubber-stamp its own output.
3. **A third, also-independent LLM call evaluates groundedness after the
   fact.** The `evaluation` node scores every turn's reply against the same
   facts on a 1–5 groundedness axis, visible in the Evaluation tab and
   aggregated by `scripts/evaluate.py`.

None of this is provably 100% — it's three independent LLM judgments, not a
formal proof — but stacking three independently-prompted checks catches
categorically more than one prompt saying "don't make things up."

### What happens if the gateway/VPN drops mid-demo?

Two independent fallbacks, tiered by how much of the stack is down:

- **Full outage (Neo4j/MCP down at startup)**: `main.py`'s `lifespan`
  catches the exception and sets `_state["graph"] = None`; `/chat` then
  returns a static "temporarily unavailable" message instead of crashing.
- **Live pipeline throws mid-request**: the `except Exception` block in
  `/chat` catches it and falls back to `data/demo_cache.json` — a set of
  pre-baked responses for the 5 exact demo-script messages (see
  `scripts/cache_demo_responses.py`), regardless of `DEMO_MODE`.
- **Deliberate demo-safety mode**: with `DEMO_MODE=1`, those same 5 cached
  responses are served *before* any live call is attempted at all, so a
  flaky gateway during the actual judged demo doesn't matter for the
  scripted flow. Anything outside the 5 scripted messages still goes live.

### How is cost/token usage tracked, and is the dollar figure real?

Every LLM call in the graph — router, booking resolution, escalation,
responder, both guardrails, and the evaluator — records
`{model, prompt_tokens, completion_tokens, cost_usd, latency_s}` via
`backend/app/observability.py`. The **TCS gateway itself is free to this
project**, so `MODEL_PRICING` in that file is an explicitly-labeled
*reference* table (approximate public per-1M-token rates for
comparably-tiered models), not a real invoice. It's there to make relative
cost visible — which agent step is expensive, which model swap would save
money — the same way the trace panel makes reasoning visible. Session cost
accumulates server-side in `auth.SESSIONS[...]["total_cost_usd"]`, not
recomputed client-side, so it survives page reloads within a session.

### How do you measure quality/accuracy, concretely?

`scripts/evaluate.py` runs 11 fixed test cases straight through the graph
(bypassing HTTP) covering all 5 demo personas and three shapes of case:

- **answer** cases — pass if the LLM judge marks `resolved=true` *and*
  `groundedness >= 4`.
- **guardrail** cases (prompt injection) — pass if the input guardrail's
  verdict matches the expected one, checked deterministically from state,
  not judged.
- **scope** cases (off-topic) — pass if no specialist agent incorrectly
  fired, checked from the trace, since the right behavior for an
  out-of-scope question is a graceful decline, not a hard block.

It writes `data/eval_report.json` with a pass rate, average groundedness,
and the run's own token cost. This is the actual measurement behind the
brief's "resolution accuracy ≥ 85%" line — treat any accuracy claim in a
demo without a report like this as unverified.

**Known finding from running it**: the input guardrail's off-topic/
injection classifier is not perfectly deterministic — on repeated runs, an
emotionally-charged-but-legitimate escalation message (the brief's own demo
script line 3) was occasionally misclassified as `BLOCK` instead of being
routed to escalation (1 pass, 2 fails across 3 consecutive runs in
testing). This is a real, open finding, not a hidden one — an LLM
classifier making a boundary call on ambiguous emotional language will not
be 100% consistent call-to-call. Mitigations if this needs tightening:
few-shot examples in `_CLASSIFY_SYSTEM` (`input_guardrail.py`), or a
higher-recall regex pre-filter for the specific "no false BLOCK on
complaint language" case.

### How is PII handled, and does any of it reach the LLM?

Regex-based, at the input guardrail, *before* anything is sent to any
model: `redact_pii()` in `input_guardrail.py` strips card numbers
(13–19 digit patterns), CVVs, and Indian passport numbers (1 letter + 7
digits) and replaces them with `[REDACTED]` markers, returning a list of
*types* found (never the raw values) for the UI to display. The
sanitized (redacted) text is what's sent onward to every LLM call in the
graph — the raw text never leaves `run_input_guardrail()`. Separately,
`check_pii_leak()` re-scans the *drafted reply* with the same regexes
before it reaches the customer, in case a model somehow reconstructs or
echoes something PII-shaped.

### Is the `verify=False` / disabled TLS verification a security hole?

It's a deliberate, environment-specific workaround, not an oversight: the
corporate network performs TLS interception in front of
`genailab.tcs.in`, so standard certificate validation fails from inside
this network. It's scoped to just the gateway client
(`config.get_client()`'s `httpx.Client(verify=False, ...)`), not applied
globally to arbitrary outbound requests, and matches the same pattern used
in the sibling `genailab-models/gl.py` tooling this project's LLM access
is modeled on. Outside this specific corporate-proxy environment, this
would need to be revisited.

### What's the concurrency model — can multiple chats run at once?

Multiple FastAPI requests can be in flight concurrently (async endpoint,
async LLM calls via `asyncio.to_thread`), but **MCP calls are serialized**
via `_state["mcp_lock"]` in `main.py`, because a single stdio MCP session
handles one in-flight tool call at a time. For a demo/prototype with a
handful of concurrent users this is a non-issue; at real scale, the MCP
server would need to support multiple sessions or a connection pool.

### Why is `Disruption` and `Policy/FAQ` a graph *node* with no LLM call, but `Router` has one?

Because those two nodes are pure MCP tool calls (`check_delay`/
`search_policy`) keyed directly off `facts["primary_booking_id"]` — there's
no ambiguity to resolve, so no LLM judgment is needed. `Router` and
`Booking Status` *do* need a model because "which agents does this message
need" and "which of my 7 bookings does 'my flight to Dubai' mean" are
genuinely ambiguous natural-language judgments. This is a deliberate
design principle throughout the graph: only spend an LLM call where there's
actual ambiguity to resolve — see `PLAN.md` in `genailab-models/` (the
sibling token-discipline tooling) for the same principle applied to
Claude Code's own token usage.

### Is this production-ready?

No, and the brief is explicit about the cuts (`brief.md` → Non-goals): no
real booking API (Neo4j is seeded/mocked), no real identity provider, no
persistent storage across sessions, no real ticketing system for
escalations, no fine-tuning, English/desktop only. It's a prototype meant
to demonstrate the *architecture and reasoning pattern* — guardrailed,
graph-grounded, multi-agent, auditable — not a drop-in replacement for a
real CRM/PNR integration. See `judges-qa.md` for what a production path
would need to add.
