"""Ingest, route, draft, approve. Nothing is sent: approved drafts land in an outbox
table that stands in for the mail provider."""
from __future__ import annotations

import os
import pathlib

import psycopg
from psycopg.rows import dict_row

from .baseline import extract
from .schema import Extraction, Intent, RequestedAction, Urgency

SCHEMA = pathlib.Path(__file__).with_name("schema.sql")
FIELDS = ("intent", "order_id", "urgency", "requested_action", "customer_name")


class Conflict(Exception):
    pass


# One free Postgres instance is shared by the three demos, so this service owns a
# named schema instead of using "public". Every connection pins search_path to it.
SCHEMA_NAME = "inbox"


def connect(conninfo: str | None = None) -> psycopg.Connection:
    conn = psycopg.connect(conninfo or os.environ["INBOX_DSN"],
                           row_factory=dict_row, autocommit=True)
    conn.execute(f"create schema if not exists {SCHEMA_NAME}")
    conn.execute(f"set search_path to {SCHEMA_NAME}")
    return conn


def apply_schema(conn) -> None:
    with conn.transaction():
        conn.execute(SCHEMA.read_text())


def route(extraction: Extraction) -> tuple[str, str]:
    """Routing is deterministic and explainable; the reason is stored with it."""
    if extraction.intent is None:
        return "human_triage", "extractor abstained on intent"
    if extraction.intent is Intent.refund and extraction.requested_action is RequestedAction.refund:
        return "escalate", "money movement: refund requested"
    if extraction.urgency is Urgency.high:
        return "human_triage", "high urgency"
    return "auto_draft", "low risk: known intent, no money movement, no urgency"


TEMPLATES = {
    Intent.delivery: "Thanks for flagging this. We are checking the delivery{order} and will "
                     "come back with the current status within one working day.",
    Intent.refund: "Thanks for getting in touch. We are looking at your refund{order} and will "
                   "confirm the next step within one working day.",
    Intent.billing: "Thanks for raising this. We are reviewing the charge{order} and will reply "
                    "with what we find within one working day.",
    Intent.account: "Thanks for reaching out. We are looking at the access problem on your account "
                    "and will follow up with the next step shortly.",
    Intent.order_change: "Thanks for the note. We are checking whether the order{order} can still "
                         "be changed and will confirm shortly.",
    Intent.other: "Thanks for your message. A colleague is reviewing it and will reply shortly.",
}


def draft(extraction: Extraction) -> str:
    """A draft may only state facts that came out of the extraction."""
    template = TEMPLATES.get(extraction.intent, TEMPLATES[Intent.other])
    order = f" ({extraction.order_id})" if extraction.order_id else ""
    return template.format(order=order)


def ingest_email(conn, external_id: str, from_addr: str, subject: str, body: str,
                 extractor=extract) -> dict:
    with conn.transaction():
        email = conn.execute(
            "insert into emails (external_id, from_addr, subject, body) values (%s,%s,%s,%s) "
            "on conflict (external_id) do nothing returning id",
            (external_id, from_addr, subject, body)).fetchone()
        if email is None:
            existing = conn.execute("select id from emails where external_id = %s",
                                    (external_id,)).fetchone()
            return {"duplicate": True, "email_id": str(existing["id"])}

        result = extractor(subject, body)
        abstained = [f for f in FIELDS if getattr(result, f) is None]
        conn.execute(
            "insert into extractions (email_id, extractor, intent, order_id, urgency, "
            "requested_action, customer_name, abstained_fields) values (%s,%s,%s,%s,%s,%s,%s,%s)",
            (email["id"], extractor.__module__.split(".")[-1],
             result.intent.value if result.intent else None, result.order_id,
             result.urgency.value if result.urgency else None,
             result.requested_action.value if result.requested_action else None,
             result.customer_name, abstained))

        queue, reason = route(result)
        conn.execute("insert into routing_decisions (email_id, queue, reason) values (%s,%s,%s)",
                     (email["id"], queue, reason))

        if queue in ("auto_draft", "human_triage"):
            conn.execute(
                "insert into reply_drafts (email_id, version, body) values (%s, 1, %s)",
                (email["id"], draft(result)))
    return {"duplicate": False, "email_id": str(email["id"]), "queue": queue, "reason": reason}


def decide(conn, draft_id, reviewer: str, action: str) -> dict:
    """One decision per draft version; the second reviewer gets a conflict."""
    action = action.upper()
    if action not in ("APPROVE", "REJECT"):
        raise ValueError(action)
    new_status = "APPROVED" if action == "APPROVE" else "REJECTED"
    with conn.transaction():
        updated = conn.execute(
            "update reply_drafts set status = %s, decided_by = %s, decided_at = now() "
            "where id = %s and status = 'DRAFT' returning id, email_id, version, body",
            (new_status, reviewer, draft_id)).fetchone()
        if updated is None:
            row = conn.execute("select status from reply_drafts where id = %s",
                               (draft_id,)).fetchone()
            if row is None:
                raise KeyError(draft_id)
            raise Conflict(f"draft is {row['status']}")
        if new_status == "APPROVED":
            conn.execute(
                "insert into outbox (draft_id, idempotency_key, body) values (%s,%s,%s) "
                "on conflict (idempotency_key) do nothing",
                (draft_id, f"{updated['email_id']}:{updated['version']}", updated["body"]))
    return {"draft_id": str(draft_id), "status": new_status}
