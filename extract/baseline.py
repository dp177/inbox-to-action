"""Rule baseline: deterministic, no model, no network. It is the number the LLM has
to beat and the thing CI can run on every commit."""
from __future__ import annotations

import re

from .schema import Extraction, Intent, RequestedAction, Urgency

# Amazon order ids look like 405-7027922-1427525; shorter ones appear as "order 4471".
ORDER_ID = re.compile(
    r"\b(?:order|#)\s*#?\s*((?:\d{3}-\d{7}-\d{7})|[A-Z]{0,3}-?\d{4,})\b", re.IGNORECASE)
NAME = re.compile(r"\b(?:this is|my name is|i am|i'm)\s+([A-Z][a-z]{2,})\b")

INTENT_WORDS = {
    Intent.refund: ("refund", "money back", "return", "reimburse"),
    Intent.delivery: ("delivery", "deliver", "parcel", "package", "shipping", "tracking", "arrived"),
    Intent.billing: ("charge", "charged", "invoice", "billed", "payment", "membership", "prime"),
    Intent.account: ("password", "login", "log in", "account", "locked", "reset", "hacked"),
    Intent.order_change: ("cancel", "change my address", "change the address", "update my address",
                          "shipping address", "modify the order"),
}
ACTION_WORDS = {
    RequestedAction.refund: ("refund", "money back", "reimburse"),
    RequestedAction.replacement: ("replace", "replacement", "send another", "reship"),
    RequestedAction.cancel: ("cancel", "cancellation"),
    RequestedAction.information: ("where is", "status", "how long", "when will", "update",
                                  "how do i", "how can i", "explain", "label"),
}
URGENT = ("urgent", "asap", "immediately", "right now", "still waiting", "third time", "furious")


def extract(subject: str, body: str) -> Extraction:
    text = f"{subject}\n{body}".lower()

    intent = next((c for c, words in INTENT_WORDS.items() if any(w in text for w in words)), None)
    action = next((c for c, words in ACTION_WORDS.items() if any(w in text for w in words)), None)
    urgency = (Urgency.high if any(w in text for w in URGENT)
               else Urgency.normal if intent is not None else None)

    match = ORDER_ID.search(f"{subject}\n{body}")
    name_match = NAME.search(f"{subject}\n{body}")
    return Extraction(
        intent=intent,
        order_id=match.group(1).upper() if match else None,
        urgency=urgency,
        requested_action=action,
        customer_name=name_match.group(1) if name_match else None,
    )
