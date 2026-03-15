from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, List

import unicodedata


@dataclass
class Message:
    """
    Represents a single message in a conversation.
    """

    message_id: str
    role: str
    direction: str  # "inbound" or "outbound"
    timestamp: datetime
    raw_text: str
    normalized_text: str | None = None
    extracted_mentions: List[Any] = field(default_factory=list)

    def normalize(self):
        """
        Populate normalized_text.
        """
        text = self.raw_text.strip()
        parts = text.split()
        normalized = " ".join(parts).lower()
        normalized = unicodedata.normalize("NFD", normalized)
        normalized = "".join(
            ch for ch in normalized if unicodedata.category(ch) != "Mn"
        )
        self.normalized_text = normalized
