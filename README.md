# Inbox to action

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

## Current numbers (seed set, n=10)

```
records: 10   abstained: 0
whole-record accuracy: 80.0% [49.0-94.3]

  intent             precision  90.0%  coverage 100.0%  wrong 1
  order_id           precision 100.0%  coverage  70.0%  wrong 0
  urgency            precision  80.0%  coverage 100.0%  wrong 2
  requested_action   precision  85.7%  coverage  70.0%  wrong 1
  customer_name      precision 100.0%  coverage  10.0%  wrong 0
```

That is a rule baseline on ten hand-labelled emails. The interval is 49-94%, so the
number is an indication, not a result. It exists to set the bar the LLM extractor
has to beat and to make the harness honest before there is anything to brag about.
