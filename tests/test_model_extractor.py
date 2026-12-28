import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from extract.evaluate import load_gold, score  # noqa: E402
from extract.model_extractor import ModelExtractor, normalise  # noqa: E402
from extract.schema import Intent, Urgency  # noqa: E402


def test_a_valid_json_answer_becomes_a_record():
    ex = ModelExtractor(lambda p: '{"intent":"delivery","order_id":"98213",'
                                  '"urgency":"normal","requested_action":"information",'
                                  '"customer_name":null}')
    got = ex("Where is my parcel?", "Order 98213 was meant to arrive Monday.")
    assert got.intent is Intent.delivery and got.order_id == "98213"
    assert ex.invalid_first == 0


def test_an_invalid_answer_is_retried_once_then_abstains():
    answers = iter(["not json at all", '{"intent":"nonsense","order_id":null}'])
    ex = ModelExtractor(lambda p: next(answers))
    got = ex("x", "y")
    assert got.intent is None            # second answer had no valid intent
    assert ex.invalid_first == 1
    assert ex.generations == 2


def test_a_json_object_inside_prose_is_still_parsed():
    ex = ModelExtractor(lambda p: 'Sure! {"intent":"refund","order_id":null,'
                                  '"urgency":"high","requested_action":"refund",'
                                  '"customer_name":"Priya"} done')
    got = ex("Refund", "no money back yet")
    assert got.intent is Intent.refund and got.customer_name == "Priya"


def test_the_normaliser_does_not_invent_values():
    rec = normalise({"intent": "DELIVERY DELAYED", "order_id": "null", "urgency": "???"})
    assert rec["intent"] is Intent.delivery
    assert rec["order_id"] is None and rec["urgency"] is None


def test_a_stub_model_scores_through_the_same_harness():
    gold = load_gold(ROOT / "gold" / "labels_real.jsonl")[:5]
    ex = ModelExtractor(lambda p: '{"intent":null,"order_id":null,"urgency":null,'
                                  '"requested_action":null,"customer_name":null}')
    result = score(gold, ex)
    assert result["n"] == 5
    assert result["abstained_records"] == 5
    assert result["whole_record_accuracy"] == 0.0
