# Developer Guide

For engineers picking up, extending, or reviewing this codebase. For the
problem statement and demo script, see [`brief.md`](brief.md). For domain
terminology and regulatory background, see [`domain-notes.md`](domain-notes.md).
Naming conventions distilled from the research live in
[`../CONTEXT.md`](../CONTEXT.md).

---

## 1 · Architecture at a glance

```
┌─────────────┐      HTTP       ┌──────────────────┐     stdio (MCP)     ┌────────────┐
│  React UI   │ ───────────────▶│  FastAPI backend  │ ───────────────────▶│ MCP server │
│ (frontend/) │◀─────────────── │   (backend/app)   │◀─────────────────── │  (mcp/)    │
└─────────────┘                 └──────────┬────────┘                     └─────┬──────┘
                                            │ OpenAI-compatible                   │ bolt
                                            ▼                                     ▼
                                   TCS GenAI Lab gateway                      Neo4j (Docker)
                                   (genailab.tcs.in/v1)
```

- **Frontend**: React 19 + Vite. Split-screen — chat on the left, a live
  "Agent Activity" panel on the right (trace / cost / evaluation tabs).
- **Backend**: FastAPI, one `/chat` endpoint that drives a **LangGraph**
  state machine of 8 nodes (7 "agents" per the brief, plus the evaluator
  added on top — see §3).
- **Knowledge graph**: Neo4j, accessed *only* through a dedicated **MCP
  server** (`mcp/server.py`) — no agent ever runs raw Cypher. This keeps
  every KG access uniform, auditable, and visible in the trace panel.
- **LLM**: TCS GenAI Lab gateway, OpenAI-compatible (`openai` SDK pointed at
  a custom `base_url`). Model IDs are configurable per role via env vars
  (§5).
- **Auth**: dummy/mock — a fixed roster of 5 demo personas, no real identity
  provider (explicit non-goal, see `brief.md`).

## 2 · Repo layout

```
ps-travel-chatbot/
├── backend/app/
│   ├── main.py            FastAPI app, /chat endpoint, session wiring
│   ├── graph.py            LangGraph state machine — the core orchestration
│   ├── prompts.py          All system prompts, kept out of graph logic
│   ├── config.py           Env-driven client + model-id resolution
│   ├── auth.py             Dummy login, in-memory sessions
│   ├── mcp_client.py       Persistent stdio MCP client (one session per app lifetime)
│   ├── observability.py    Token/cost recording, reference pricing table, Prometheus metrics
│   └── guardrails/
│       ├── input_guardrail.py    PII regex redaction + injection/off-topic classifier
│       └── output_guardrail.py   Unsupported-claims classifier + PII-leak check
├── mcp/server.py           MCP server fronting Neo4j: 4 tools (§4)
├── frontend/src/
│   ├── Login.jsx            Demo persona picker
│   ├── Chat.jsx              Chat UI + Agent Activity panel (tabs)
│   ├── api.js                Thin fetch wrapper for the backend
│   └── App.css / index.css   Styling
├── scripts/
│   ├── smoke_test.py         "Is the gateway reachable?" — run this first
│   ├── seed_neo4j.py         Idempotent KG seed (customers/bookings/routes/policies)
│   ├── cache_demo_responses.py  Pre-bakes DEMO_MODE fallback responses
│   └── evaluate.py           Batch LLM-judge quality harness (§7)
├── data/
│   ├── demo_cache.json       Output of cache_demo_responses.py
│   └── eval_report.json      Output of evaluate.py
├── docs/                     This file, brief.md, domain-notes.md, and this set
├── infra/                    kind + kube-prometheus-stack config (§8)
│   ├── kind-config.yaml
│   ├── prometheus-values.yaml
│   └── grafana-dashboard-*.json / *-configmap.yaml
├── docker-compose.yml         Neo4j only
├── run.sh / run.bat           docker compose up + uvicorn --reload
└── .env / .env.example        Gateway key, model IDs, Neo4j creds, DEMO_MODE
```

## 3 · The agent graph (`backend/app/graph.py`)

```
START -> input_guardrail -> [pii found?  -> sensitive_data_response -> END]
                          -> [blocked?   -> blocked_response        -> END]
                          -> router -> booking_status? -> disruption? -> policy?
                                    -> escalation?
                                    -> responder -> output_guardrail -> evaluation -> END
```

| Node | Role | Model used |
|---|---|---|
| `input_guardrail` | Regex PII redaction + LLM classifier for prompt-injection/off-topic | `model_guardrail()` |
| `router` | Decides which specialist agents fire + whether to flag for escalation review | `model_fast()` |
| `booking_status` | Resolves an explicit `BK####` ID, or fuzzy-matches against the customer's own bookings via MCP `lookup_booking` + an LLM disambiguation call | `model_fast()` |
| `disruption` | Pulls delay/IROP facts via MCP `check_delay` | (tool call only, no LLM) |
| `policy` | Pulls the governing policy clause via MCP `search_policy` | (tool call only, no LLM) |
| `escalation` | Drafts a human handoff summary (never invents a compensation number) | `model_main()` |
| `responder` | Composes the customer-facing reply from retrieved facts only | `model_main()` |
| `output_guardrail` | Classifies the draft reply for unsupported claims + scans for leaked PII | `model_guardrail()` |
| `evaluation` | LLM-as-judge: scores groundedness/relevance/tone, flags resolved/unresolved | `model_eval()` |

Every node appends to two parallel lists on the shared `ChatState`:

- **`trace`** — `{agent, tool, args, result}` — what the frontend's Trace tab
  renders. This is the explainability surface: routing reasoning, MCP
  results, guardrail verdicts, and the evaluator's own scoring all show up
  here as ordinary trace entries.
- **`observability`** — `{agent, step, model, prompt_tokens,
  completion_tokens, cost_usd, latency_s}` per LLM call — the Cost tab.

Both are built with the same pattern: `_trace(state, ...)` and
`_observe(state, ...)` are small helpers in `graph.py` that
`state.setdefault(...).append(...)`. Add a new LLM call anywhere in the
graph by calling `_llm_json(state, agent, step, system, payload, model)`
(for JSON-returning calls) — it records both trace-worthy usage and cost
automatically. Non-JSON calls (`escalation_node`, `responder_node`) call the
client directly and record via `_observe(...)` themselves; follow that
pattern if you add another free-text-generating node.

### Booking resolution fallback

`booking_status_node` first regexes the message for an explicit `BK\d{2,6}`
ID. If none matches (or it doesn't resolve), it falls back to fetching *all*
of the session's own bookings via `lookup_booking(customer_id=...)` and asks
`model_fast()` to fuzzy-match against the customer's message + recent
history (`RESOLVE_BOOKING_SYSTEM` in `prompts.py`). If it still can't
resolve with confidence, it sets `clarification_question` instead of
guessing — the responder then asks that question plainly rather than
answering.

## 4 · MCP tools (`mcp/server.py`)

One MCP server, four tools, all Neo4j-backed:

| Tool | Purpose |
|---|---|
| `lookup_booking(booking_id\|pnr\|customer_id, ...)` | Explicit lookup by ID/PNR, or candidate list by customer for fuzzy resolution |
| `check_delay(booking_id)` | Delay/IROP facts: `delay_minutes`, `cause_type` (controllable/uncontrollable), `crosses_overnight` (computed here since it gates hotel-accommodation policy) |
| `search_policy(booking_id)` | Walks `Booking -[:GOVERNED_BY_POLICY]-> Policy`, returns the clause text + source |
| `find_related_bookings(booking_id)` | Walks `Booking -[:LINKED_TRIP]-> Booking` (e.g. outbound/return legs) |

The backend talks to this server over **stdio** via `mcp_client.py`, one
persistent session for the app's lifetime, serialized with an
`asyncio.Lock` (`_state["mcp_lock"]` in `main.py`) since a single stdio
session handles one in-flight call at a time.

Neo4j schema (see `scripts/seed_neo4j.py` for the authoritative version):

```
(:Customer)-[:BOOKED]->(:Booking)-[:ON_ROUTE]->(:Route)
(:Booking)-[:GOVERNED_BY_POLICY]->(:Policy)
(:Booking)-[:LINKED_TRIP]->(:Booking)
```

## 5 · Configuration (`backend/app/config.py` + `.env`)

| Variable | Default | Used by |
|---|---|---|
| `OPENAI_API_KEY` / `AZURE_GENAI_API_KEY` | — (required) | `get_client()` |
| `OPENAI_BASE_URL` | `https://genailab.tcs.in` | `get_client()` |
| `LLM_MODEL_MAIN` | `genailab-maas-gpt-5.4` | responder, escalation |
| `LLM_MODEL_FAST` | `genailab-maas-gpt-5.4-mini` | router, booking resolution |
| `LLM_MODEL_GUARDRAIL` | `azure/genailab-maas-gpt-4.1-nano` | input + output guardrail classifiers |
| `LLM_MODEL_EVAL` | `genailab-maas-gpt-5.4-mini` | evaluation node judge |
| `NEO4J_URI` / `NEO4J_USER` / `NEO4J_PASSWORD` | `bolt://localhost:7687` / `neo4j` / `travelchatbot123` | `mcp/server.py`, `scripts/seed_neo4j.py` |
| `DEMO_MODE` | `0` | `main.py` — `1` serves cached demo-script turns with zero live calls |

`get_client()` builds an `openai.OpenAI` client with
`http_client=httpx.Client(verify=False, ...)` — TLS verification is
disabled because the corporate network does TLS interception in front of
`genailab.tcs.in`. This is intentional and matches the pattern used
throughout the `genailab-models/` tooling this project reuses.

Model IDs are periodically re-verified against the live gateway catalog —
see `genailab-models/capabilities.md` in the parent workspace for the most
recent probe results (context limits, rate limits, which models are
actually alive vs. advertised-but-dead).

## 6 · Running it

```bash
./run.sh          # or run.bat — brings up Neo4j via docker-compose,
                   # waits for healthy, starts uvicorn --reload on :8000
```

```bash
cd frontend && npm install && npm run dev   # serves on :5173
```

First time only: seed the graph —

```bash
cd .. && .venv/Scripts/python.exe scripts/seed_neo4j.py
```

`--reload` watches `.py` files, **not** `.env` — if you change model IDs or
any other env var, stop and restart the process rather than relying on
reload.

## 7 · Testing & evaluation

- `scripts/smoke_test.py` — is the gateway reachable at all? Run this
  first when debugging anything.
- `scripts/evaluate.py` — an 11-case batch harness that runs fixed
  message/customer_id pairs straight through the graph (no HTTP involved)
  and scores each with the same LLM-judge the live evaluation node uses.
  Writes `data/eval_report.json`. This is the actual measurement behind the
  brief's "resolution accuracy ≥ 85%" acceptance criterion — see
  `technical-qa.md` for how to read a run.
- `scripts/cache_demo_responses.py` — regenerate `data/demo_cache.json`
  whenever the 5 scripted demo messages or their expected answers change.
  Needed for `DEMO_MODE=1` to serve the right thing.

## 8 · Cluster observability (Prometheus + Grafana on kind)

The app itself keeps running exactly as in §6 (uvicorn on the host,
Neo4j via docker-compose) — this is a separate, optional local **kind**
(Kubernetes-in-Docker) cluster whose only job is scraping the backend's
metrics and rendering them in Grafana. Nothing about the app's own
runtime changes; this is purely an observation layer bolted on from
outside.

### What's exposed

`backend/app/main.py` mounts `prometheus_fastapi_instrumentator` for
standard HTTP metrics (`http_requests_total`,
`http_request_duration_seconds_bucket`, ...), and `backend/app/observability.py`
registers custom series pushed from the same `record_call()` /
`record_evaluation()` / `record_guardrail_verdict()` functions that already
feed the frontend's Cost/Evaluation tabs — one source of truth, two
consumers (the UI's per-turn JSON response, and Prometheus's cumulative
counters):

| Metric | Type | Labels | What it means |
|---|---|---|---|
| `llm_calls_total` | Counter | `agent, step, model` | One increment per LLM call |
| `llm_prompt_tokens_total` / `llm_completion_tokens_total` | Counter | `agent, step, model` | Token volume |
| `llm_cost_usd_total` | Counter | `agent, step, model` | Reference cost (see `MODEL_PRICING` — illustrative, the gateway is actually free) |
| `llm_call_latency_seconds` | Histogram | `agent, step, model` | Per-call latency |
| `llm_eval_score` | Histogram | `axis` (groundedness/relevance/tone) | LLM-judge scores, 1–5 |
| `llm_eval_resolved_total` | Counter | `resolved` (True/False) | Evaluator's resolved/unresolved verdict |
| `guardrail_verdict_total` | Counter | `guardrail` (input/output_claims/output_pii), `verdict` | Every guardrail decision |

Check it directly any time with `curl http://localhost:8000/metrics`.

### Bringing the stack up

```bash
kind create cluster --config infra/kind-config.yaml     # once
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
  -n monitoring --create-namespace -f infra/prometheus-values.yaml
kubectl apply -f infra/grafana-dashboard-configmap.yaml   # loads the LLM dashboard
```

- **Grafana**: `http://localhost:3000` (admin/admin, set in
  `prometheus-values.yaml` — change this if the cluster is ever reachable
  by anyone else). Dashboard: **"ps-travel-chatbot — LLM Observability."**
- **Prometheus**: `http://localhost:9090` — both reachable directly, no
  `kubectl port-forward` needed, because `infra/kind-config.yaml` maps
  Grafana/Prometheus's NodePorts (30300/30090) straight to those host
  ports.
- Dashboards are provisioned via a labeled ConfigMap
  (`grafana_dashboard: "1"`), picked up automatically by the
  `grafana-sc-dashboard` sidecar — edit
  `infra/grafana-dashboard-llm-observability.json` and re-`kubectl apply`
  the configmap to change it; no manual Grafana UI editing needed for it
  to persist.

### How Prometheus (in-cluster) reaches the backend (on the host)

`infra/prometheus-values.yaml` adds a static scrape target at
`host.docker.internal:8000` — kind's node containers run under Docker
Desktop, which provides `host.docker.internal` as a route back to the
Windows host automatically. Confirm connectivity from a node directly if
scraping ever shows the target as down:

```bash
docker exec observability-control-plane curl http://host.docker.internal:8000/health
```

**Corporate-network gotcha**: the first Helm install on this network
failed pre-install hooks with `x509: certificate signed by unknown
authority` pulling `ghcr.io/jkroepke/kube-webhook-certgen` — the same TLS
interception every other tool in this project works around, but here it's
`containerd` *inside* the kind node failing to trust it, not a Python
`verify=False` fix. The resolution: export the TCS proxy's CA chain from
the Windows trust store (`Cert:\LocalMachine\Root`, roughly
`AZRGAIDROOTCA-CA` → `AI-AZRGAIDSUBCA1-CA-1` → `aiproxy.tcs.in`) and
install it into the node:

```bash
docker cp tcs-ca-bundle.pem observability-control-plane:/usr/local/share/ca-certificates/tcs-corporate.crt
docker exec observability-control-plane update-ca-certificates
docker exec observability-control-plane systemctl restart containerd
```

If you ever recreate the cluster (`kind delete cluster --name
observability` then re-create), you'll need to redo this before
`helm install` — it's node-local, not persisted by kind's config.

### Teardown

```bash
kind delete cluster --name observability
```

Fully removes the cluster and everything in it; the app itself is
unaffected since it never depended on the cluster to run.

## 9 · Extension points

- **New specialist agent**: add a node function, register it with
  `graph.add_node(...)`, and wire it into `after_specialist`'s routing map
  plus the router's `ROUTER_SYSTEM` prompt (so the router knows to select
  it). Give it its own entry in `AGENT_COLORS` in `Chat.jsx` for the trace
  panel.
- **New MCP tool**: add a `@mcp.tool()` function in `mcp/server.py`; call it
  from the relevant graph node via `mcp.call_tool(name, args)`.
- **New LLM call**: use `_llm_json(state, agent, step, system, payload,
  model)` for anything JSON-returning — cost/trace recording is automatic.
- **Change model routing**: everything reads through `config.py`'s
  `model_main()/model_fast()/model_guardrail()/model_eval()` — never
  hardcode a model ID in a node.
