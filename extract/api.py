"""HTTP surface for the inbox pipeline: ingest an email, read the queue, decide a draft."""
from __future__ import annotations

from contextlib import asynccontextmanager, contextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from . import store


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Own schema, created on boot (store.SCHEMA_NAME); every statement is
    # "if not exists", so this is safe on every restart.
    with store.connect() as conn:
        store.apply_schema(conn)
    yield


app = FastAPI(title="Inbox to action", lifespan=lifespan)


@contextmanager
def db():
    conn = store.connect()
    try:
        yield conn
    finally:
        conn.close()


class EmailIn(BaseModel):
    external_id: str
    from_addr: str
    subject: str
    body: str


class Decision(BaseModel):
    reviewer: str
    action: str


@app.get("/health")
def health():
    with db() as conn:
        conn.execute("select 1").fetchone()
    return {"status": "ok"}


@app.post("/emails", status_code=202)
def ingest(req: EmailIn):
    with db() as conn:
        return store.ingest_email(conn, req.external_id, req.from_addr, req.subject, req.body)


@app.get("/drafts")
def drafts(status: str = "DRAFT"):
    with db() as conn:
        rows = conn.execute(
            "select d.id, d.version, d.status, d.body, e.subject, e.from_addr, "
            "       x.intent, x.urgency, r.queue, r.reason "
            "from reply_drafts d join emails e on e.id = d.email_id "
            "join extractions x on x.email_id = e.id "
            "join routing_decisions r on r.email_id = e.id "
            "where d.status = %s order by d.created_at", (status,)).fetchall()
    return {"count": len(rows), "drafts": [dict(r) | {"id": str(r["id"])} for r in rows]}


@app.post("/drafts/{draft_id}/decision")
def decide(draft_id: str, req: Decision):
    with db() as conn:
        try:
            return store.decide(conn, draft_id, req.reviewer, req.action)
        except store.Conflict as exc:
            raise HTTPException(409, str(exc))
        except KeyError:
            raise HTTPException(404, "draft not found")
