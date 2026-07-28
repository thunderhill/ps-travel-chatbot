"""Seed Neo4j with the demo knowledge graph. Idempotent — safe to rerun.

Schema (see CONTEXT.md for naming rationale):
  (:Customer {customer_id, name, phone, email, loyalty_tier, passport_number})
  (:Booking {booking_id, pnr, flight_number, route, travel_date, status,
             operating_carrier, marketing_carrier, fare_class, fare_inr,
             scheduled_departure, scheduled_arrival, actual_departure,
             delay_minutes, delay_cause, cause_type, cancellation_cause,
             cancellation_notice_hours})
  (:Route {code, origin, destination})
  (:Policy {policy_id, source, text, applies_when})

  (:Customer)-[:BOOKED]->(:Booking)
  (:Booking)-[:ON_ROUTE]->(:Route)
  (:Booking)-[:GOVERNED_BY_POLICY]->(:Policy)
  (:Booking)-[:LINKED_TRIP]->(:Booking)   # e.g. outbound <-> return leg
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from neo4j import GraphDatabase

from app.config import neo4j_config

# Rohit Bhatia is the hero persona for the scripted walkthrough (see
# backend/app/auth.py DEMO_CUSTOMER_ID) and owns most of the interesting
# multi-step scenarios. The other four customers each get at least one
# booking too (below) so logging in as any demo persona from Login.jsx
# gets a real, answerable chat session instead of a dead end.
CUSTOMERS = [
    dict(customer_id="CUST-10234", name="Anjali Menon", phone="+91 98765 43210",
         email="anjali.menon82@gmail.com", loyalty_tier="IndiWings Silver", passport_number=None),
    dict(customer_id="CUST-10567", name="Rohit Bhatia", phone="+91 90123 45678",
         email="rohit.bhatia@outlook.com", loyalty_tier="IndiWings Gold", passport_number=None),
    dict(customer_id="CUST-10891", name="Karthik Subramaniam", phone="+91 99887 76655",
         email="karthik.subramaniam@zohomail.in", loyalty_tier="IndiWings Platinum", passport_number=None),
    dict(customer_id="CUST-11045", name="Priya Deshmukh", phone="+91 91234 56780",
         email="priya.deshmukh19@gmail.com", loyalty_tier=None, passport_number="M4827193"),
    dict(customer_id="CUST-11289", name="Sunita Rao", phone="+91 97531 08642",
         email="sunita.rao77@yahoo.co.in", loyalty_tier="IndiWings Silver", passport_number=None),
]

DEMO_CUSTOMER_ID = "CUST-10567"

ROUTES = [
    dict(code="DEL-BLR", origin="DEL", destination="BLR"),
    dict(code="BOM-DXB", origin="BOM", destination="DXB"),
    dict(code="MAA-DEL", origin="MAA", destination="DEL"),
    dict(code="DEL-FRA", origin="DEL", destination="FRA"),
    dict(code="HYD-SIN", origin="HYD", destination="SIN"),
    dict(code="BLR-GOI", origin="BLR", destination="GOI"),
    dict(code="GOI-BLR", origin="GOI", destination="BLR"),
    dict(code="BLR-SIN", origin="BLR", destination="SIN"),
    dict(code="DEL-GOI", origin="DEL", destination="GOI"),
]

BOOKINGS = [
    dict(booking_id="BK4821", pnr="4Q7XZP", customer_id=DEMO_CUSTOMER_ID,
         route_code="DEL-BLR", flight_number="I7-205", travel_date="2026-08-02",
         scheduled_departure="06:15", scheduled_arrival="08:55", status="CONFIRMED",
         operating_carrier="I7", marketing_carrier="I7", fare_class="Economy Saver",
         fare_inr=6450, delay_minutes=None, delay_cause=None, cause_type=None,
         cancellation_cause=None, cancellation_notice_hours=None, policy_id=None),

    dict(booking_id="BK5190", pnr="7XQKPL", customer_id="CUST-10567",
         route_code="BOM-DXB", flight_number="I7-882", travel_date="2026-07-27",
         scheduled_departure="23:40", scheduled_arrival=None, status="DEPARTED_DELAYED",
         scheduled_departure_dt="2026-07-27T23:40:00+05:30",
         actual_departure_dt="2026-07-28T05:50:00+05:30",
         operating_carrier="I7", marketing_carrier="I7", fare_class="Economy Flex",
         fare_inr=24300, delay_minutes=370, delay_cause="crew scheduling conflict",
         cause_type="controllable", cancellation_cause=None,
         cancellation_notice_hours=None, policy_id="POL-DELAY-INTL-06H"),

    dict(booking_id="BK6602", pnr="M2LT9A", customer_id=DEMO_CUSTOMER_ID,
         route_code="MAA-DEL", flight_number="I7-410", travel_date="2026-07-28",
         scheduled_departure="09:10", scheduled_arrival="11:40", status="MISSED_CONNECTION",
         scheduled_departure_dt="2026-07-28T09:10:00+05:30",
         actual_departure_dt="2026-07-28T12:25:00+05:30",
         operating_carrier="I7", marketing_carrier="I7", fare_class="Business",
         fare_inr=41200, delay_minutes=195, delay_cause="technical",
         cause_type="controllable", cancellation_cause=None,
         cancellation_notice_hours=None, policy_id=None),
    dict(booking_id="BK6603", pnr="M2LT9A2", customer_id=DEMO_CUSTOMER_ID,
         route_code="DEL-FRA", flight_number="AC-118", travel_date="2026-07-28",
         scheduled_departure="14:00", scheduled_arrival=None, status="MISSED",
         operating_carrier="AC", marketing_carrier="I7", fare_class="Business",
         fare_inr=0, delay_minutes=None, delay_cause=None, cause_type=None,
         cancellation_cause=None, cancellation_notice_hours=None, policy_id=None),

    dict(booking_id="BK7734", pnr="K9TZRW", customer_id=DEMO_CUSTOMER_ID,
         route_code="HYD-SIN", flight_number="I7-330", travel_date="2026-09-14",
         scheduled_departure=None, scheduled_arrival=None, status="CONFIRMED",
         operating_carrier="I7", marketing_carrier="I7", fare_class="Economy",
         fare_inr=None, delay_minutes=None, delay_cause=None, cause_type=None,
         cancellation_cause=None, cancellation_notice_hours=None, policy_id=None),

    dict(booking_id="BK4762", pnr="L8VNQR", customer_id=DEMO_CUSTOMER_ID,
         route_code="BLR-GOI", flight_number="I7-556", travel_date="2026-07-20",
         scheduled_departure=None, scheduled_arrival=None, status="CANCELLED",
         operating_carrier="I7", marketing_carrier="I7", fare_class="Economy",
         fare_inr=None, delay_minutes=None, delay_cause=None, cause_type="uncontrollable",
         cancellation_cause="ATC restriction", cancellation_notice_hours=4,
         policy_id="POL-CANCEL-SELFBOOK-REIMB"),
    dict(booking_id="BK4763", pnr="L8VNQR2", customer_id=DEMO_CUSTOMER_ID,
         route_code="GOI-BLR", flight_number="I7-559", travel_date="2026-07-23",
         scheduled_departure=None, scheduled_arrival=None, status="CONFIRMED",
         operating_carrier="I7", marketing_carrier="I7", fare_class="Economy",
         fare_inr=None, delay_minutes=None, delay_cause=None, cause_type=None,
         cancellation_cause=None, cancellation_notice_hours=None, policy_id=None),

    # One booking each for the four non-hero demo personas, so every
    # Login.jsx profile is answerable, not just Rohit Bhatia.
    dict(booking_id="BK8001", pnr="N3WQ21", customer_id="CUST-10234",
         route_code="DEL-BLR", flight_number="I7-206", travel_date="2026-08-10",
         scheduled_departure="07:30", scheduled_arrival="10:05", status="CONFIRMED",
         operating_carrier="I7", marketing_carrier="I7", fare_class="Economy Saver",
         fare_inr=5800, delay_minutes=None, delay_cause=None, cause_type=None,
         cancellation_cause=None, cancellation_notice_hours=None, policy_id=None),

    dict(booking_id="BK8002", pnr="P7RS44", customer_id="CUST-10891",
         route_code="BLR-SIN", flight_number="I7-770", travel_date="2026-08-05",
         scheduled_departure="22:15", scheduled_arrival=None, status="DEPARTED_DELAYED",
         scheduled_departure_dt="2026-08-05T22:15:00+05:30",
         actual_departure_dt="2026-08-06T04:40:00+05:30",
         operating_carrier="I7", marketing_carrier="I7", fare_class="Business",
         fare_inr=32000, delay_minutes=205, delay_cause="crew scheduling conflict",
         cause_type="controllable", cancellation_cause=None,
         cancellation_notice_hours=None, policy_id="POL-DELAY-INTL-06H"),

    dict(booking_id="BK8003", pnr="Q2TX88", customer_id="CUST-11045",
         route_code="DEL-GOI", flight_number="I7-512", travel_date="2026-07-30",
         scheduled_departure=None, scheduled_arrival=None, status="CANCELLED",
         operating_carrier="I7", marketing_carrier="I7", fare_class="Economy",
         fare_inr=None, delay_minutes=None, delay_cause=None, cause_type="uncontrollable",
         cancellation_cause="ATC restriction", cancellation_notice_hours=2,
         policy_id="POL-CANCEL-SELFBOOK-REIMB"),

    dict(booking_id="BK8004", pnr="R5UV33", customer_id="CUST-11289",
         route_code="MAA-DEL", flight_number="I7-415", travel_date="2026-08-12",
         scheduled_departure="08:20", scheduled_arrival="10:50", status="CONFIRMED",
         operating_carrier="I7", marketing_carrier="I7", fare_class="Business",
         fare_inr=28000, delay_minutes=None, delay_cause=None, cause_type=None,
         cancellation_cause=None, cancellation_notice_hours=None, policy_id=None),
]

LINKED_TRIPS = [("BK6602", "BK6603"), ("BK4762", "BK4763")]

POLICIES = [
    dict(policy_id="POL-DELAY-INTL-06H", source="IndiWings Conditions of Carriage, Clause 9.3",
         text=("Where a flight departing from an Indian airport is delayed beyond three (3) "
               "hours due to reasons within the airline's control, IndiWings shall provide "
               "meals and refreshments in relation to the waiting time. Where the delay "
               "results in a departure that is scheduled on the day following the originally "
               "scheduled date of departure, IndiWings shall additionally provide hotel "
               "accommodation and transfers between the airport and the hotel, at no cost to "
               "the passenger."),
         applies_when="delay_minutes >= 180 AND cause_type = controllable AND crosses_overnight = true"),
    dict(policy_id="POL-CANCEL-SELFBOOK-REIMB", source="IndiWings Conditions of Carriage, Clause 11.2",
         text=("Where IndiWings is unable to provide the hotel accommodation facility "
               "referenced in Clause 9.3 due to a technical failure of its booking channels, "
               "and the passenger arranges equivalent accommodation independently, IndiWings "
               "will reimburse reasonable, receipted accommodation expenses up to INR 6,000 "
               "per night, subject to review by the Nodal Officer within 7 business days of "
               "claim submission."),
         applies_when="(cancellation_or_delay = true) AND self_booked_accommodation = true "
                      "AND proof_of_payment_provided = required"),
]


def seed(session):
    for c in CUSTOMERS:
        session.run(
            "MERGE (c:Customer {customer_id: $customer_id}) SET c += $props",
            customer_id=c["customer_id"], props=c,
        )
    for r in ROUTES:
        session.run(
            "MERGE (r:Route {code: $code}) SET r += $props",
            code=r["code"], props=r,
        )
    for p in POLICIES:
        session.run(
            "MERGE (p:Policy {policy_id: $policy_id}) SET p += $props",
            policy_id=p["policy_id"], props=p,
        )
    for b in BOOKINGS:
        session.run(
            """
            MERGE (bk:Booking {booking_id: $booking_id}) SET bk += $props
            WITH bk
            MATCH (c:Customer {customer_id: $customer_id})
            MERGE (c)-[:BOOKED]->(bk)
            WITH bk
            MATCH (r:Route {code: $route_code})
            MERGE (bk)-[:ON_ROUTE]->(r)
            """,
            booking_id=b["booking_id"], props={k: v for k, v in b.items() if v is not None},
            customer_id=b["customer_id"], route_code=b["route_code"],
        )
        if b["policy_id"]:
            session.run(
                """
                MATCH (bk:Booking {booking_id: $booking_id})
                MATCH (p:Policy {policy_id: $policy_id})
                MERGE (bk)-[:GOVERNED_BY_POLICY]->(p)
                """,
                booking_id=b["booking_id"], policy_id=b["policy_id"],
            )
    for a, b in LINKED_TRIPS:
        session.run(
            """
            MATCH (a:Booking {booking_id: $a}), (b:Booking {booking_id: $b})
            MERGE (a)-[:LINKED_TRIP]->(b)
            MERGE (b)-[:LINKED_TRIP]->(a)
            """,
            a=a, b=b,
        )


def main() -> int:
    uri, user, password = neo4j_config()
    driver = GraphDatabase.driver(uri, auth=(user, password))
    with driver.session() as session:
        session.run("MATCH (n) DETACH DELETE n")
        seed(session)
        counts = session.run(
            "MATCH (c:Customer) WITH count(c) AS customers "
            "MATCH (b:Booking) WITH customers, count(b) AS bookings "
            "MATCH (p:Policy) WITH customers, bookings, count(p) AS policies "
            "MATCH (r:Route) RETURN customers, bookings, policies, count(r) AS routes"
        ).single()
        print(f"seeded: {dict(counts)}")
    driver.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
