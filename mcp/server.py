"""MCP server fronting the Neo4j knowledge graph.

Every KG access in the app goes through these four tools, never a raw
Cypher query from an agent — keeps access uniform and auditable (each call
shows up as a visible step in the visualization panel).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from mcp.server.fastmcp import FastMCP
from neo4j import GraphDatabase

from app.config import neo4j_config

mcp = FastMCP("travel-kg")

_uri, _user, _password = neo4j_config()
_driver = GraphDatabase.driver(_uri, auth=(_user, _password))


@mcp.tool()
def lookup_booking(booking_id: str = "", pnr: str = "", customer_name: str = "",
                    customer_id: str = "", travel_date: str = "", route: str = "") -> dict:
    """Look up a booking by booking_id or PNR. If neither is known, disambiguate
    by customer_id (the authenticated session's customer — use this when the
    message doesn't name a booking explicitly), optionally narrowed by
    customer_name, travel_date, or route. Returns booking status, flight, and
    route facts. Empty dict / no candidates if no match.
    """
    with _driver.session() as session:
        if booking_id:
            rec = session.run(
                "MATCH (bk:Booking {booking_id: $booking_id})-[:ON_ROUTE]->(r:Route) "
                "OPTIONAL MATCH (c:Customer)-[:BOOKED]->(bk) "
                "RETURN bk, r, c.name AS customer_name",
                booking_id=booking_id,
            ).single()
        elif pnr:
            rec = session.run(
                "MATCH (bk:Booking {pnr: $pnr})-[:ON_ROUTE]->(r:Route) "
                "OPTIONAL MATCH (c:Customer)-[:BOOKED]->(bk) "
                "RETURN bk, r, c.name AS customer_name",
                pnr=pnr,
            ).single()
        else:
            query = (
                "MATCH (c:Customer)-[:BOOKED]->(bk:Booking)-[:ON_ROUTE]->(r:Route) "
                "WHERE ($customer_id = '' OR c.customer_id = $customer_id) "
                "AND ($customer_name = '' OR toLower(c.name) CONTAINS toLower($customer_name)) "
                "AND ($travel_date = '' OR bk.travel_date = $travel_date) "
                "AND ($route = '' OR r.code = $route) "
                "RETURN bk, r, c.name AS customer_name ORDER BY bk.travel_date DESC LIMIT 10"
            )
            recs = session.run(query, customer_id=customer_id, customer_name=customer_name,
                                travel_date=travel_date, route=route).data()
            return {"candidates": [
                {**dict(rec["bk"]), "route": dict(rec["r"]), "customer_name": rec["customer_name"]}
                for rec in recs
            ]}

        if rec is None:
            return {}
        return {**dict(rec["bk"]), "route": dict(rec["r"]), "customer_name": rec["customer_name"]}


@mcp.tool()
def check_delay(booking_id: str) -> dict:
    """Check delay/disruption facts for a booking: delay_minutes, cause_type
    (controllable/uncontrollable), cancellation info, status, and whether the
    delay pushed departure into the next calendar day (crosses_overnight) —
    computed here rather than left for the caller to infer from timestamps,
    since it directly gates hotel-accommodation policy clauses. This is the
    IROP (irregular operations) lookup.
    """
    with _driver.session() as session:
        rec = session.run(
            "MATCH (bk:Booking {booking_id: $booking_id}) "
            "RETURN bk.status AS status, bk.delay_minutes AS delay_minutes, "
            "bk.delay_cause AS delay_cause, bk.cause_type AS cause_type, "
            "bk.cancellation_cause AS cancellation_cause, "
            "bk.cancellation_notice_hours AS cancellation_notice_hours, "
            "bk.scheduled_departure AS scheduled_departure, "
            "bk.travel_date AS travel_date, "
            "bk.scheduled_departure_dt AS scheduled_departure_dt, "
            "bk.actual_departure_dt AS actual_departure_dt",
            booking_id=booking_id,
        ).single()
        if not rec:
            return {}
        result = dict(rec)
        sched_dt, actual_dt = result.get("scheduled_departure_dt"), result.get("actual_departure_dt")
        if sched_dt and actual_dt:
            result["crosses_overnight"] = sched_dt[:10] != actual_dt[:10]
        return result


@mcp.tool()
def search_policy(booking_id: str) -> dict:
    """Find the policy clause governing a booking (via
    booking -> GOVERNED_BY_POLICY -> policy graph traversal). Returns the
    clause text, source document, and the conditions under which it applies.
    Empty dict if no policy is linked to this booking.
    """
    with _driver.session() as session:
        rec = session.run(
            "MATCH (bk:Booking {booking_id: $booking_id})-[:GOVERNED_BY_POLICY]->(p:Policy) "
            "RETURN p.policy_id AS policy_id, p.source AS source, "
            "p.text AS text, p.applies_when AS applies_when",
            booking_id=booking_id,
        ).single()
        return dict(rec) if rec else {}


@mcp.tool()
def find_related_bookings(booking_id: str) -> dict:
    """Find bookings linked to this one via LINKED_TRIP (e.g. the return
    leg of the same trip). Use when a customer asks about a trip without
    realizing it spans multiple booking records.
    """
    with _driver.session() as session:
        recs = session.run(
            "MATCH (bk:Booking {booking_id: $booking_id})-[:LINKED_TRIP]->(other:Booking) "
            "RETURN other",
            booking_id=booking_id,
        ).data()
        return {"related": [dict(r["other"]) for r in recs]}


if __name__ == "__main__":
    mcp.run(transport="stdio")
