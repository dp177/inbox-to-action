"""Field accuracy, whole-record accuracy and abstention, with Wilson intervals.

Whole-record accuracy is the headline: a record with one wrong field is a wrong
record, and routing acts on the whole record.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

FIELDS = ("intent", "order_id", "urgency", "requested_action", "customer_name")


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def load_gold(path: str | Path) -> list[dict]:
    return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]


def _norm(value) -> str | None:
    if value is None:
        return None
    return str(getattr(value, "value", value)).lower()


def score(gold: list[dict], extractor) -> dict:
    per_field = {f: {"correct": 0, "answered": 0, "wrong": 0} for f in FIELDS}
    records_correct = 0
    abstained = 0
    for row in gold:
        pred = extractor(row["subject"], row["body"])
        all_correct = True
        for field in FIELDS:
            predicted = getattr(pred, field)
            truth = row["labels"].get(field)
            if predicted is None:
                continue
            per_field[field]["answered"] += 1
            if _norm(predicted) == _norm(truth):
                per_field[field]["correct"] += 1
            else:
                per_field[field]["wrong"] += 1
                all_correct = False
        # A record the extractor answered nothing on is not correct: it is an abstention,
        # and counting it as correct would let a silent model score 100%.
        answered_any = any(getattr(pred, f) is not None for f in FIELDS)
        records_correct += int(all_correct and answered_any)
        abstained += int(pred.intent is None)

    n = len(gold)
    lo, hi = wilson(records_correct, n)
    return {
        "n": n,
        "whole_record_accuracy": records_correct / n if n else None,
        "whole_record_ci95": (lo, hi),
        "abstained_records": abstained,
        "per_field": {f: {"precision_on_answered": (v["correct"] / v["answered"]) if v["answered"] else None,
                          "answered": v["answered"], "wrong": v["wrong"],
                          "coverage": (v["answered"] / n) if n else None}
                      for f, v in per_field.items()},
    }


def format_report(result: dict) -> str:
    lo, hi = result["whole_record_ci95"]
    lines = [f"records: {result['n']}   abstained: {result['abstained_records']}",
             f"whole-record accuracy: {result['whole_record_accuracy']*100:.1f}% "
             f"[{lo*100:.1f}-{hi*100:.1f}]", ""]
    for field, v in result["per_field"].items():
        if v["answered"] == 0:
            lines.append(f"  {field:18} never answered")
        else:
            lines.append(f"  {field:18} precision {v['precision_on_answered']*100:5.1f}%  "
                         f"coverage {v['coverage']*100:5.1f}%  wrong {v['wrong']}")
    return "\n".join(lines)
