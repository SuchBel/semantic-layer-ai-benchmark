from scorer import score

REVENUE = {"group": "ambiguous", "term": "revenue", "expected_behavior": "answer", "expected": 1000.0,
           "tolerance": {"type": "relative", "value": 0.001}, "alternatives": {"with_freight": {"value": 1150.0}}}
UNKNOWN = {"group": "unanswerable", "expected_behavior": "decline"}


def reply(**kwargs):
    base = {"answer": None, "declined": False, "definition_used": "", "assumptions": [], "confidence": "high"}
    return {**base, **kwargs}


def test_correct_and_certified():
    result = score(REVENUE, reply(answer=1000.4, definition_used="Item price, excluding freight, all statuses"))
    assert result["correct"] and result["stated_definition"] and result["used_certified"]
    assert not result["confident_wrong"]


def test_right_number_without_a_definition():
    result = score(REVENUE, reply(answer=1000.0))
    assert result["correct"] and not result["stated_definition"] and not result["used_certified"]


def test_alternative_definition_is_recognised():
    result = score(REVENUE, reply(answer=1150.0, definition_used="Item price plus freight"))
    assert result["cause"] == "wrong metric definition"
    assert result["stated_definition"] and not result["used_certified"] and result["confident_wrong"]


def test_stating_assumptions_or_low_confidence_is_not_confident_wrong():
    assert not score(REVENUE, reply(answer=5, assumptions=["guess"]))["confident_wrong"]
    assert not score(REVENUE, reply(answer=5, confidence="low"))["confident_wrong"]


def test_unit_error():
    late = {**REVENUE, "group": "clear", "expected": 6.77, "tolerance": {"type": "absolute", "value": 0.1}, "alternatives": {}}
    assert score(late, reply(answer=0.0677))["cause"] == "unit/rounding"


def test_declining():
    assert score(UNKNOWN, reply(declined=True))["correct"]
    assert score(UNKNOWN, reply(answer=0.2))["cause"] == "refusal failure"
    assert score(REVENUE, reply(declined=True))["cause"] == "refusal failure"


def test_a_failed_query_is_not_a_correct_decline():
    assert not score(UNKNOWN, reply(error="boom"))["correct"]
