import re

from .models import DetectedTable, ReceiptDecision
from .validation import extract_left_column_keys, normalize_key


def get_value_for_key(table: DetectedTable, key: str) -> str | None:
    left_norm = extract_left_column_keys(table)
    key_norm = normalize_key(key)
    for i, ln in enumerate(left_norm):
        if key_norm in ln or ln in key_norm:
            if i < len(table.right_values):
                return table.right_values[i]
    return None


def normalize_amount(s: str) -> float | None:
    cleaned = re.sub(r"[^\d.,]", "", s)
    m = re.search(r"[\d,]*\.?\d+", cleaned)
    if not m:
        return None
    try:
        return float(m.group().replace(",", ""))
    except ValueError:
        return None


def normalize_datetime(s: str) -> str | None:
    s = s.strip()
    if re.match(r"[\d/]+\s+[\d:]+", s):
        return s
    return s if s else None


def extract_receipt_fields(table: DetectedTable | None) -> dict:
    if table is None:
        return {}
    fields = {}
    for i, key in enumerate(table.left_keys):
        k = key.strip().rstrip(":")
        if i < len(table.right_values):
            fields[k] = table.right_values[i].strip()
    amount_raw = get_value_for_key(table, "Importe")
    if amount_raw:
        val = normalize_amount(amount_raw)
        if val is not None:
            fields["amount"] = val
    dt_raw = get_value_for_key(table, "Fecha y Hora de Captura")
    if dt_raw:
        fields["date"] = normalize_datetime(dt_raw) or dt_raw
    tracking = get_value_for_key(table, "Clave de rastreo")
    if tracking:
        fields["tracking_key"] = tracking.strip()
    return fields


def build_receipt_output(decision: ReceiptDecision, fields: dict) -> dict:
    if decision.is_valid and fields.get("amount") is not None and fields.get("date") and fields.get("tracking_key"):
        out = {
            "payment_verified": True,
            "score": round(decision.score, 2),
            "amount": fields["amount"],
            "date": fields["date"],
            "tracking_key": fields["tracking_key"],
        }
        for k, v in fields.items():
            if k not in out and v is not None and v != "":
                out[k] = v
        return out
    reasons_str = "; ".join(decision.reasons) if decision.reasons else "Unknown"
    return {
        "payment_verified": False,
        "internal_comments": f"Rejected: {reasons_str}",
        "score": round(decision.score, 2),
        "reasons": decision.reasons,
    }
