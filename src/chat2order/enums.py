from __future__ import annotations

from enum import Enum


class MessageDirection(str, Enum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class ProductAction(str, Enum):
    ADD = "add"
    UPDATE = "update"
    CONFIRM = "confirm"
    CANCEL = "cancel"
    OTHER = "other"


class LineItemStatus(str, Enum):
    OPEN = "open"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class DecisionType(str, Enum):
    UNDECIDED = "undecided"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    AMBIGUOUS = "ambiguous"

