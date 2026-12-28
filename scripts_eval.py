"""Score the rule baseline against the hand-labelled seed set.

    python3 scripts_eval.py
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from extract.baseline import extract
from extract.evaluate import format_report, load_gold, score


def main() -> None:
    gold = load_gold(ROOT / "gold" / "labels.jsonl")
    result = score(gold, extract)
    print(format_report(result))
    print("\nthis is a seed set of 10 emails, hand-labelled; expand it before quoting")
    print("the whole-record number as a result rather than an indication")


if __name__ == "__main__":
    main()
