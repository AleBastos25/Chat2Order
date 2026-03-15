from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from .line_item import LineItem
from .match_result import MatchStatus


def _conversation_to_dict(conv: Any) -> Dict[str, Any]:
    """Serialize full Conversation to JSON-serializable dict."""
    if conv is None:
        return {}
    messages_data = []
    for m in conv.messages:
        ts = m.timestamp
        ts_str = ts.isoformat() if hasattr(ts, "isoformat") else str(ts) if ts else ""
        messages_data.append({
            "message_id": m.message_id,
            "direction": m.direction,
            "timestamp": ts_str,
            "text": m.raw_text or m.normalized_text or "",
        })
    state = conv.state
    line_items_data = []
    if state:
        for li in state.line_items:
            mr = li.match_result
            mr_dict = None
            if mr:
                candidates = [
                    {"sku": c.sku, "family": c.family, "description": c.description, "width_m": c.width_m, "length_m": c.length_m}
                    for c in mr.candidates
                ]
                mr_dict = {"status": mr.status.value if mr.status else None, "candidates": candidates}
            line_items_data.append({
                "item_id": li.item_id,
                "family": li.family,
                "qty": li.qty,
                "unit": li.unit,
                "width": li.width,
                "length": li.length,
                "status": li.status.value if li.status else None,
                "match_result": mr_dict,
            })
    return {
        "conversation_id": conv.id,
        "customer_id": conv.customer_id,
        "customer_name": conv.customer_name,
        "messages": messages_data,
        "line_items": line_items_data,
    }


@dataclass
class OrderLineItem:
    """Minimal line item for the final order export."""

    sku: str
    qty: float
    requires_human_verification: bool = False


@dataclass
class OrderResult:
    """
    Final order information for export.
    Pipeline output with all data needed.
    """

    document_type: str = "Oferta_de_Venta"
    currency: str = "MXN"
    line_items: List[OrderLineItem] = field(default_factory=list)
    conversation: Any = None  # Conversation - full object

    def export(self, *, indent: int = 2, print_output: bool = True) -> str:
        """
        Export order as JSON in the specified format.
        Returns the JSON string; optionally prints it.
        """
        payload: Dict[str, Any] = {
            "document_type": self.document_type,
            "currency": self.currency,
            "line_items": [
                {
                    "sku": li.sku,
                    "qty": li.qty,
                    "requires_human_verification": li.requires_human_verification,
                }
                for li in self.line_items
            ],
        }
        if self.conversation:
            payload["conversation"] = _conversation_to_dict(self.conversation)
        out = json.dumps(payload, indent=indent, ensure_ascii=False)
        if print_output:
            print(out)
        return out

    def export_to_path(self, path: str | Path) -> str:
        """Write export JSON to file. Returns the written string."""
        out = self.export(print_output=False)
        Path(path).write_text(out, encoding="utf-8")
        return out

    @classmethod
    def from_conversation(
        cls,
        conversation: Any,
        currency: str = "MXN",
        document_type: str = "Oferta_de_Venta",
    ) -> OrderResult:
        """
        Build OrderResult from conversation and its line_items.
        Only includes items with unique_match; qty defaults to 1 if missing.
        requires_human_verification per item: fields_needing_validation or match != UNIQUE_MATCH.
        """
        line_items = conversation.state.line_items
        order_lines: List[OrderLineItem] = []
        for item in line_items:
            mr = item.match_result
            requires_verification = bool(item.fields_needing_validation) or (
                mr is not None and mr.status != MatchStatus.UNIQUE_MATCH
            )
            if not mr or mr.status != MatchStatus.UNIQUE_MATCH or not mr.candidates:
                continue
            sku = mr.candidates[0].sku
            qty = item.qty if item.qty is not None else 1
            order_lines.append(
                OrderLineItem(
                    sku=sku,
                    qty=qty,
                    requires_human_verification=requires_verification,
                )
            )
        return cls(
            document_type=document_type,
            currency=currency,
            line_items=order_lines,
            conversation=conversation,
        )
