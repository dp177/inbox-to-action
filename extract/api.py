"""HTTP surface for the inbox pipeline: ingest an email, read the queue, decide a draft."""
from __future__ import annotations

from contextlib import asynccontextmanager, contextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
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


HOME = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Inbox to action</title>
<style>
  body { font: 16px/1.55 -apple-system, Segoe UI, Roboto, sans-serif; margin: 0; background: #fbfbfa; color: #1d1d1b; }
  main { max-width: 46rem; margin: 0 auto; padding: 3rem 1.25rem 4rem; }
  h1 { font-size: 1.9rem; margin: 0 0 .35rem; letter-spacing: -0.01em; }
  .sub { color: #6b6b66; margin: 0 0 2rem; font-size: .95rem; }
  h2 { font-size: .8rem; text-transform: uppercase; letter-spacing: .08em; color: #6b6b66; margin: 2.4rem 0 .7rem; }
  p { margin: 0 0 1rem; }
  .num { border-left: 3px solid #1d1d1b; padding: .2rem 0 .2rem 1rem; }
  code, pre { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: .86rem; }
  pre { background: #f1f0ec; padding: .85rem 1rem; border-radius: 4px; white-space: pre-wrap; word-break: break-word; }
  ul { padding-left: 1.1rem; }
  li { margin-bottom: .5rem; }
  a { color: #1d1d1b; }
  footer { margin-top: 3rem; padding-top: 1rem; border-top: 1px solid #e2e1dc; color: #6b6b66; font-size: .85rem; }
</style>
</head>
<body>
<main>
<h1>Inbox to action</h1>
<p class="sub">Schema-constrained extraction, an explainable routing rule, and a reply that only leaves after a human approves it.</p>
<p>An email is ingested and turned into a schema-constrained extraction: intent, order id, urgency, requested action and customer name, each of which can be abstained on. A routing rule then sends low-risk mail to an auto-draft and anything involving money or high urgency to a human. A draft only leaves after a reviewer approves it, and that decision is recorded.</p>
<h2>What the numbers say</h2>
<p class="num">On 84 real support emails, the rule baseline scored <strong>25.0%</strong> whole-record accuracy (95% CI 17.0-35.2). A 0.5B open model scored <strong>3.6%</strong> (95% CI 1.2-10.0) on the same set, so the rules ship and the model is documented as the worse option.</p>
<h2>Try it</h2>
<pre>curl -X POST https://inbox-to-action-sszb.onrender.com/emails \
  -H 'Content-Type: application/json' \
  -d '{"external_id":"demo-1","from_addr":"customer@example.com",
       "subject":"Where is my order 88112",
       "body":"My order 88112 has not arrived and I would like a refund."}'</pre>
<ul>
  <li><code>POST /emails</code> returns the routing decision and the reason for it; a repeat of the same id is reported as a duplicate.</li>
  <li><code>GET /drafts</code> lists drafts waiting for a reviewer.</li>
  <li><code>POST /drafts/{draft_id}/decision</code> approves or rejects a draft.</li>
  <li><code>GET /health</code> reports readiness, including a query against the database.</li>
</ul>
<h2>Source</h2>
<p><a href="https://github.com/dp177/inbox-to-action">github.com/dp177/inbox-to-action</a> &mdash; the evaluation is in <code>docs/eval-output.txt</code> and <code>docs/model-eval.txt</code>, the live requests in <code>docs/live-deploy.txt</code>.</p>
<footer>This instance runs on Render's free tier, so it sleeps when idle and the first request can take about 50 seconds. The free Postgres behind it expires on 28 January 2027, after which this demo stops working.</footer>
</main>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index():
    """A human landing page: what this is, what it measured, what to try."""
    return HOME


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
