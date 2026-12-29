# Inbox to action

> **Live demo:** https://inbox-to-action-sszb.onrender.com  
> Free tier, so it sleeps when idle and the first request can take ~50 seconds.
> The free Postgres behind it expires on 28 January 2027; docs/live-deploy.txt has the
> exact requests and responses recorded against this deployment.


An email becomes a schema-constrained record (intent, order id, urgency, requested
action, customer), a routing decision, and a drafted reply a human approves. The
point of the project is the number: how often the record is right, measured on a
labelled set, with the intervals printed next to it.

Status: **early**. The schema, the rule baseline, the scoring harness and a 10-email
seed set exist and are tested. The database, routing, drafting and the LLM extractor
are next.

## Run it

```bash
pip install -r requirements.txt
python3 -m pytest tests -q
python3 scripts_eval.py
```

## What is measured, and how

| Metric | Why it is the one that matters |
| --- | --- |
| Whole-record accuracy | Routing acts on the record. One wrong field makes the record wrong. |
| Precision on answered | A field the extractor declines to answer is not an error, it is an abstention. |
| Coverage | How often the extractor answers at all, so precision cannot be bought by answering nothing. |
| Wilson interval | Ten records cannot support a point estimate. The interval is the honest statement. |

## Current numbers (real set, n=84)

```
records: 84   abstained: 12
whole-record accuracy: 25.0% [17.0-35.2]

  intent             precision  72.2%  coverage  85.7%  wrong 20
  order_id           precision 100.0%  coverage   4.8%  wrong 0
  urgency            precision  47.9%  coverage  86.9%  wrong 38
  requested_action   precision  64.5%  coverage  36.9%  wrong 11
  customer_name      never answered
```

84 real @AmazonHelp messages, intent labels adjudicated in the source dataset, the other
fields labelled under the rubric in `DECISIONS.md`. A rule baseline at 25.0% with an
interval of 17-35 is not a product; it is the bar the model extractor has to beat, and it
shows exactly which field breaks first (urgency, then intent).


A record the extractor answered nothing on counts as wrong, not right: the harness scores a
record correct only when it answered at least one field and every answered field is right.
Before that rule, a silent model scored 100%.

## Model extractor versus the rule baseline

The same 84 messages, the same harness, a free open-weights model with one prompt and no
tuning (`docs/model-eval.txt` has the run and the raw output):

| Field | Rule baseline | Qwen2.5-0.5B |
| --- | --- | --- |
| Whole-record accuracy | 25.0% [17.0-35.2] | 3.6% [1.2-10.0] |
| Intent precision (coverage) | 72.2% (85.7%) | 9.5% (100%) |
| Order id precision (coverage) | 100% (4.8%) | never answered |
| Urgency precision (coverage) | 47.9% (86.9%) | 54.8% (100%) |
| Requested action precision (coverage) | 64.5% (36.9%) | 43.7% (84.5%) |

The model loses badly on whole-record accuracy, and the reason is specific: it produces
valid JSON every time (0 invalid outputs) but maps intent to the six-way vocabulary almost
at random, so 76 of 84 intents are wrong. It beats the baseline on urgency, which is the
field where keywords were weakest. That is a real result, not a flattering one, and the
next step it points to is a larger instruct model or constrained decoding over the intent
enum, not more prompt tweaking on this sample.

## Where the data lives

Render's free plan allows one Postgres per workspace, so the three portfolio demos share a
single instance. This service owns the `inbox` schema: every connection runs
`create schema if not exists inbox` and pins `search_path` to it, so it never writes to or
reads from `public` and shares no table with the other two demos. `extract/schema.sql` is
the only migration path and is applied on start.

That free database expires on 28 January 2027, when Render deletes it. The demo link dies
with it unless the instance is upgraded or replaced, so treat the live URL as a month-long
demo rather than a permanent service.
