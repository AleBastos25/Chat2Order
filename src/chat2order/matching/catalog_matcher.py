from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from ..models.catalog_product import CatalogProduct
from ..models.line_item import LineItem
from ..models.match_result import MatchResult, MatchStatus

def _products_from_catalog(catalog: Dict[str, Any]) -> List[CatalogProduct]:
    out = []
    for p in catalog.get("products", []):
        out.append(
            CatalogProduct(
                sku=p["sku"],
                family=p["family"],
                description=p.get("description"),
                width_m=float(p.get("width_m", 0)),
                length_m=float(p.get("length_m", 0)),
                unity_of_measure=(p.get("unity_of_measure") or "").strip(),
            )
        )
    return out


def _disambiguate_by_dimensions(
    candidates: List[CatalogProduct],
    width: float,
    length: float,
) -> List[CatalogProduct]:
    """Filter candidates by exact width_m and length_m."""
    return [
        p for p in candidates
        if p.width_m == width and p.length_m == length
    ]


def _disambiguate_by_source_text(
    candidates: List[CatalogProduct],
    source_text: str,
    family: str,
) -> List[CatalogProduct]:
    """Filter candidates by description terms in source_text; prefer best match count."""
    text_lower = source_text.lower()
    family_lower = family.lower()
    scored = []
    for p in candidates:
        if not p.description:
            continue
        words = re.findall(r"[a-záàâãéèêíìîóòôõúùûç0-9]+", p.description.lower())
        significant = [w for w in words if len(w) >= 3 and w != family_lower]
        match_count = sum(1 for w in significant if w in text_lower)
        if match_count > 0:
            scored.append((match_count, p))
    if not scored:
        return candidates
    best = max(s[0] for s in scored)
    return [p for cnt, p in scored if cnt == best]


class CatalogMatcher:
    """Deterministic, conservative matcher. Never invents family or SKU."""

    def __init__(self, catalog: Dict[str, Any]) -> None:
        self._products = _products_from_catalog(catalog)

    def match(
        self,
        line_item: LineItem,
        source_text: Optional[str] = None,
    ) -> MatchResult:
        """Match by family; disambiguate by dimensions and source_text when multiple candidates."""
        family = (line_item.family or "").strip()
        if not family:
            return MatchResult(status=MatchStatus.NO_MATCH, candidates=[])

        family_lower = family.lower()
        candidates = [p for p in self._products if p.family.lower() == family_lower]

        if not candidates:
            return MatchResult(status=MatchStatus.NO_MATCH, candidates=[])
        if len(candidates) == 1:
            return MatchResult(status=MatchStatus.UNIQUE_MATCH, candidates=candidates)

        if line_item.width is not None and line_item.length is not None:
            by_dims = _disambiguate_by_dimensions(
                candidates, line_item.width, line_item.length
            )
            if len(by_dims) == 1:
                return MatchResult(status=MatchStatus.UNIQUE_MATCH, candidates=by_dims)
            if by_dims:
                candidates = by_dims

        if source_text and source_text.strip() and len(candidates) > 1:
            by_desc = _disambiguate_by_source_text(candidates, source_text, family)
            if len(by_desc) == 1:
                return MatchResult(status=MatchStatus.UNIQUE_MATCH, candidates=by_desc)
            if by_desc != candidates:
                candidates = by_desc

        return MatchResult(status=MatchStatus.MULTIPLE_CANDIDATES, candidates=candidates)
