"""Model-based extractor with schema-constrained output.

The model is any callable that takes a prompt and returns text, so the same code runs
against a local Hugging Face model, a hosted free endpoint, or a stub in CI. The output
is parsed into the same `Extraction` schema as the rule baseline, and a response that
does not validate is retried once with the validation error attached; a second failure
returns an all-abstained record rather than a guess.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Callable

from .schema import Extraction, Intent, RequestedAction, Urgency

SYSTEM = """You extract structured records from customer support email.
Return ONLY a JSON object, no prose, with exactly these keys:
  intent: one of ["refund","delivery","billing","account","order_change","other"]
  order_id: the order number as a string if the message contains one, else null
  urgency: one of ["low","normal","high"]
  requested_action: one of ["refund","replacement","information","cancel","other"]
  customer_name: the sender's name if stated, else null
If you cannot tell, use null. Never invent an order number."""

FEWSHOT = """Examples:
Subject: Where is my parcel?
Body: Order 98213 was meant to arrive on Monday. Tracking has not moved.
{"intent":"delivery","order_id":"98213","urgency":"normal","requested_action":"information","customer_name":null}

Subject: Refund please
Body: This is Priya. I returned the shoes and still no money back.
{"intent":"refund","order_id":null,"urgency":"normal","requested_action":"refund","customer_name":"Priya"}"""


@dataclass
class ModelExtractor:
    generate: Callable[[str], str]
    invalid_first: int = 0
    invalid_after_retry: int = 0
    calls: int = 0
    generations: int = 0
    history: list = field(default_factory=list)

    def _gen(self, prompt: str) -> str:
        self.generations += 1
        return self.generate(prompt)

    def _prompt(self, subject: str, body: str, error: str | None = None) -> str:
        prompt = (f"{SYSTEM}\n\n{FEWSHOT}\n\nSubject: {subject}\nBody: {body}\n")
        if error:
            prompt += f"\nYour previous answer was invalid: {error}\nReturn only valid JSON."
        return prompt

    def __call__(self, subject: str, body: str) -> Extraction:
        self.calls += 1
        if self.calls %% 10 == 0:
            print(f"  {self.calls} messages, {self.invalid_first} invalid", flush=True)
        raw = self._gen(self._prompt(subject, body))
        record, error = self._parse(raw)
        if record is None:
            self.invalid_first += 1
            raw = self._gen(self._prompt(subject, body, error))
            record, error = self._parse(raw)
            if record is None:
                self.invalid_after_retry += 1
                self.history.append({"subject": subject, "error": error, "raw": raw[:400]})
                return Extraction()
        return record

    @staticmethod
    def _parse(raw: str) -> tuple[Extraction | None, str | None]:
        text = raw.strip()
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            return None, "no JSON object found"
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            return None, f"invalid JSON: {exc}"
        try:
            return Extraction(**normalise(data)), None
        except Exception as exc:  # pydantic validation
            return None, str(exc).splitlines()[0]


def normalise(data: dict) -> dict:
    """Coerce model output into the schema's vocabulary without inventing values."""
    def pick(value, enum, key):
        if value is None:
            return None
        value = str(value).strip().lower().replace(" ", "_")
        for member in enum:
            if value == member.value:
                return member
        for member in enum:
            if member.value in value:
                return member
        return None

    return {
        "intent": pick(data.get("intent"), Intent, "intent"),
        "order_id": (str(data["order_id"]).strip().upper()
                     if data.get("order_id") not in (None, "", "null") else None),
        "urgency": pick(data.get("urgency"), Urgency, "urgency"),
        "requested_action": pick(data.get("requested_action"), RequestedAction, "action"),
        "customer_name": (str(data["customer_name"]).strip()
                          if data.get("customer_name") not in (None, "", "null") else None),
    }
