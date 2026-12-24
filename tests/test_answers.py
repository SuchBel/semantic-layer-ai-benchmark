import pytest

from answers import clean_meta, extract_json, parse_number


@pytest.mark.parametrize("value, expected", [
    (7423, 7423.0), (6.77, 6.77), ("7,423", 7423.0), ("R$ 13,591,643.70", 13591643.70), ("6.8%", 6.8),
    ("1.2 million", 1_200_000.0), ("13.6M", 13_600_000.0), ("1.234,56", 1234.56), ("6,77", 6.77),
    ("about 12.5 days.", 12.5), ("-3", -3.0),
    (None, None), (True, None), ("no data", None), (float("nan"), None),
])
def test_parse_number(value, expected):
    assert parse_number(value) == (pytest.approx(expected) if expected is not None else None)


@pytest.mark.parametrize("text", [
    '{"sql": "select 1"}', '```json\n{"sql": "select 1"}\n```', 'Here you go: {"sql": "select 1"} Done.',
])
def test_extract_json(text):
    assert extract_json(text) == {"sql": "select 1"}


def test_extract_json_failure():
    assert extract_json("I cannot answer {that") is None


def test_clean_meta():
    meta = clean_meta({"assumptions": "BRL", "confidence": "HIGH"})
    assert meta == {"definition_used": "", "assumptions": ["BRL"], "confidence": "high"}
