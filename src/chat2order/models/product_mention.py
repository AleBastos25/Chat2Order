from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Set

from ..enums import ProductAction
from .field_evidence import FieldEvidence


@dataclass
class ProductMention:
    """
    Represents a local product mention extracted from a message.
    """

    mention_id: str
    source_message_id: str
    family: Optional[str] = None
    qty: Optional[float] = None
    unit: Optional[str] = None
    width: Optional[float] = None
    length: Optional[float] = None
    action: ProductAction = ProductAction.OTHER
    field_evidences: Optional[Dict[str, FieldEvidence]] = None
    learned_fields: Optional[Set[str]] = None

