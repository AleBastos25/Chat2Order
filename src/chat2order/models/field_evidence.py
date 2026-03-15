from __future__ import annotations

from dataclasses import dataclass


@dataclass
class FieldEvidence:
    """Evidence linking an extracted value to a span in the source text."""

    message_id: str
    span: str
    field: str  # "family" | "qty" | "unit" | "width" | "length"
    raw_value: str
