import json
import os

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(conn, dsn):
    os.environ["INBOX_DSN"] = dsn
    from extract.api import app
    return TestClient(app)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_ingest_a_delivery_email_and_read_the_draft(client):
    r = client.post("/emails", json={"external_id": "api-1", "from_addr": "a@b.c",
                                     "subject": "Where is my parcel",
                                     "body": "Order 98213 was meant to arrive Monday."})
    assert r.status_code == 202 and r.json()["queue"] == "auto_draft"
    drafts = client.get("/drafts").json()
    assert drafts["count"] == 1
    assert "98213" in drafts["drafts"][0]["body"]


def test_a_refund_request_escalates_and_creates_no_draft(client):
    r = client.post("/emails", json={"external_id": "api-2", "from_addr": "a@b.c",
                                     "subject": "Refund", "body": "Please refund order 4471."})
    assert r.json()["queue"] == "escalate"
    assert client.get("/drafts").json()["count"] == 0


def test_approving_a_draft_twice_conflicts(client):
    client.post("/emails", json={"external_id": "api-3", "from_addr": "a@b.c",
                                 "subject": "Late", "body": "My parcel is late, order 55120."})
    draft_id = client.get("/drafts").json()["drafts"][0]["id"]
    assert client.post(f"/drafts/{draft_id}/decision",
                       json={"reviewer": "daksh", "action": "APPROVE"}).status_code == 200
    assert client.post(f"/drafts/{draft_id}/decision",
                       json={"reviewer": "other", "action": "APPROVE"}).status_code == 409


def test_root_serves_a_landing_page(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "Inbox to action" in r.text
    assert "25.0%" in r.text
