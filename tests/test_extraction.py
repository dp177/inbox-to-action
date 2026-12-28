import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from extract.baseline import extract  # noqa: E402
from extract.evaluate import load_gold, score, wilson  # noqa: E402
from extract.schema import Extraction, Intent  # noqa: E402


def test_order_id_is_extracted_from_subject_or_body():
    assert extract("Refund for order 4471", "no body").order_id == "4471"
    assert extract("Question", "my order #55120 was charged twice").order_id == "55120"


def test_intent_and_action_can_differ():
    got = extract("Return label", "I want to return order 66021 but have no label")
    assert got.intent is Intent.refund
    assert got.requested_action.value == "information"


def test_an_unrecognised_message_abstains_instead_of_guessing():
    got = extract("Hello", "Just checking in, nothing wrong")
    assert got.intent is None
    assert got.urgency is None


def test_urgency_escalates_on_explicit_language():
    assert extract("Third time asking", "This is urgent, order 33007").urgency.value == "high"


def test_the_schema_rejects_a_malformed_order_id():
    with pytest.raises(Exception):
        Extraction(intent=Intent.refund, order_id="not-an-id")


def test_wilson_matches_known_values():
    lo, hi = wilson(5, 10)
    assert 0.23 < lo < 0.25 and 0.75 < hi < 0.77
    assert wilson(0, 0) == (0.0, 0.0)


def test_scoring_counts_a_record_wrong_if_any_field_is_wrong():
    gold = [{"id": "x", "subject": "Refund for order 4471", "body": "money back please",
             "labels": {"intent": "refund", "order_id": "4471", "urgency": "normal",
                        "requested_action": "refund", "customer_name": None}},
            {"id": "y", "subject": "Refund for order 1111", "body": "money back please",
             "labels": {"intent": "billing", "order_id": "1111", "urgency": "normal",
                        "requested_action": "refund", "customer_name": None}}]
    result = score(gold, extract)
    assert result["n"] == 2
    assert result["whole_record_accuracy"] == 0.5
    assert result["per_field"]["order_id"]["wrong"] == 0
    assert result["per_field"]["intent"]["wrong"] == 1


def test_the_seed_set_scores_without_crashing():
    gold = load_gold(ROOT / "gold" / "labels.jsonl")
    result = score(gold, extract)
    assert result["n"] == 10
    assert result["whole_record_accuracy"] is not None
