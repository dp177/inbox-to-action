"""Score the model extractor on the same 84 messages, with the same harness.

    python3 scripts_eval_model.py --model Qwen/Qwen2.5-1.5B-Instruct

Runs on a GPU if one is present; CPU is slow but works for 84 short messages.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from extract.evaluate import format_report, load_gold, score  # noqa: E402
from extract.model_extractor import ModelExtractor  # noqa: E402


def hf_generator(model_name: str, max_new_tokens: int = 200):
    import os
    import torch
    torch.set_num_threads(max(1, (os.cpu_count() or 2)))
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForCausalLM.from_pretrained(
        model_name, torch_dtype="auto", device_map="auto")
    model.eval()

    def generate(prompt: str) -> str:
        messages = [{"role": "system", "content": "You are a precise information extractor."},
                    {"role": "user", "content": prompt}]
        text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer([text], return_tensors="pt").to(model.device)
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False,
                                 temperature=None, top_p=None, top_k=None,
                                 pad_token_id=tokenizer.eos_token_id)
        return tokenizer.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)

    return generate


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen2.5-1.5B-Instruct")
    ap.add_argument("--gold", default="gold/labels_real.jsonl")
    ap.add_argument("--out", default="")
    ap.add_argument("--max-new-tokens", type=int, default=200)
    args = ap.parse_args()

    gold = load_gold(ROOT / args.gold)
    started = time.time()
    extractor = ModelExtractor(hf_generator(args.model, args.max_new_tokens))
    print(f"running {len(gold)} messages...", flush=True)
    result = score(gold, extractor)
    elapsed = time.time() - started

    print(f"model: {args.model}   messages: {result['n']}   seconds: {elapsed:.1f}")
    print(f"invalid outputs: {extractor.invalid_first} on the first try, "
          f"{extractor.invalid_after_retry} after one retry")
    print()
    print(format_report(result))
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps(
            {"model": args.model, "seconds": round(elapsed, 1),
             "invalid_first": extractor.invalid_first,
             "invalid_after_retry": extractor.invalid_after_retry,
             "result": result, "failures": extractor.history[:20]}, indent=2) + "\n")


if __name__ == "__main__":
    main()
