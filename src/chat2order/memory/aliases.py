import json
import re
from typing import Dict, List, Optional, Tuple
from ..io import save_json


def resolve_family(
    alias_key: str,
    data: dict,
    families: List[str],
    min_count: int,
) -> Tuple[Optional[str], bool]:
    """
    Resolve alias to catalog family. Returns target_family and whether it was learned.
    """
    alias_key = alias_key.strip().lower()
    families_lower = [f.lower() for f in families]

    validated_fam = data.get("validated", {}).get("family", {})
    if alias_key in validated_fam:
        target = validated_fam[alias_key].get("target_value")
        if target and target.lower() in families_lower:
            return target, False

    learned_fam = data.get("learned", {}).get("family", {})
    if alias_key in learned_fam:
        entry = learned_fam[alias_key]
        count = entry.get("support_count", 0)
        if count >= min_count:
            target = entry.get("target_value")
            if target and target.lower() in families_lower:
                return target, True

    return None, False


def _find_span_str(text: str, s: str) -> Optional[str]:
    if not s:
        return None
    m = re.search(re.escape(s), text, re.IGNORECASE)
    return m.group(0) if m else None


def find_span_for_family(
    family_str: str,
    text: str,
    data: dict,
    families: List[str],
    min_count: int,
) -> Optional[str]:
    """
    Find span in text that supports family_str. Checks exact, prefix, validated and learned aliases.
    """
    family_lower = family_str.strip().lower()
    families_lower = [f.lower() for f in families]
    validated_fam = data.get("validated", {}).get("family", {})
    learned_fam = data.get("learned", {}).get("family", {})

    span = _find_span_str(text, family_str)
    if span:
        return span
    if len(family_str) >= 4:
        span = _find_span_str(text, family_str[:4])
        if span:
            return span

    for alias_key, entry in validated_fam.items():
        if entry.get("target_value", "").lower() == family_lower:
            span = _find_span_str(text, alias_key)
            if span:
                return span

    for alias_key, entry in learned_fam.items():
        if entry.get("support_count", 0) >= min_count and entry.get("target_value", "").lower() == family_lower:
            span = _find_span_str(text, alias_key)
            if span:
                return span

    return None


def detect_convolution(text: str, llm_family: str, families: List[str]) -> Optional[Tuple[str, str]]:
    """
    Detect substring relation between text and catalog family. Returns (alias_key, target_family).
    """
    text_lower = text.lower()
    llm_lower = llm_family.strip().lower()
    families_lower = [f.lower() for f in families]

    for fam in families_lower:
        if len(fam) < 4:
            continue
        for sublen in range(len(fam), 3, -1):
            for start in range(len(fam) - sublen + 1):
                sub = fam[start : start + sublen]
                if sub in text_lower and (llm_lower == fam or sub in llm_lower or llm_lower in fam):
                    return (sub, fam)

    if llm_lower in text_lower and len(llm_lower) >= 4 and llm_lower in families_lower:
        return (llm_lower, llm_lower)

    return None


def record_convolution(alias_key: str, target_family: str, data: dict, path: str) -> None:
    """Add or increment learned entry for alias_key -> target_family."""
    alias_key = alias_key.strip().lower()
    target_family = target_family.strip().lower()

    learned = data.setdefault("learned", {})
    fam = learned.setdefault("family", {})
    if alias_key in fam:
        entry = fam[alias_key]
        if entry.get("target_value", "").lower() == target_family:
            entry["support_count"] = entry.get("support_count", 0) + 1
        else:
            fam[alias_key] = {"target_value": target_family, "support_count": 1}
    else:
        fam[alias_key] = {"target_value": target_family, "support_count": 1}

    save_json(data, path)


def get_usable_aliases_for_family(data: dict, families: List[str], min_count: int) -> Dict[str, str]:
    """Return dict alias_key -> target_value for all validated + learned (count >= min) family aliases."""
    out = {}
    families_lower = [f.lower() for f in families]
    for alias_key, entry in data.get("validated", {}).get("family", {}).items():
        t = entry.get("target_value", "").lower()
        if t in families_lower:
            out[alias_key.lower()] = t
    for alias_key, entry in data.get("learned", {}).get("family", {}).items():
        if entry.get("support_count", 0) >= min_count:
            t = entry.get("target_value", "").lower()
            if t in families_lower:
                out[alias_key.lower()] = t
    return out
