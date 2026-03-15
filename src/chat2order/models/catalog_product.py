from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class CatalogProduct:
    """Product from catalog as source of truth."""

    sku: str
    family: str
    description: Optional[str]
    width_m: float
    length_m: float
    unity_of_measure: str
