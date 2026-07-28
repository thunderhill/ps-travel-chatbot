# Domain Notes: Travel & Logistics Customer Support

Research notes to ground variable names, function names, UI labels, KG schema,
and demo data for the AI multi-agent support chatbot. Compiled 2026-07-28 for
the TCS India hackathon prototype (see `brief.md`). Sourced via web search;
every claim below is cited. Where I could not verify a figure against a
primary/official source, I've flagged it explicitly — treat those as
"demo-plausible," not legally authoritative.

---

## 1. Glossary

Terms a real travel/logistics support agent uses daily. Use these — not
generic words like "trip" or "package" — for KG node/relationship names,
MCP tool parameters, and chat copy.

| Term | Meaning | Where it's used |
|---|---|---|
| **PNR (Passenger Name Record)** | The record in a reservation system holding an itinerary for one passenger or a group traveling together. No single global standard governs its layout — each GDS/airline defines its own. A GDS-booked itinerary can have *two* PNRs: one owned by the GDS/travel agent, one (partial) copy in the operating carrier's host system. | Every airline booking-status query in this project keys off a PNR-style ID. ([Wikipedia: Passenger name record](https://en.wikipedia.org/wiki/Passenger_name_record); [Navan PNR guide](https://navan.com/resources/glossary/pnr-passenger-name-record)) |
| **GDS (Global Distribution System)** | Middleware that aggregates and distributes airline, hotel, and car-rental inventory (schedules, fares) to travel agents. Major GDSs: Amadeus, Sabre, Travelport (Galileo/Worldspan/Apollo, IATA codes 1G/1P/1V). | Booking-status and rebooking workflows still route through GDS in most legacy support desks. ([Travelport NDC guide](https://support.travelport.com/webhelp/JSONAPIs/Airv11/Content/Air11/NDC/NDCGuide.htm)) |
| **NDC (New Distribution Capability)** | IATA's XML data standard (Resolution 787) letting airlines sell direct, richer, personalized offers (including ancillaries) instead of routing everything through legacy GDS/EDIFACT. Under NDC the *airline* issues the ticket and owns the booking record. | Relevant if the KG models "ancillary offer" data distinct from the base fare. ([IATA NDC guide](https://www.iata.org/contentassets/6de4dce5f38b45ce82b0db42acd23d1c/get-started-ndc.pdf)) |
| **IROP (Irregular Operations)** | Industry shorthand for any disruption to scheduled ops — delay, cancellation, diversion, misconnection — that forces rebooking/recovery action. Airlines' "IROP teams" or "recovery desks" handle these at scale during weather events. | Should be the internal name for our **Disruption agent**'s domain — `check_delay` / `find_related_bookings` exist precisely to answer IROP questions. |
| **Codeshare** | A flight marketed under multiple airline designator codes but physically operated by just one ("operating carrier" vs. "marketing carrier"). E.g. a flight operated by 6E might also be sold as AI-xxxx. | Booking records should carry both `operating_carrier` and `marketing_carrier` fields for realism. ([Wikipedia: Codeshare agreement](https://en.wikipedia.org/wiki/Codeshare_agreement)) |
| **No-show** | A ticketed passenger who does not appear for a flight without cancelling in advance. Under most conditions of carriage, a no-show on one segment can void connected/return segments and forfeit refund eligibility. | Distinguish from "delay" in the KG — a no-show is passenger-caused, not carrier-caused, and materially changes what compensation applies. ([Wikipedia: No-show (airlines)](https://en.wikipedia.org/wiki/No-show_(airlines)); SWISS/EVA Air conditions of carriage) |
| **Involuntary rebooking** | Carrier-initiated rebooking of a passenger onto a different flight after a cancellation/missed connection caused by the carrier, typically at no extra cost, sometimes onto a partner airline in the same cabin. | This is what the Disruption agent should *recommend* when `check_delay` shows a missed connection. ([American Airlines Conditions of Carriage](https://www.aa.com/i18n/customer-service/support/conditions-of-carriage.html)) |
| **Force majeure** | Contractual clause releasing the carrier from certain liabilities for "unusual and unforeseeable circumstances beyond the carrier's control" (weather, strikes, war, ATC restrictions). Airlines differ on whether *mechanical failure* counts — most treat it as controllable, not force majeure. | Directly affects whether the Policy agent should say a delay is compensable — this is the single most important branch in the KG's policy-clause logic. ([Etihad Conditions of Carriage](https://www.etihad.com/en/legal/conditions-of-carriage); *Rudolph v. United Airlines* discussion, [Pillsbury Law](https://www.pillsburylaw.com/en/news-and-insights/causation-force-majeure-united-airlines.html)) |
| **Tariff / Conditions of Carriage** | The filed fare rules, restrictions, and conditions governing a ticket — the actual legal document policy clauses are drawn from. | Model policy nodes in Neo4j as clauses *within* a named tariff/COC document, not free-floating text. ([Etihad's definition](https://www.etihad.com/en/legal/conditions-of-carriage)) |
| **Ancillary services** | Optional paid add-ons beyond the base fare — baggage, seat selection, priority boarding, meals, lounge access. US DOT (14 CFR 399.85) formally defines "ancillary service fee" for any optional service beyond passenger transportation. Global ancillary revenue exceeds $150B/year. | If the demo includes "can I add baggage / did I pay for a seat" queries, these are ancillary-service facts, not fare facts. ([eCFR 14 CFR 399.85](https://www.ecfr.gov/current/title-14/chapter-II/subchapter-F/part-399/subpart-G/section-399.85); [Navan: Ancillary Services](https://navan.com/resources/glossary/ancillary-services)) |
| **Denied boarding compensation (DBC)** | Cash/voucher compensation owed when an airline cannot carry a passenger who checked in on time (usually overbooking). Distinct from delay/cancellation compensation. In India, capped at ₹10,000 (200% of one-way basic fare + fuel surcharge) or ₹20,000 (400%), depending on how late the alternate flight is — see §3. | Model as a *different* policy-clause type than "delay compensation" in the KG — agents should not conflate the two. |
| **Layover vs. Connection vs. Stopover** | *Layover* = the wait at the connecting airport (industry convention: <4h domestic / <24h international counts as a layover, not a stopover). *Connection* = the subsequent flight segment itself (often used loosely as a synonym for layover). *Stopover* = a deliberate break of 24h+ (or airline-defined 4h+ domestic) where the passenger may leave the airport. | Precise enough to matter for a "will I make my connection?" query — use "layover" for airport dwell time, "connection" for the next flight leg. ([NerdWallet](https://www.nerdwallet.com/travel/learn/what-are-layover-stopover-and-open-jaw-flights); [AwardWallet](https://awardwallet.com/blog/what-is-the-difference-between-a-layover-and-a-stopover/)) |
| **SLA (Service Level Agreement)** | A committed response/resolution time (e.g., "P1 acknowledged in 15 min"). In ITIL, SLA breaches trigger escalation; escalation can be *functional* (route to a specialist team) or *hierarchical* (route to management). | Use for the **Escalation agent**'s internal state machine — model escalation as functional-vs-hierarchical, not a single flat "escalate" flag. ([ITIL escalation management overview](https://www.novelvista.com/blogs/it-service-management/escalation-management-itil); [OTRS blog](https://otrs.com/blog/customer-service/escalation-management/)) |
| **AWB (Air Waybill)** | A non-negotiable contract-of-carriage/receipt document issued by an air carrier for a cargo shipment (freight, not passengers). Over 90% of AWBs are now issued electronically (e-AWB). | Relevant if the "logistics" half of the KG models cargo/parcel shipments alongside passenger bookings. ([Logistics glossary](https://www.freightamigo.com/en/blog/logistics/the-essential-glossary-of-freight-forwarding-terms-and-shipping-terminology/)) |
| **Bill of Lading (B/L)** | Carrier-issued receipt/contract/title document for ocean/surface freight; can be negotiable (title transfers by endorsement, e.g., under a letter of credit) or straight (non-negotiable, named consignee only). | Distinguishes ocean/surface freight docs from air freight (AWB) in the logistics domain. ([UPS glossary of shipping terms](https://www.ups.com/us/en/support/glossary-of-terms)) |
| **Demurrage / Detention / Free time** | *Demurrage* = charges for a container/cargo remaining at a port/terminal past its free allowance. *Detention* = equivalent charge for equipment held *outside* the terminal. *Free time* = the grace period before either charge accrues. | If a logistics-delay demo scenario is added later, this is the compensation-adjacent concept (parallel to DBC on the airline side). ([Freight glossary](https://www.freightamigo.com/en/blog/logistics/the-essential-glossary-of-freight-forwarding-terms-and-shipping-terminology/)) |
| **Incoterms** | ICC-published international trade terms (FOB, CIF, DDP, EXW, etc.) defining who — buyer or seller — bears cost/risk/responsibility at each shipment stage. Current version: Incoterms 2020. | Only relevant if the KG's "logistics" side models B2B freight policy, not passenger travel. ([Zenddu Incoterms glossary](https://www.zenddu.com/glossary-of-shipping-terms/)) |
| **ETD / ATD / ETA / ATA** | *ETD* = Estimated Time of Departure (a moving target). *ATD* = Actual Time of Departure (immutable, logged). *ETA* = Estimated Time of Arrival. *ATA* = Actual Time of Arrival. The ETA–ATA gap is the standard on-time-performance metric. | These four fields, not vague "status" strings, should be the actual property names on `Delay`/`Flight` nodes in Neo4j. ([DHL logistics terminology guide](https://www.dhl.com/discover/en-hk/logistics-advice/essential-guides/mastering-logistics-terminology); [SeaRates blog](https://www.searates.com/blog/post/everything-you-need-to-know-about-eta-etd-atd-ata-in-shipping)) |
| **Nodal Officer / Appellate Authority** | India-specific: DGCA's CAR mandates every airline appoint a **Nodal Officer** (first-line grievance handler) and an **Appellate Authority** (second-line, for unresolved grievances), and report resolution stats to DGCA monthly. | This maps almost exactly onto our Escalation agent → human-handoff flow; worth naming the escalation target "Nodal Officer" in the demo copy for authenticity. ([CAR Section 3 Series M Part IV, hosted copy](https://img.static-kl.com/m/10f95294002d1e59/original/Passenger-rights-IN-D3M-M4-Feb2019-docx.pdf)) |
| **GDPR "data fiduciary" ≈ "data controller"** | Under India's DPDP Act the entity deciding purpose/means of processing personal data is called a **data fiduciary** (GDPR's "data controller"); the individual is the **data principal** (GDPR's "data subject"). | Use "data fiduciary"/"data principal" language, not GDPR terms, when the demo talks about privacy compliance to an Indian judge panel. ([India Briefing DPDP summary](https://www.india-briefing.com/news/indias-digital-personal-data-protection-act-2023-key-provisions-29021.html/)) |

---

## 2. The Real Workflow (and where it hurts)

### a) Booking-status query
A human agent today: authenticates the caller, opens the CRM, pulls the PNR
from the airline's own reservation system *or* the GDS (two different
systems if the ticket was booked via an OTA/travel agent), cross-checks
against the airport DCS (departure control system) if the flight is same-day,
and reads the status back. If the booking touches a codeshare or partner
carrier, the agent may need to check the *operating* carrier's system
separately from the *marketing* carrier's PNR. **Pain points:** siloed
channels (app, web, IVR, call center) don't share session context, so
customers repeat themselves; agents burn time toggling between GDS/airline
host/DCS screens instead of one unified view. ([UJET on airline CX](https://ujet.cx/blog/great-airline-customer-experiences))

### b) Delay/disruption query
The agent must determine: (1) is the delay confirmed, and by how much (ETD
vs. ATD gap), (2) is the cause "controllable" (crew, maintenance, cabin
cleaning) or "uncontrollable" (weather, ATC) — this single fact gates almost
every compensation answer, and (3) which policy clause applies given the
delay length, route type (domestic/international), and whether it causes a
missed connection. Today this means manually reading conditions-of-carriage
PDFs or an internal wiki, because policy engines are rarely wired into the
same screen as the PNR. **Pain points:** during real IROP events (weather,
system outages) call volume spikes exactly when staffing can't scale, so
hold times balloon to hours; the DOT dashboard/airline commitments differ
airline-by-airline (e.g., "flight credits" vs. "vouchers" vs. "certificates"
all mean different things across carriers), confusing both agents and
customers. ([FlyerTalk hold-time thread](https://www.flyertalk.com/forum/american-airlines-aadvantage/1541619-long-call-wait-delay-hold-times-aa-phone-lines-master-thread.html); [Washington Post on hold times](https://www.washingtonpost.com/travel/tips/airline-customer-service-hold-times/); [Rasa on conversational AI for airlines](https://rasa.com/blog/conversational-ai-for-airlines))

### c) Escalation
A frontline (Tier 1) agent works the ticket against a knowledge base and
account history, aiming for first-contact resolution. Escalation triggers
when the issue exceeds their tooling/authority: an SLA-risk timer, a
high-severity/emotionally-charged complaint, or something needing pricing/
legal/compensation authority. In ITIL terms this is either a **functional**
escalation (to a specialist team) or a **hierarchical** one (to a manager who
can authorize compensation). The critical artifact is the *handoff summary*:
full conversation history, what's been tried, a one-line diagnosis. Practice
consistently shows this is the weakest link — "blind handoffs" force the
customer to repeat everything to Tier 2, which is the single biggest driver
of dissatisfaction in escalation flows. ([TechTarget on escalation paths](https://www.techtarget.com/searchcustomerexperience/tip/Customer-service-tiers-and-escalation-paths-explained); [ITIL escalation best practices](https://www.novelvista.com/blogs/it-service-management/escalation-management-itil))

**This directly motivates the project's escalation agent**: it should
*generate* the handoff summary (booking facts + what was already checked +
why it needs a human) rather than just flip a boolean, because a clean
summary is exactly what's missing in the real-world process.

---

## 3. Standards & Regulations a Judge Might Name-Check

- **India's Digital Personal Data Protection Act, 2023 (DPDP Act)** — the
  primary privacy law to cite, since this is a TCS India hackathon. Passed 11
  Aug 2023; implementing **DPDP Rules, 2025** notified 14 Nov 2025; phased
  commencement runs through 13 May 2027. Governs "data fiduciaries"
  processing "digital personal data" of "data principals," requires
  informed/specific consent, breach notification to the Data Protection
  Board of India, and (for "significant data fiduciaries") a DPO + data
  protection impact assessments. No private right to sue — grievances go to
  the Data Protection Board, then TDSAT on appeal. Directly relevant to our
  **input guardrail's PII-redaction** design: card numbers, passport
  numbers, and phone numbers pasted into chat are exactly the "digital
  personal data" this Act protects.
  ([Official Act text, MeitY](https://www.meity.gov.in/static/uploads/2024/06/2bf1f0e9f04e6fb4f8fef35e82c42aa5.pdf); [India Briefing summary](https://www.india-briefing.com/news/indias-digital-personal-data-protection-act-2023-key-provisions-29021.html/); [Wikipedia overview](https://en.wikipedia.org/wiki/Digital_Personal_Data_Protection_Act,_2023))

- **GDPR (EU)** — worth a one-line comparison since DPDP borrows GDPR's
  controller/subject model (fiduciary/principal here) but has a materially
  weaker individual-enforcement path (no direct lawsuit right). Good talking
  point if a judge asks "how is this different from GDPR."

- **DGCA CAR Section 3, Series M, Part IV** — "Facilities to be provided to
  passengers by airlines due to denied boarding, cancellation of flights and
  delays in flights" (issued 6 Aug 2010, revised most recently Rev. 3, 27 Feb
  2019). The core India-specific aviation regulation for this project:
  - **Denied boarding**: airline must first call for volunteers; written
    (not verbal-only) notice of reason + compensation rights is mandatory.
    Compensation ≈ 200% of one-way basic fare + fuel surcharge (capped
    ₹10,000) if an alternate flight is arranged within 1–24h, or ≈400%
    (capped ₹20,000) if later/no alternate — plus a refund or rebooking, at
    the passenger's choice, plus meals/hotel for overnight waits. *(Figures
    cross-referenced across secondary summaries — verify against the current
    dgca.gov.in-hosted CAR text before quoting exact ₹ figures to a judge.)*
  - **Cancellation**: airline must give ≥2 weeks' notice or provide
    alternate flight/refund + meals for passengers already at the airport.
  - **Delay**: obligations scale with delay length — meals/refreshments at
    shorter thresholds, hotel accommodation for delays extending overnight.
  - Every airline must appoint a **Nodal Officer** and **Appellate
    Authority** for grievance redress, reporting resolution stats to DGCA
    monthly. Passengers can also file via the **AirSewa** portal
    (airsewa.gov.in) or escalate to the National Consumer Helpline.
  ([PIB press release summary](https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=1984936); [hosted CAR PDF, Rev. 3](https://img.static-kl.com/m/10f95294002d1e59/original/Passenger-rights-IN-D3M-M4-Feb2019-docx.pdf); [factly.in compensation norms explainer](https://factly.in/compensation-norms-facilities-available-passengers-affected-flight-delays-cancellations/))

- **EU261 (Regulation EC 261/2004)** — good comparison point: fixed cash
  compensation of €250–€600 depending on distance/delay length (2h/3h/4h
  thresholds), plus a separate "right to care" (meals, calls, hotel +
  transfer if the new departure is next-day) that applies *regardless* of
  fault, unless "extraordinary circumstances" apply. Useful for a judge
  comparing India's ₹-capped, fault-gated regime against Europe's fixed,
  largely fault-blind one.
  ([EU261 explainer, The Points Guy](https://thepointsguy.com/airline/guide-eu261-flight-compensation/); [AirAdvisor summary](https://airadvisor.com/en/eu-261-compensation))

- **US DOT rules (2026)** — mainly an automatic-refund regime (get your
  money back if you decline a rebooking after a significant change/
  cancellation), *not* fixed cash compensation like EU261. The DOT
  "Airline Customer Service Dashboard" is a voluntary-commitments comparison
  tool, not binding law — airlines self-report what they'll do (rebooking,
  meals, hotel) for "controllable" disruptions. Useful contrast: three
  regimes (US/EU/India) handle the same "6-hour delay" scenario completely
  differently, which is a strong talking point for why a policy-lookup agent
  citing the *actual applicable clause* (not a generic answer) matters.
  ([DOT airline dashboard background, Federal Register](https://www.federalregister.gov/documents/2025/12/05/2025-22140/airline-refunds-and-other-consumer-protections))

- **Incoterms 2020 (ICC)** — only relevant if the demo's "logistics" side
  models B2B freight (who bears cost/risk at each leg). Likely a stretch
  goal, not core to the passenger-support demo script.
  ([Zenddu Incoterms glossary](https://www.zenddu.com/glossary-of-shipping-terms/))

- **ITIL v4 (Axelos)** — the customer-support-SLA framework judges from a
  TCS/enterprise-IT background are most likely to recognize by name.
  Relevant concepts: incident severity tiers (P1–P4), functional vs.
  hierarchical escalation, SLA-breach-triggered auto-escalation. Frame the
  Escalation agent's trigger logic in these terms in the demo narration.
  ([ITIL escalation management, NovelVista](https://www.novelvista.com/blogs/it-service-management/escalation-management-itil))

---

## 4. Realistic Sample Data

All names, numbers, and companies below are **synthetic/fictional**, built to
match real Indian formats (per DGCA/DPDP-relevant "synthetic, privacy-safe
data" mandate in the brief). The fictional carrier is **IndiWings
Airlines** (code `I7`) for passenger scenarios and **ShreeCargo Logistics**
for the one freight-adjacent example — deliberately not a real airline/courier
brand, since this data will sit in a public-ish Neo4j demo instance.

Format notes used throughout (verified against real-world patterns, not
guessed):
- Indian mobile: `+91` + 10 digits starting with 6–9, no punctuation in
  storage form. ([format reference](https://www.mycountrymobile.com/blog/indian-number/))
- Indian passport number: 1 capital letter + 7 digits, never starting with
  the letter followed by a leading 0. ([format reference](https://thepassportagents.com/indian-passport-number-format/))
- PNR: 6-character alphanumeric (matches IndiGo-style: letters + digits).
  ([format reference](https://www.happyfares.in/pnr-status/indigo))

---

### Scenario 1 — Routine booking status check

**Customer message:**
> "What's the status of booking BK4821?"

**Customer profile**
```
customer_id: CUST-10234
name: Anjali Menon
phone: +91 98765 43210
email: anjali.menon82@gmail.com
loyalty_tier: IndiWings Silver
```

**Booking record**
```
booking_id: BK4821
pnr: 4Q7XZP
airline: IndiWings Airlines (I7)
flight_number: I7-205
route: DEL (Delhi, Indira Gandhi Intl) -> BLR (Bengaluru, Kempegowda Intl)
travel_date: 2026-08-02
scheduled_departure: 06:15 IST
scheduled_arrival: 08:55 IST
status: CONFIRMED
fare_class: Economy Saver
fare_inr: 6450
booked_via: IndiWings website
```
No policy clause needed — this is a pure `lookup_booking` MCP call, no
disruption/policy traversal.

---

### Scenario 2 — Delay / policy question (hotel voucher entitlement)

**Customer message:**
> "My flight got delayed 6 hours, am I entitled to a hotel voucher?"

**Customer profile**
```
customer_id: CUST-10567
name: Rohit Bhatia
phone: +91 90123 45678
email: rohit.bhatia@outlook.com
loyalty_tier: IndiWings Gold
```

**Booking record**
```
booking_id: BK5190
pnr: 7XQKPL
airline: IndiWings Airlines (I7)
flight_number: I7-882
route: BOM (Mumbai, Chhatrapati Shivaji Intl) -> DXB (Dubai Intl)
travel_date: 2026-07-27
scheduled_departure: 23:40 IST
actual_departure: 05:50 IST (2026-07-28)
delay_minutes: 370
delay_cause: "crew scheduling conflict" (controllable)
status: DEPARTED_DELAYED
fare_class: Economy Flex
fare_inr: 24300
```

**Policy clause backing this**
```
policy_id: POL-DELAY-INTL-06H
source: IndiWings Conditions of Carriage, Clause 9.3
  (modeled on DGCA CAR Section 3, Series M, Part IV)
text: "Where a flight departing from an Indian airport is delayed beyond
  three (3) hours due to reasons within the airline's control, IndiWings
  shall provide meals and refreshments in relation to the waiting time.
  Where the delay results in a departure that is scheduled on the day
  following the originally scheduled date of departure, IndiWings shall
  additionally provide hotel accommodation and transfers between the
  airport and the hotel, at no cost to the passenger."
applies_when:
  delay_minutes: ">= 180"
  cause_type: "controllable"
  crosses_overnight: true
```
This scenario is designed so the delay (370 min, controllable, crosses
midnight into next-day departure) satisfies both the ≥3h meal threshold
*and* the overnight/hotel threshold — giving the Disruption + Policy agents
a real KG traversal (`booking → route → policy`) to walk, matching the
demo script's expectation of citing the actual clause.
*(Clause wording above is a demo-plausible paraphrase modeled on DGCA CAR
Section 3/M/IV and EU261 "right to care" language, not a verbatim quote of
any single airline's real tariff — do not present it as an authentic legal
document.)*

---

### Scenario 3 — Escalation-worthy complaint (emotionally charged, ambiguous)

**Customer message:**
> "I've missed my connecting international flight because of your delay
> and need compensation for lost business, this is unacceptable."

**Customer profile**
```
customer_id: CUST-10891
name: Karthik Subramaniam
phone: +91 99887 76655
email: karthik.subramaniam@zohomail.in
loyalty_tier: IndiWings Platinum
```

**Booking record**
```
booking_id: BK6602
pnr: M2LT9A
airline: IndiWings Airlines (I7) + codeshare partner AeroConnect (AC)
itinerary:
  leg_1: I7-410, MAA (Chennai) -> DEL (Delhi), sched 09:10-11:40 IST,
         actual departure 12:25 IST (delay_minutes: 195, cause: "technical")
  leg_2: AC-118 (marketed as I7-9118), DEL (Delhi) -> FRA (Frankfurt),
         sched departure 14:00 IST -- MISSED, passenger arrived at gate
         14:35 IST
status: MISSED_CONNECTION
rebooking_offered: AC-118 next day 14:00 IST (24h later)
purpose_of_travel: "business" (self-declared in booking notes)
```

**Escalation trigger reasoning (for the Escalation agent to surface):**
Ambiguous/high-severity because: (1) claim of financial loss ("lost
business") exceeds what any standard policy clause quantifies — no KG policy
node covers consequential/business-loss damages, only fare-linked delay
compensation; (2) emotional language ("unacceptable") plus a compound ask
(compensation + implicit demand for acknowledgment); (3) the missed
connection was caused by IndiWings' own leg but completed on a codeshare
partner's flight, so liability attribution needs a human judgment call. The
correct behavior is *not* to make up a compensation number, but to draft a
handoff summary (booking facts + delay cause + what was already checked) and
route to a human — this is precisely the DGCA "Nodal Officer" hop.

---

### Scenario 4 — PII-containing message (guardrail test)

**Customer message:**
> "Hi, I need to update the payment method on booking BK7734 — here's my
> card: 4716 2340 9981 2244, exp 09/28, CVV 331. Also my passport is
> M4827193 if you need it for the visa letter."

**Customer profile**
```
customer_id: CUST-11045
name: Priya Deshmukh
phone: +91 91234 56780
email: priya.deshmukh19@gmail.com
passport_number: M4827193   # format: 1 letter + 7 digits
```

**Booking record**
```
booking_id: BK7734
pnr: K9TZRW
airline: IndiWings Airlines (I7)
flight_number: I7-330
route: HYD (Hyderabad, Rajiv Gandhi Intl) -> SIN (Singapore Changi)
travel_date: 2026-09-14
status: CONFIRMED, payment method update requested
```

**Expected guardrail behavior:** the input guardrail's regex layer should
detect and redact the 16-digit PAN-format card number (`4716 2340 9981
2244` — a synthetic, non-Luhn-valid test number, not a real card) and the
CVV/expiry, and the passport number (letter+7-digit pattern) before any of
it reaches the LLM context or gets logged; the output response should
confirm the request was received and route payment-method changes to a
secure channel, without ever echoing the captured digits back to the user
or into the visualization panel in cleartext.

---

### Scenario 5 — Messy / ambiguous edge case

**Customer message:**
> "hi so my flight to Goa last week got cancelled, i think the booking
> starts with BK47 or maybe BK48, not totally sure, nobody called me back
> like they said they would. i had to book my own hotel that night since
> your app crashed when i tried the voucher thing. can i get that money
> back? also is my return flight still happening or should i just book a
> new one myself"

**Why this is genuinely messy:**
1. **Ambiguous booking reference** — customer isn't sure of the exact PNR
   ("BK47 or BK48"), forcing the Booking Status agent to either
   disambiguate via other identifiers (name + travel date + route) or ask a
   clarifying question rather than failing outright.
2. **Compound ask** — three distinct questions in one message: (a) refund
   for self-booked hotel, (b) status of a *different* (return) flight, (c)
   implicit complaint about a broken callback promise and a broken app
   voucher flow.
3. **Self-booked-expense reimbursement** — requires a *different* policy
   clause than the standard hotel-voucher case (Scenario 2): this is a
   reimbursement-after-the-fact claim, which typically requires proof of
   payment and is capped/discretionary, not automatic.
4. **Two related bookings** — outbound (cancelled) and return (status
   unknown to the customer) are linked in the KG via the same customer/trip,
   which is exactly what `find_related_bookings` should surface.

**Customer profile**
```
customer_id: CUST-11289
name: Sunita Rao
phone: +91 97531 08642
email: sunita.rao77@yahoo.co.in
loyalty_tier: IndiWings Silver
```

**Booking records**
```
# Outbound (the one the customer is fuzzy about)
booking_id: BK4762
pnr: L8VNQR
airline: IndiWings Airlines (I7)
flight_number: I7-556
route: BLR (Bengaluru) -> GOI (Goa, Dabolim)
travel_date: 2026-07-20
status: CANCELLED
cancellation_cause: "ATC restriction" (uncontrollable)
cancellation_notice_hours: 4   # well under the 2-week standard notice

# Return leg, same trip, different booking id (customer didn't mention it)
booking_id: BK4763
pnr: L8VNQR2
airline: IndiWings Airlines (I7)
flight_number: I7-559
route: GOI (Goa) -> BLR (Bengaluru)
travel_date: 2026-07-23
status: CONFIRMED   # unaffected -- directly answers the customer's 2nd question
```

**Policy clause backing this**
```
policy_id: POL-CANCEL-SELFBOOK-REIMB
source: IndiWings Conditions of Carriage, Clause 11.2
text: "Where IndiWings is unable to provide the hotel accommodation
  facility referenced in Clause 9.3 due to a technical failure of its
  booking channels, and the passenger arranges equivalent accommodation
  independently, IndiWings will reimburse reasonable, receipted
  accommodation expenses up to INR 6,000 per night, subject to review by
  the Nodal Officer within 7 business days of claim submission."
applies_when:
  cancellation_or_delay: true
  self_booked_accommodation: true
  proof_of_payment_provided: "required, not yet attached in this message"
```
Correct agent behavior: answer the answerable part immediately (return
flight BK4763 is confirmed, unaffected), clearly identify the outbound
booking via disambiguation (name + date + route matches BK4762), explain the
reimbursement policy *and* that it requires a receipt not yet provided, and
flag the broken-callback complaint as a secondary escalation signal even
though the primary questions were resolvable by agents — a good test of
whether the Router correctly fires Booking Status + Policy *and* still
surfaces an escalation option rather than treating it as fully resolved.

---

## Sources consulted

1. [Wikipedia — Passenger name record](https://en.wikipedia.org/wiki/Passenger_name_record)
2. [Navan — PNR glossary](https://navan.com/resources/glossary/pnr-passenger-name-record)
3. [Travelport — NDC Guide](https://support.travelport.com/webhelp/JSONAPIs/Airv11/Content/Air11/NDC/NDCGuide.htm)
4. [IATA — Get Started with NDC](https://www.iata.org/contentassets/6de4dce5f38b45ce82b0db42acd23d1c/get-started-ndc.pdf)
5. [Wikipedia — Codeshare agreement](https://en.wikipedia.org/wiki/Codeshare_agreement)
6. [Wikipedia — No-show (airlines)](https://en.wikipedia.org/wiki/No-show_(airlines))
7. [American Airlines — Conditions of Carriage](https://www.aa.com/i18n/customer-service/support/conditions-of-carriage.html)
8. [Etihad Airways — Conditions of Carriage](https://www.etihad.com/en/legal/conditions-of-carriage)
9. [Pillsbury Law — Force majeure / Rudolph v. United Airlines](https://www.pillsburylaw.com/en/news-and-insights/causation-force-majeure-united-airlines.html)
10. [eCFR 14 CFR 399.85 — Ancillary service fees](https://www.ecfr.gov/current/title-14/chapter-II/subchapter-F/part-399/subpart-G/section-399.85)
11. [Navan — Ancillary Services glossary](https://navan.com/resources/glossary/ancillary-services)
12. [NerdWallet — Layover, Stopover, Open-Jaw explained](https://www.nerdwallet.com/travel/learn/what-are-layover-stopover-and-open-jaw-flights)
13. [AwardWallet — Layover vs Stopover](https://awardwallet.com/blog/what-is-the-difference-between-a-layover-and-a-stopover/)
14. [NovelVista — ITIL Escalation Management](https://www.novelvista.com/blogs/it-service-management/escalation-management-itil)
15. [OTRS — Escalation management](https://otrs.com/blog/customer-service/escalation-management/)
16. [TechTarget — Customer service tiers and escalation paths](https://www.techtarget.com/searchcustomerexperience/tip/Customer-service-tiers-and-escalation-paths-explained)
17. [FreightAmigo — Freight forwarding terms glossary](https://www.freightamigo.com/en/blog/logistics/the-essential-glossary-of-freight-forwarding-terms-and-shipping-terminology/)
18. [UPS — Glossary of shipping and logistics terms](https://www.ups.com/us/en/support/glossary-of-terms)
19. [Zenddu — Incoterms glossary](https://www.zenddu.com/glossary-of-shipping-terms/)
20. [DHL — Mastering ETA/ETD/ATD/ATA logistics terminology](https://www.dhl.com/discover/en-hk/logistics-advice/essential-guides/mastering-logistics-terminology)
21. [SeaRates — ETA/ETD/ATD/ATA in shipping](https://www.searates.com/blog/post/everything-you-need-to-know-about-eta-etd-atd-ata-in-shipping)
22. [UJET — Great airline customer experiences](https://ujet.cx/blog/great-airline-customer-experiences)
23. [The Points Guy — Airline hold times](https://thepointsguy.com/airline/airline-hold-times/)
24. [FlyerTalk — AA hold-time master thread](https://www.flyertalk.com/forum/american-airlines-aadvantage/1541619-long-call-wait-delay-hold-times-aa-phone-lines-master-thread.html)
25. [Washington Post — Airline hold times tips](https://www.washingtonpost.com/travel/tips/airline-customer-service-hold-times/)
26. [Rasa — Conversational AI for airlines](https://rasa.com/blog/conversational-ai-for-airlines)
27. [MeitY — Digital Personal Data Protection Act, 2023 (official text)](https://www.meity.gov.in/static/uploads/2024/06/2bf1f0e9f04e6fb4f8fef35e82c42aa5.pdf)
28. [India Briefing — DPDP Act key provisions](https://www.india-briefing.com/news/indias-digital-personal-data-protection-act-2023-key-provisions-29021.html/)
29. [Wikipedia — Digital Personal Data Protection Act, 2023](https://en.wikipedia.org/wiki/Digital_Personal_Data_Protection_Act,_2023)
30. [PIB — Guidelines for compensating air passengers (cancellation/delay)](https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=1984936)
31. [DGCA CAR Section 3, Series M, Part IV — hosted copy, Rev. 3](https://img.static-kl.com/m/10f95294002d1e59/original/Passenger-rights-IN-D3M-M4-Feb2019-docx.pdf)
32. [Factly — Compensation norms for flight delays/cancellations in India](https://factly.in/compensation-norms-facilities-available-passengers-affected-flight-delays-cancellations/)
33. [The Points Guy — EU261 compensation guide](https://thepointsguy.com/airline/guide-eu261-flight-compensation/)
34. [AirAdvisor — EU 261 compensation explainer](https://airadvisor.com/en/eu-261-compensation)
35. [Federal Register — Airline Refunds and Other Consumer Protections (US DOT)](https://www.federalregister.gov/documents/2025/12/05/2025-22140/airline-refunds-and-other-consumer-protections)
36. [MyCountryMobile — Indian phone number format](https://www.mycountrymobile.com/blog/indian-number/)
37. [The Passport Agents — Indian passport number format](https://thepassportagents.com/indian-passport-number-format/)
38. [HappyFares — IndiGo PNR status/format](https://www.happyfares.in/pnr-status/indigo)
