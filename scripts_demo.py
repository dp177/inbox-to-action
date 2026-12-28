"""One command that shows the pipeline: email in, extraction, routing, draft, approval.

    python3 scripts_demo.py
"""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import pgserver  # noqa: E402

os.environ["INBOX_DSN"] = pgserver.get_server(
    pathlib.Path(tempfile.mkdtemp(prefix="demo-inbox-pg-"))).get_uri()

from extract import store  # noqa: E402

conn = store.connect()
store.apply_schema(conn)

cases = [
    ("d1", "Where is my parcel?", "Order 98213 was meant to arrive on Monday."),
    ("d2", "Refund", "Please refund order 4471, I returned the shoes."),
    ("d3", "Hello", "Just checking in, nothing wrong."),
]
for ext, subject, body in cases:
    out = store.ingest_email(conn, ext, "customer@example.com", subject, body)
    print(f"{ext}: queue={out['queue']:<13} reason={out['reason']}")

print("\nextractions:")
for r in conn.execute(
        "select e.external_id, x.intent, x.order_id, x.urgency, x.requested_action, "
        "x.abstained_fields from extractions x join emails e on e.id = x.email_id "
        "order by e.external_id").fetchall():
    print(f"  {r['external_id']}: intent={r['intent']} order={r['order_id']} "
          f"urgency={r['urgency']} action={r['requested_action']} "
          f"abstained={r['abstained_fields']}")

draft = conn.execute(
    "select d.id, d.body, e.external_id from reply_drafts d "
    "join emails e on e.id = d.email_id order by e.external_id limit 1").fetchone()
print(f"\ndraft for {draft['external_id']}:\n  {draft['body']}")

print("\napprove:", store.decide(conn, draft["id"], "daksh", "APPROVE"))
try:
    store.decide(conn, draft["id"], "someone-else", "APPROVE")
except store.Conflict as exc:
    print("second reviewer:", exc)

outbox = conn.execute("select count(*) as n from outbox").fetchone()["n"]
print("outbox rows:", outbox, "(one per approved draft, keyed email:version)")
