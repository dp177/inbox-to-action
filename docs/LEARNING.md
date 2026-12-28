# Learning: inbox to action, and why the measurement is the project

## 1. A schema with explicit abstention, not free-text parsing

**In code:** `Extraction` with `intent`, `order_id`, `urgency`, `requested_action`,
`customer_name`; a field that cannot be decided is `None` and is listed in
`abstained_fields`.

**Why:** downstream code branches on these fields. A guessed intent routes a refund to a
delivery queue; a guessed order id puts the wrong reference in a customer email. An
explicit `None` forces the pipeline to handle "I don't know", and the routing table has a
row for it.

**Why not:** regex-scraping a reply directly from the email (nothing to evaluate), or a
schema where every field is required (the model invents values to satisfy it).
**Interview question:** "what does the system do when it is unsure?" It abstains, the
record says which fields it abstained on, and routing sends it to a human.

## 2. Whole-record accuracy as the headline, not per-field accuracy

**In code:** a record counts as correct only if every field the extractor answered is
right.

**Why:** routing acts on the record. Five fields at 95% each is a 77% chance the record is
fully correct - and the failures are not evenly spread, they cluster on the messy messages.
Per-field accuracy hides exactly the cases that hurt.

**Why not:** averaging per-field accuracy (flatters the system), or reporting only the
field that looks best. **Interview question:** "how accurate is it?" 38.1% whole-record on
42 real messages, interval 25.0-53.2, and here is the per-field table showing where it
fails.

## 3. Precision on answered fields plus coverage, not one accuracy number

**In code:** `precision_on_answered` and `coverage` per field.

**Why:** an extractor can get 100% precision by answering only the easy tenth. Reporting
coverage next to precision makes that trade visible, and it is the same trade the routing
threshold makes.

**Why not:** recall alone (ignores wrong answers), or a single F1 (hides which side moved).
**Interview question:** "why is order id coverage 4.8%?" Because only two of the 42 real
messages actually contain an order number; the field is precise but rarely applicable.

## 4. Labels with stated provenance

**In code:** `DECISIONS.md` records that intent labels are the support repo's
human-adjudicated `primary_intent`, order ids are read off the message, and urgency,
action and name are labelled by the author under a written rubric.

**Why:** a labelled set of my own invention measures my assumptions. Mixing adjudicated
labels for the headline field with author labels for the rest - and saying which is which
- keeps the number honest and the criticism answerable.

**Why not:** calling all of it "ground truth" (overclaims), or hand-waving with no set at
all (nothing to measure). **Interview question:** "who labelled this?" Intent: a human
adjudicator in the source dataset. The rest: me, under this rubric, which is why the
headline is the intent field.

## 5. The baseline is not tuned on the evaluation set

**In code:** the rule extractor, changed twice for real defects (dashed order ids, a
missing intent class) and then left alone.

**Why:** a baseline tuned on the set it is scored on tells you nothing about new mail. Its
40.5% urgency precision is a real weakness, and it is the argument for the LLM extractor
that comes next - not something to hide by adding rules until the number looks fine.

**Why not:** iterating on rules until the score improves (overfitting with extra steps).
**Interview question:** "why is urgency so bad?" Because urgency is a judgement about
consequence, and keyword rules cannot make it. That is the case for the model.

## 6. Routing as a deterministic function with a stored reason

**In code:** `route()` returns `(queue, reason)`; the reason is written to
`routing_decisions`.

**Why:** a support lead has to be able to read why a message went where it went, and an
engineer has to be able to change one rule without re-reading the model. Determinism also
makes the routing testable without a database of predictions.

**Why not:** a second model to route (two models to debug, no explanation column), or
routing inside the extractor (mixes extraction with policy). **Interview question:** "what
sends something to a human?" An abstained intent, a refund request, or high urgency - each
with its reason stored.

## 7. Drafts may only state extracted facts

**In code:** the template inserts the order id only when the extraction produced one.

**Why:** a draft that invents an order number is worse than no draft; the customer reads a
wrong reference and the agent has to apologise. Grounding the draft in the record is the
cheapest way to keep it true.

**Why not:** a free-form LLM draft (needs a separate grounding check, which is exactly what
Project 1 builds), or a generic template with no specifics (unhelpful).
**Interview question:** "can the draft say something false?" Not about the order; the only
facts in it come from the record.

## 8. An outbox instead of a send

**In code:** approval writes one `outbox` row keyed `email:version`; nothing is delivered.

**Why:** a demo that emails real people is a liability, and an approval that sends inline
cannot be retried safely. The outbox makes "approved" a committed fact and delivery a
separate, retryable step.

**Why not:** sending from the approval handler (duplicate sends on retry), or pretending
there is no delivery step (hides where the integration work lives).
**Interview question:** "where does the reply actually go?" Nowhere yet, by design; the
outbox row is what a mail adapter would drain.

## 9. One-winner approval with a conditional UPDATE

**In code:** `UPDATE reply_drafts SET status='APPROVED' WHERE id=%s AND status='DRAFT'`.

**Why:** two agents clicking approve on the same draft must not produce two sends or two
conflicting records. The database decides the winner; the loser gets a conflict.

**Why not:** an application-level check (racy), or a lock held across the human's reading
time (a lock held by a person is a lock held forever).
**Interview question:** "what if two agents approve at once?" One wins, one gets a 409, and
the outbox has one row. Tested with six concurrent approvers.

## 10. Wilson intervals on everything

**In code:** `wilson()` in the harness.

**Why:** 38.1% on 42 messages could be 25% or 53%. Quoting the point estimate alone invites
a follow-up that ends the conversation badly; quoting the interval shows you know what a
sample is.

**Why not:** a bare percentage (overclaims), or a confidence interval computed from a
formula that breaks at small n.

## What to say out loud

"The project is the measurement. A rule baseline scores 38% whole-record on 42 real
messages with an interval of 25 to 53, so the LLM has a bar to beat and I can tell you
which field it wins on. Routing is a deterministic function with a reason stored next to
every decision, the draft can only state facts the extractor found, and approval ends in an
outbox rather than an email to a stranger."
