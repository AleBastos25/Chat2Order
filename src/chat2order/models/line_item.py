from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from ..enums import LineItemStatus
from .field_evidence import FieldEvidence
from .match_result import MatchResult


@dataclass
class LineItem:
    """
    Represents a persistent commercial item being built across messages.
    """

    item_id: str
    family: Optional[str] = None
    qty: Optional[float] = None
    unit: Optional[str] = None
    width: Optional[float] = None
    length: Optional[float] = None
    status: LineItemStatus = LineItemStatus.OPEN
    evidences: Dict[str, List[FieldEvidence]] = field(default_factory=dict)
    fields_needing_validation: Set[str] = field(default_factory=set)
    match_result: Optional[MatchResult] = None

    def summary_text(self) -> str:
        """Compact labeled description for LLM context."""
        parts = [f"family={self.family or '?'}"]
        parts.append(f"qty={self.qty if self.qty is not None else '?'}")
        parts.append(f"unit={self.unit or '?'}")
        if self.width is not None and self.length is not None:
            parts.append(f"width={self.width} length={self.length}")
        else:
            parts.append("width=? length=?")
        parts.append(f"status={self.status.value}")
        return " | ".join(parts)

    def evidence_summary(self) -> str:
        """Compact per-field evidence for debug/audit."""
        if not self.evidences:
            return ""
        parts = []
        for field_name, evs in self.evidences.items():
            spans = [e.span for e in evs]
            parts.append(f"{field_name}: [{', '.join(spans)}]")
        return "; ".join(parts)

    def confirm(self) -> None:
        self.status = LineItemStatus.CONFIRMED

    def cancel(self) -> None:
        self.status = LineItemStatus.CANCELLED

