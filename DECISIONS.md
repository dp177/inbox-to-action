# Decision log

## D1 - The evaluation set is real messages with adjudicated intents, and my own labels elsewhere

`gold/labels_real.jsonl` holds 42 real @AmazonHelp customer messages sampled from the
support agent repo's golden set (three per adjudicated intent, seed 7).

- `intent` is the repo's human-adjudicated `primary_intent`, mapped to this project's
  six intents by the table below. That field is not my judgement.
- `order_id` is read off the message: present only when the message actually contains
  an order number (3 of 42; one is redacted in the source and labelled null).
- `urgency`, `requested_action` and `customer_name` are labelled by me, with the rubric:
  high = money lost, account compromised, repeated failure, or explicit urgency;
  low = routine question with no loss; normal = otherwise.

Reason: a labelled set I invented entirely would measure my own assumptions. Using real
messages with adjudicated intents keeps the headline field honest, and the remaining
fields are marked as my labels so nobody mistakes them for ground truth.

## D2 - Intent mapping from the 14-intent taxonomy to six

| Adjudicated intent | Project intent |
| --- | --- |
| ACCOUNT_LOGIN_ISSUES, DIGITAL_CONTENT_ACCESS | account |
| WHERE_IS_MY_ORDER, DELIVERY_DELAYED, MARKED_DELIVERED_NOT_RECEIVED, CARRIER_FEEDBACK_AND_INSTRUCTIONS, DAMAGED_OR_DEFECTIVE_ITEM, WRONG_ITEM_RECEIVED | delivery |
| REFUND_STATUS_INQUIRY, RETURN_PICKUP_ISSUE | refund |
| UNRECOGNIZED_OR_DUPLICATE_CHARGE, PRIME_MEMBERSHIP_MANAGEMENT | billing |
| CANCEL_ORDER_REQUEST, MODIFY_ORDER_DETAILS | order_change |
| anything else | other |

Reason: routing needs an action-shaped intent, and the six cover every adjudicated
class in the set. A mapping is a judgement; writing it down makes it checkable.

## D3 - The rule baseline is not tuned on the evaluation set

The rules were written before the 42-message set existed and were changed twice, both
times for genuine defects (order numbers with dashes did not parse; `order_change` had
no vocabulary). Urgency scoring 40.5% is left as it is rather than tuned to the set.

Reason: a baseline tuned on the set it is scored on tells you nothing, and the honest
weakness is the argument for the LLM extractor that comes next.

## D4 - A fully abstained record counts as wrong

The harness used to score a record correct when every field it answered was right, which
made a model that answers nothing score 100%. A record now counts as correct only if the
extractor answered at least one field and all answered fields are right.

Reason: abstention is the honest answer to a message the system cannot read, but it is not
a correct extraction. Conflating the two would let the weakest extractor win the metric.
