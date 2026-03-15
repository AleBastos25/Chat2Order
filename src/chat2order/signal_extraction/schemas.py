import json


ALLOWED_ACTIONS = {"add", "update", "confirm", "cancel", "other"}


def _to_float(value):
    try:
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            v = value.strip().replace(",", ".")
            return float(v)
    except (ValueError, TypeError):
        return None
    return None


def _to_str(value):
    if isinstance(value, str):
        v = value.strip()
        return v if v else None
    return None


def _normalize_action(value):
    if not isinstance(value, str):
        return "other"
    v = value.strip().lower()
    if v in ALLOWED_ACTIONS:
        return v
    return "other"


def _extract_json_from_response(raw_text: str) -> str:
    """Strip LLM preamble/markdown; return substring that is valid JSON."""
    text = (raw_text or "").strip() if isinstance(raw_text, str) else ""
    # Strip markdown code block if present
    if text.startswith("```"):
        first_nl = text.find("\n")
        if first_nl >= 0:
            text = text[first_nl + 1 :].strip()
        if text.endswith("```"):
            text = text[:-3].strip()
    start = text.find("{")
    if start < 0:
        return text
    try:
        _, end = json.JSONDecoder().raw_decode(text, start)
        return text[start:end]
    except json.JSONDecodeError:
        return text[start:]


def parse_llm_response(raw_text):
    """
    Parse and validate the JSON returned by the LLM.
    """
    to_parse = _extract_json_from_response(raw_text or "")
    try:
        data = json.loads(to_parse)
    except Exception:
        return None

    if not isinstance(data, dict):
        return None

    mentions = data.get("mentions")
    if not isinstance(mentions, list):
        return None

    cleaned = []

    for item in mentions:
        if not isinstance(item, dict):
            continue

        family = _to_str(item.get("family"))
        qty = _to_float(item.get("qty"))
        unit = _to_str(item.get("unit"))
        width = _to_float(item.get("width"))
        length = _to_float(item.get("length"))
        action = _normalize_action(item.get("action"))

        cleaned.append(
            {
                "family": family,
                "qty": qty,
                "unit": unit,
                "width": width,
                "length": length,
                "action": action,
            }
        )

    return cleaned

