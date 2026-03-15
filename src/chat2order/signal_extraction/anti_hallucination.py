"""
Anti-hallucination verifier: ensures extracted values appear in source text and match domain.
"""
import re
from typing import Any, Dict, Optional, Set, Tuple

from ..io import get_catalog_families, get_catalog_units
from ..models.field_evidence import FieldEvidence
from ..memory.aliases import (
        detect_convolution,
        find_span_for_family,
        record_convolution,
        resolve_family,
    )


def _find_span_str(text: str, s: str) -> Optional[str]:
    """Find substring s in text."""
    if not s:
        return None
    m = re.search(re.escape(s), text, re.IGNORECASE)
    return m.group(0) if m else None


def verify_mention(
    payload: Dict[str, Any],
    buyer_block_text: str,
    catalog: Dict[str, Any],
    message_id: str,
    allow_unverified: bool = False,
    aliases_data: Optional[Dict[str, Any]] = None,
    aliases_path: Optional[str] = None,
    min_count: int = 10,
) -> Tuple[bool, Optional[Dict[str, FieldEvidence]], Set[str], Dict[str, Any]]:
    """
    Verify that extracted values are grounded in the text and domain-valid.
    Returns (valid, field_evidences, learned_fields, overrides).
    """
    text = buyer_block_text or ""
    families = [f.lower() for f in get_catalog_families(catalog)]
    units = get_catalog_units(catalog)
    evidences: Dict[str, FieldEvidence] = {}
    learned_fields: Set[str] = set()

    data = aliases_data if aliases_data is not None else {"validated": {"family": {}, "unit": {}}, "learned": {"family": {}, "unit": {}}}

    has_any_field = any(
        payload.get(k) is not None
        and (str(payload.get(k)).strip() if isinstance(payload.get(k), str) else True)
        for k in ("family", "qty", "unit", "width", "length")
    )
    if not has_any_field:
        return True, {}, set(), {}

    overrides: Dict[str, Any] = {}
    family = payload.get("family")
    if family is not None and str(family).strip():
        family_str = str(family).strip().lower()
        target_family = None
        is_learned = False
        if family_str in families:
            target_family = family_str
        else:
            target_family, is_learned = resolve_family(family_str, data, list(get_catalog_families(catalog)), min_count)
            if target_family is None:
                conv = detect_convolution(text, family_str, list(get_catalog_families(catalog)))
                if conv:
                    alias_key, target_family = conv
                    if aliases_path:
                        record_convolution(alias_key, target_family, data, aliases_path)
                    learned_fields.add("family")
                elif not allow_unverified:
                    return False, None, set(), {}
                else:
                    evidences["family"] = FieldEvidence(message_id=message_id, span="", field="family", raw_value=family_str)
            elif is_learned:
                learned_fields.add("family")
            if target_family:
                overrides["family"] = target_family

        if target_family is not None:
            span = find_span_for_family(target_family, text, data, list(get_catalog_families(catalog)), min_count)
            if not span:
                has_update_fields = (
                    payload.get("width") is not None
                    or payload.get("length") is not None
                    or payload.get("qty") is not None
                )
                if family_str in families and has_update_fields:
                    span = ""
                elif not allow_unverified:
                    return False, None, set(), {}
            evidences["family"] = FieldEvidence(
                message_id=message_id,
                span=span or "",
                field="family",
                raw_value=family_str,
            )

    qty = payload.get("qty")
    if qty is not None:
        try:
            qty_val = float(qty)
        except (TypeError, ValueError):
            if allow_unverified:
                evidences["qty"] = FieldEvidence(message_id=message_id, span="", field="qty", raw_value=str(qty))
            else:
                return False, None, set(), {}
        num_pattern = r"\d+(?:[.,]\d+)?"
        span = None
        for m in re.finditer(num_pattern, text):
            part = m.group(0)
            try:
                v = float(part.replace(",", "."))
                if abs(v - qty_val) < 0.001:
                    span = part
                    break
            except (ValueError, TypeError):
                pass
        if span:
            evidences["qty"] = FieldEvidence(message_id=message_id, span=span, field="qty", raw_value=span)
        elif allow_unverified:
            evidences["qty"] = FieldEvidence(message_id=message_id, span="", field="qty", raw_value=str(qty))
        else:
            return False, None, set(), {}

    unit = payload.get("unit")
    if unit is not None and str(unit).strip():
        unit_str = str(unit).strip().lower()
        span = _find_span_str(text, unit_str)
        if span:
            evidences["unit"] = FieldEvidence(message_id=message_id, span=span, field="unit", raw_value=unit_str)
        elif unit_str in units or any(u in unit_str or unit_str in u for u in units):
            evidences["unit"] = FieldEvidence(message_id=message_id, span="", field="unit", raw_value=unit_str)
        elif allow_unverified:
            evidences["unit"] = FieldEvidence(message_id=message_id, span="", field="unit", raw_value=unit_str)
        else:
            return False, None, set(), {}

    width = payload.get("width")
    length = payload.get("length")
    dim_pattern = r"(\d+(?:[.,]\d+)?)\s*[xX×]\s*(\d+(?:[.,]\d+)?)"
    dim_matches = list(re.finditer(dim_pattern, text))
    dim_ok = False
    if width is not None or length is not None:
        for dim_match in dim_matches:
            w_str, l_str = dim_match.group(1), dim_match.group(2)
            try:
                w_val = float(w_str.replace(",", "."))
                l_val = float(l_str.replace(",", "."))
                span_full = dim_match.group(0)
                w_ok = width is None or abs(w_val - float(width)) < 0.001
                l_ok = length is None or abs(l_val - float(length)) < 0.001
                if w_ok and l_ok:
                    if width is not None:
                        evidences["width"] = FieldEvidence(message_id=message_id, span=span_full, field="width", raw_value=w_str)
                    if length is not None:
                        evidences["length"] = FieldEvidence(message_id=message_id, span=span_full, field="length", raw_value=l_str)
                    dim_ok = True
                    break
            except (ValueError, TypeError):
                pass
        if not dim_ok:
            if allow_unverified:
                if width is not None:
                    evidences["width"] = FieldEvidence(message_id=message_id, span="", field="width", raw_value=str(width))
                if length is not None:
                    evidences["length"] = FieldEvidence(message_id=message_id, span="", field="length", raw_value=str(length))
            else:
                return False, None, set(), {}

    if not evidences and not any(
        payload.get(k) is not None and (str(payload.get(k)).strip() if isinstance(payload.get(k), str) else True)
        for k in ("family", "qty", "unit", "width", "length")
    ):
        return False, None, set(), {}

    return True, evidences, learned_fields, overrides
