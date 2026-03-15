from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from ..enums import LineItemStatus, ProductAction
from .field_evidence import FieldEvidence
from .line_item import LineItem
from .product_mention import ProductMention


def _norm(s) -> str:
    return (s or "").strip().lower()


def _evidences_from_mention(mention: ProductMention) -> dict:
    """Build Dict[str, List[FieldEvidence]] from mention.field_evidences."""
    out = {}
    if mention.field_evidences:
        for field_name, fe in mention.field_evidences.items():
            out.setdefault(field_name, []).append(fe)
    else:
        for field_name, val in [("family", mention.family), ("qty", mention.qty), ("unit", mention.unit), ("width", mention.width), ("length", mention.length)]:
            if val is not None:
                out.setdefault(field_name, []).append(
                    FieldEvidence(message_id=mention.source_message_id, span="", field=field_name, raw_value=str(val))
                )
    return out


@dataclass
class ConversationState:
    """Holds the evolving commercial state for a conversation."""

    line_items: List[LineItem] = field(default_factory=list)
    current_focus_index: int | None = None

    def _mention_is_complete(self, mention) -> bool:
        """Mention has enough info to consider the product fully specified."""
        has_family = mention.family is not None
        has_qty = mention.qty is not None
        w, l = mention.width, mention.length
        has_dims = w is not None and l is not None
        return has_family and has_qty and has_dims

    def create_item_from_mention(self, mention):
        """
        Create a new LineItem from a mention (partial data is ok) and make it focused.
        """
        evidences = _evidences_from_mention(mention)
        fields_needing_validation = set(mention.learned_fields or [])
        item = LineItem(
            item_id=mention.mention_id,
            family=mention.family,
            qty=mention.qty,
            unit=mention.unit,
            width=mention.width,
            length=mention.length,
            status=LineItemStatus.OPEN,
            evidences=evidences,
            fields_needing_validation=fields_needing_validation,
        )
        self.line_items.append(item)
        self.current_focus_index = len(self.line_items) - 1
        if self._mention_is_complete(mention):
            item.confirm()
        return item

    def update_item_at_index(self, mention: ProductMention, index: int) -> None:
        """Update the item at index using data from a mention."""
        item = self.line_items[index]
        new_evs = _evidences_from_mention(mention)
        if mention.family is not None:
            item.family = mention.family
        if mention.qty is not None:
            item.qty = mention.qty
        if mention.unit is not None:
            item.unit = mention.unit
        if mention.width is not None:
            item.width = mention.width
        if mention.length is not None:
            item.length = mention.length
        for field_name, evs in new_evs.items():
            item.evidences.setdefault(field_name, []).extend(evs)
        if mention.learned_fields:
            item.fields_needing_validation.update(mention.learned_fields)

    def _focused_item(self) -> LineItem | None:
        fi = self.current_focus_index
        if fi is not None and 0 <= fi < len(self.line_items):
            return self.line_items[fi]
        return None

    def update_current_item(self, mention: ProductMention) -> None:
        focused = self._focused_item()
        if focused is not None:
            self.update_item_at_index(mention, self.current_focus_index)

    def confirm_current_item(self) -> None:
        """
        Confirm the item currently in focus, if any.
        """

        self.line_items[self.current_focus_index].confirm()

    def cancel_current_item(self) -> None:
        """
        Cancel the item currently in focus, if any.
        """
        self.line_items[self.current_focus_index].cancel()

    def apply_mentions(
        self,
        mentions: List[ProductMention],
        catalog_families: list | None = None,
    ) -> None:
        """Apply mentions. ADD creates/updates; UPDATE targets by family or focus."""
        families_lower = {_norm(f) for f in (catalog_families or [])}

        for mention in mentions:
            action = mention.action or ProductAction.OTHER

            if action == ProductAction.ADD:
                focused = self._focused_item()
                family_ok = bool(families_lower) and _norm(mention.family) in families_lower
                has_qty_or_dims = mention.qty is not None or (mention.width is not None and mention.length is not None)

                if focused and mention.family and _norm(mention.family) == _norm(focused.family):
                    self.update_current_item(mention)
                elif families_lower and not family_ok and has_qty_or_dims and focused:
                    self.update_current_item(mention)
                else:
                    self.create_item_from_mention(mention)

            elif action == ProductAction.UPDATE:
                target_idx = None
                if mention.family:
                    fam = _norm(mention.family)
                    for i, it in enumerate(self.line_items):
                        if it.family and _norm(it.family) == fam:
                            target_idx = i
                            break
                    if target_idx is None:
                        self.create_item_from_mention(mention)
                        continue
                focused = self._focused_item()
                if focused is not None:
                    target_idx = self.current_focus_index
                if target_idx is not None:
                    self.update_item_at_index(mention, target_idx)
                    self.current_focus_index = target_idx

            elif action == ProductAction.CONFIRM:
                if self._focused_item() is not None:
                    self.confirm_current_item()

            elif action == ProductAction.CANCEL:
                if self._focused_item() is not None:
                    self.cancel_current_item()

