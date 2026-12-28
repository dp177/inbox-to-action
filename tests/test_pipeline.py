import pathlib
import sys
import threading

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pgserver  # noqa: E402

from extract import store  # noqa: E402
from extract.baseline import extract  # noqa: E402
from extract.schema import Extraction, Intent, RequestedAction, Urgency  # noqa: E402


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    return pgserver.get_server(tmp_path_factory.mktemp("pgdata"))


@pytest.fixture(scope="session")
def dsn(server):
    return server.get_uri()


@pytest.fixture()
def conn(dsn):
    c = store.connect(dsn)
    store.apply_schema(c)
    with c.transaction():
        c.execute("truncate outbox, reply_drafts, routing_decisions, extractions, emails cascade")
    yield c
    c.close()


def test_an_ordinary_delivery_message_is_auto_drafted(conn):
    out = store.ingest_email(conn, "e1", "a@b.c", "Where is my parcel?",
                             "Order 98213 was meant to arrive Monday.")
    assert out["queue"] == "auto_draft"
    draft = conn.execute("select body from reply_drafts").fetchone()
    assert "98213" in draft["body"]


def test_a_refund_request_escalates_instead_of_drafting(conn):
    out = store.ingest_email(conn, "e2", "a@b.c", "Refund", "Please refund order 4471 now.")
    assert out["queue"] == "escalate"
    assert conn.execute("select count(*) as n from reply_drafts").fetchone()["n"] == 0


def test_an_abstained_extraction_goes_to_a_human(conn):
    out = store.ingest_email(conn, "e3", "a@b.c", "Hello", "Just checking in, nothing wrong.")
    assert out["queue"] == "human_triage"
    assert out["reason"].startswith("extractor abstained")
    row = conn.execute("select abstained_fields from extractions").fetchone()
    assert "intent" in row["abstained_fields"]


def test_a_draft_never_states_an_order_id_that_was_not_extracted(conn):
    store.ingest_email(conn, "e4", "a@b.c", "Late", "My parcel is late again.")
    draft = conn.execute("select body from reply_drafts").fetchone()["body"]
    assert "(" not in draft  # no parenthetical order reference invented


def test_approval_writes_one_outbox_row_and_rejection_writes_none(conn):
    store.ingest_email(conn, "e5", "a@b.c", "Late", "My parcel is late, order 55120.")
    draft = conn.execute("select id from reply_drafts").fetchone()
    store.decide(conn, draft["id"], "daksh", "APPROVE")
    assert conn.execute("select count(*) as n from outbox").fetchone()["n"] == 1

    store.ingest_email(conn, "e6", "a@b.c", "Late", "Another late parcel, order 55121.")
    second = conn.execute("select id from reply_drafts where id <> %s", (draft["id"],)).fetchone()
    store.decide(conn, second["id"], "daksh", "REJECT")
    assert conn.execute("select count(*) as n from outbox").fetchone()["n"] == 1


def test_two_reviewers_approving_the_same_draft_have_one_winner(conn, dsn):
    store.ingest_email(conn, "e7", "a@b.c", "Late", "My parcel is late, order 55122.")
    draft_id = conn.execute("select id from reply_drafts").fetchone()["id"]

    results, errors = [], []
    barrier = threading.Barrier(6)

    def worker(i):
        c = store.connect(dsn)
        try:
            barrier.wait()
            results.append(store.decide(c, draft_id, f"r{i}", "APPROVE"))
        except store.Conflict as exc:
            errors.append(str(exc))
        finally:
            c.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(results) == 1 and len(errors) == 5
    assert conn.execute("select count(*) as n from outbox").fetchone()["n"] == 1


def test_duplicate_delivery_of_the_same_email_creates_one_row(conn):
    first = store.ingest_email(conn, "e8", "a@b.c", "Late", "parcel late, order 1")
    second = store.ingest_email(conn, "e8", "a@b.c", "Late", "parcel late, order 1")
    assert second["duplicate"] is True
    assert conn.execute("select count(*) as n from emails").fetchone()["n"] == 1
    assert conn.execute("select count(*) as n from reply_drafts").fetchone()["n"] == 1


def test_routing_rules_are_explicit():
    assert store.route(Extraction(intent=None))[0] == "human_triage"
    assert store.route(Extraction(intent=Intent.refund,
                                  requested_action=RequestedAction.refund))[0] == "escalate"
    assert store.route(Extraction(intent=Intent.delivery, urgency=Urgency.high))[0] == "human_triage"
    assert store.route(Extraction(intent=Intent.delivery, urgency=Urgency.normal))[0] == "auto_draft"
