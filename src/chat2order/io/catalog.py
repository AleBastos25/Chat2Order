"""
I/O for catalog data. Load once and pass as input to consumers.
"""
import json
from typing import Any, Dict, List


def load_catalog(path: str) -> Dict[str, Any]:
    """
    Load full catalog from JSON file. Import everything at once.
    """
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_catalog_families(catalog: Dict[str, Any]) -> List[str]:
    """Extract unique family names from loaded catalog."""
    return list({p["family"] for p in catalog["products"]})


def get_products_summary(catalog: Dict[str, Any]) -> List[str]:
    """Return list of 'family (description)' strings for prompt context."""
    out = []
    for p in catalog.get("products", []):
        family = (p.get("family") or "").strip()
        desc = (p.get("description") or "").strip()
        if family and desc:
            out.append(f"{family} ({desc})")
        elif family:
            out.append(family)
    return out


def get_catalog_units(catalog: Dict[str, Any]) -> List[str]:
    """Extract unique units of measure from catalog products."""
    units = set()
    for p in catalog.get("products", []):
        u = (p.get("unity_of_measure") or "").strip().lower()
        if u:
            units.add(u)
            if not u.endswith("s"):
                units.add(u + "s") # plural
    return list(units)
