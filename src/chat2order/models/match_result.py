from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import List

from .catalog_product import CatalogProduct


class MatchStatus(str, Enum):
    UNIQUE_MATCH = "unique_match"
    MULTIPLE_CANDIDATES = "multiple_candidates"
    NO_MATCH = "no_match"


@dataclass
class MatchResult:
    status: MatchStatus
    candidates: List[CatalogProduct]
