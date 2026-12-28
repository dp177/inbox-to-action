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
    for name, path in (("seed set (10 authored emails)", "gold/labels.jsonl"),
                       ("real set (42 Amazon support messages)", "gold/labels_real.jsonl")):
        gold = load_gold(ROOT / path)
        print(f"=== {name} ===")
        print(format_report(score(gold, extract)))
        print()


if __name__ == "__main__":
    main()
