"""The extraction schema: every field is either decided or explicitly abstained."""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Intent(str, Enum):
    refund = "refund"
    delivery = "delivery"
    billing = "billing"
    account = "account"
    other = "other"


class Urgency(str, Enum):
    low = "low"
    normal = "normal"
    high = "high"


class RequestedAction(str, Enum):
    refund = "refund"
    replacement = "replacement"
    information = "information"
    cancel = "cancel"
    other = "other"


class Extraction(BaseModel):
    intent: Intent | None = None
    order_id: str | None = Field(default=None, pattern=r"^[A-Z]{0,3}-?\d{4,}$")
    urgency: Urgency | None = None
    requested_action: RequestedAction | None = None
    customer_name: str | None = None

    def fields(self) -> dict:
        return self.model_dump()
