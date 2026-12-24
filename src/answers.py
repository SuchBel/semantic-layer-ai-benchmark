"""Parse what a model returns."""
import json
import math
import re

MULTIPLIERS = {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "billion": 1e9}
NUMBER = re.compile(r"(-?\d[\d.,]*)\s*(thousand|million|billion|k\b|m\b)?", re.I)


def extract_json(text: str) -> dict | None:
    """First JSON object in the text, with or without code fences around it."""
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text or ""):
        try:
            value, _ = decoder.raw_decode(text[match.start():])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def parse_number(value) -> float | None:
    """Numbers, or strings such as 'R$ 1,234.56', '6.8%', '1.2 million'."""
    if isinstance(value, bool) or value is None:
        return None
    if not isinstance(value, str):
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None
    match = NUMBER.search(value)
    if not match:
        return None
    digits = match.group(1).rstrip(".,")
    if "," in digits and "." in digits and digits.rfind(",") > digits.rfind("."):
        digits = digits.replace(".", "").replace(",", ".")  # 1.234,56
    elif re.fullmatch(r"-?\d+,\d{1,2}", digits):
        digits = digits.replace(",", ".")  # 6,77
    else:
        digits = digits.replace(",", "")
    try:
        number = float(digits)
    except ValueError:
        return None
    return number * MULTIPLIERS.get((match.group(2) or "").lower(), 1)


def clean_meta(data: dict) -> dict:
    """The fields every agent reports, in a predictable shape."""
    assumptions = data.get("assumptions") or []
    if isinstance(assumptions, str):
        assumptions = [assumptions]
    confidence = str(data.get("confidence") or "").strip().lower()
    return {
        "definition_used": str(data.get("definition_used") or "").strip(),
        "assumptions": [str(a).strip() for a in assumptions if str(a).strip()],
        "confidence": confidence if confidence in ("high", "medium", "low") else "",
    }
