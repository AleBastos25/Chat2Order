import unicodedata

from .config import (
    KEY_ANCHOR,
    REQUIRED_KEYS,
    WEIGHT_COMPROBANTE,
    WEIGHT_GEOM,
    WEIGHT_KEYS,
    WEIGHT_ORDER,
    WEIGHT_TABLE,
)
from .geometry import geometry_score
from .models import DetectedTable, ReceiptDecision, TextNode


def normalize_key(s: str) -> str:
    s = " ".join(s.lower().split())
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s


def extract_left_column_keys(table: DetectedTable) -> list[str]:
    return [normalize_key(k) for k in table.left_keys]


def find_comprobante_anchor(nodes: list[TextNode]) -> bool:
    for n in nodes:
        if KEY_ANCHOR.upper() in n.text.upper():
            return True
    return False


def compute_receipt_score(
    table: DetectedTable | None,
    has_comprobante: bool,
    required_keys: list[str] | None = None,
    model_table: DetectedTable | None = None,
) -> float:
    req = required_keys or REQUIRED_KEYS
    s = 0.0
    if has_comprobante:
        s += WEIGHT_COMPROBANTE
    if table is not None and table.n_rows >= 3 and table.n_cols == 2:
        s += WEIGHT_TABLE
    else:
        return s

    left_norm = extract_left_column_keys(table)
    req_norm = [normalize_key(k) for k in req]
    found_req = sum(1 for r in req_norm if any(r in l or l in r for l in left_norm))
    s += WEIGHT_KEYS * (found_req / len(req_norm)) if req_norm else 0

    first_found = -1
    for i, ln in enumerate(left_norm):
        if any(normalize_key(r) in ln or ln in normalize_key(r) for r in req):
            first_found = i
            break
    if first_found >= 0:
        s += WEIGHT_ORDER

    geom = geometry_score(model_table, table)
    s += WEIGHT_GEOM * geom
    return min(1.0, s)


def classify_receipt(
    table: DetectedTable | None,
    has_comprobante: bool,
    required_keys: list[str] | None = None,
    model_table: DetectedTable | None = None,
) -> ReceiptDecision:
    req = required_keys if required_keys is not None else REQUIRED_KEYS
    reasons = []
    if not has_comprobante:
        reasons.append("COMPROBANTE not found")
    if table is None:
        reasons.append("Table not detected")
    missing = []
    required_found = []
    if table is not None:
        left_norm = extract_left_column_keys(table)
        for rk in req:
            rn = normalize_key(rk)
            found = any(rn in ln or ln in rn for ln in left_norm)
            if found:
                required_found.append(rk)
            else:
                missing.append(rk)
    if missing:
        reasons.append(f"Missing required keys: {missing}")

    score = compute_receipt_score(table, has_comprobante, req, model_table)
    has_required = all(
        any(normalize_key(rk) in normalize_key(k) or normalize_key(k) in normalize_key(rk) for k in required_found)
        for rk in ["Importe", "Clave de rastreo", "Fecha y Hora de Captura"]
    )
    is_valid = has_comprobante and table is not None and has_required
    return ReceiptDecision(
        is_valid=is_valid,
        score=score,
        reasons=reasons,
        required_keys_found=required_found,
        missing_keys=missing,
    )
