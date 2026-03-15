from __future__ import annotations

from datetime import datetime
from typing import List, Tuple

from ..io import get_catalog_families, load_json
from .conversation_state import ConversationState
from .message import Message


def _get_families(catalog_or_extractor) -> list:
    """Return family list from extractor.catalog or catalog dict."""
    catalog = getattr(catalog_or_extractor, "catalog", catalog_or_extractor) if catalog_or_extractor else None
    return list(get_catalog_families(catalog)) if catalog else []



def _parse_timestamp(ts: str | datetime) -> datetime:
    if isinstance(ts, str):
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return ts


def _group_by_direction(messages: List[Message]) -> List[Tuple[str, List[Message]]]:
    """Group consecutive messages by direction. Returns [(direction, [msg, ...]), ...]."""
    if not messages:
        return []
    blocks = []
    current_dir = messages[0].direction
    current_block = [messages[0]]
    for msg in messages[1:]:
        if msg.direction == current_dir:
            current_block.append(msg)
        else:
            blocks.append((current_dir, current_block))
            current_dir = msg.direction
            current_block = [msg]
    blocks.append((current_dir, current_block))
    return blocks


def _message_from_raw(raw: dict, index: int = 0) -> Message:
    return Message(
        message_id=raw.get("message_id") or f"m{index+1}",
        role=raw.get("role", "user"),
        direction=raw["direction"],
        timestamp=_parse_timestamp(raw["timestamp"]),
        raw_text=raw.get("text", raw.get("content", "")),
    )


class Conversation:
    """Container for the full conversation and its evolving state."""

    def __init__(self, path: str, extractor):
        data = load_json(path)
        self.id = data["conversation_id"]
        self.customer_id = data.get("customer_id")
        self.customer_name = data.get("customer_name")
        self.state = ConversationState()
        self.messages: List[Message] = []
        raw_msgs = data.get("messages") or data.get("conversation_history") or []
        to_process = [
            _message_from_raw({**r, "message_id": r.get("message_id") or f"m{i+1}", "text": r.get("text", r.get("content", ""))}, i)
            for i, r in enumerate(raw_msgs)
        ]
        for msg in to_process:
            msg.normalize()

        last_seller_block = ""
        for direction, block in _group_by_direction(to_process):
            if direction != "inbound":
                last_seller_block = "\n".join(m.normalized_text or m.raw_text for m in block)
                for m in block:
                    self.add_message(m)
                continue

            for m in block:
                mentions = extractor.extract(
                    seller_block=last_seller_block,
                    buyer_block_messages=[m],
                    active_items=self.state.line_items,
                )
                if mentions:
                    self.state.apply_mentions(mentions, catalog_families=_get_families(extractor))
                m.extracted_mentions = mentions if mentions else []
                self.add_message(m)

    def add_message(self, message: Message) -> None:
        self.messages.append(message)

    def process_message(self, message: Message) -> None:
        message.normalize()
        if message.extracted_mentions:
            self.state.apply_mentions(
                message.extracted_mentions,
                catalog_families=_get_families(getattr(message, "_extractor", None)),
            )
        self.add_message(message)
