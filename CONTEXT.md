# Context: domain glossary and naming conventions

Full research with citations: `docs/domain-notes.md`. This file is the quick
reference — use these exact terms for KG labels, MCP tool params, agent
names, and UI copy so the codebase stays coherent.

## Naming conventions derived from the glossary

- **PNR** — the booking's alphanumeric locator (6-char, e.g. `4Q7XZP`), distinct
  from our internal `booking_id` (e.g. `BK4821`). Store both.
- **IROP (Irregular Operations)** — internal name for the disruption domain.
  The **Disruption agent** owns IROP questions.
- **ETD / ATD / ETA / ATA** — use these exact field names on `Flight`/`Delay`
  nodes, not a vague `status` string. `delay_minutes` = ATD − ETD (or ATA − ETA).
- **Controllable vs. uncontrollable cause** — the single fact that gates
  almost every compensation answer (crew/maintenance = controllable; weather/
  ATC = uncontrollable/force majeure). Model as `Delay.cause_type`.
- **Codeshare** — bookings carry both `operating_carrier` and
  `marketing_carrier`.
- **DBC (Denied Boarding Compensation)** — a distinct policy-clause type from
  delay compensation. Do not conflate.
- **Nodal Officer / Appellate Authority** — India/DGCA-specific escalation
  targets. Use "Nodal Officer" as the human-handoff target name in demo copy
  for authenticity (see DGCA CAR Section 3/M/IV).
- **Functional vs. hierarchical escalation (ITIL)** — the Escalation agent's
  state machine should distinguish these, not use one flat `escalate` boolean.
- **Data fiduciary / data principal** — DPDP Act terms (India's GDPR
  equivalent) to use in privacy-facing copy, not "controller/subject."
- **Layover** = airport dwell time; **connection** = the next flight leg;
  **stopover** = deliberate 24h+ break. Use precisely in disruption copy.
- **Tariff / Conditions of Carriage** — policy nodes in Neo4j are clauses
  *within* a named COC document (e.g. `IndiWings Conditions of Carriage,
  Clause 9.3`), not free-floating text.

## Fictional carrier for all demo data

**IndiWings Airlines** (code `I7`) — deliberately fictional, not a real
airline, since this data sits in a public-ish Neo4j demo instance. Logistics/
freight-adjacent examples use **ShreeCargo Logistics**.

## Glossary (condensed — see domain-notes.md for full citations)

| Term | One-line meaning |
|---|---|
| PNR | Reservation locator, GDS/airline-defined, 6-char alphanumeric |
| GDS | Middleware distributing airline/hotel inventory (Amadeus, Sabre, Travelport) |
| NDC | IATA's direct-distribution XML standard; airline owns the booking |
| IROP | Any disruption forcing rebooking/recovery — delay, cancel, divert, misconnect |
| Codeshare | One physical flight sold under multiple airline codes |
| No-show | Passenger doesn't appear without cancelling — forfeits connected segments |
| Involuntary rebooking | Carrier-initiated rebooking after a carrier-caused disruption |
| Force majeure | Carrier liability release for weather/strikes/ATC — not mechanical failure |
| Tariff / COC | The filed fare rules document policy clauses are drawn from |
| Ancillary services | Optional paid add-ons (bags, seats, meals) — distinct from fare facts |
| DBC | Denied boarding compensation — distinct from delay compensation |
| Layover / Connection / Stopover | Airport dwell time / next leg / deliberate 24h+ break |
| SLA | Committed response time; breach triggers ITIL functional/hierarchical escalation |
| AWB | Air waybill — cargo (not passenger) contract-of-carriage document |
| Bill of Lading | Ocean/surface freight's equivalent of an AWB, may be negotiable |
| Demurrage / Detention / Free time | Cargo port-storage overage charges and their grace period |
| Incoterms | ICC trade terms (FOB, CIF, DDP...) defining B2B cost/risk allocation |
| ETD/ATD/ETA/ATA | Estimated/Actual Departure/Arrival — the real status fields |
| Nodal Officer / Appellate Authority | India/DGCA-mandated escalation tiers |
| Data fiduciary / data principal | DPDP Act's terms for controller/subject |

## Relevant regulations (for policy clauses and demo narration)

- **DPDP Act 2023** (India) — governs the input guardrail's PII handling
- **DGCA CAR Section 3, Series M, Part IV** — India's delay/cancellation/DBC
  compensation rules; the primary source for our policy clauses
- **EU261** — good contrast point (fixed cash comp vs. India's fault-gated caps)
- **US DOT rules** — automatic-refund regime, useful third contrast point
- **ITIL v4** — frames the Escalation agent's severity/escalation-tier logic
