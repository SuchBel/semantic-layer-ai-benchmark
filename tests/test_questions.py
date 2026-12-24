"""The question set must be well formed. No LLM calls, no warehouse needed."""
from collections import Counter

import yaml

from semantic_layer import ROOT

QUESTIONS = yaml.safe_load((ROOT / "questions.yaml").read_text(encoding="utf-8"))["questions"]


def test_size_groups_and_unique_ids():
    assert 50 <= len(QUESTIONS) <= 60
    assert len({q["id"] for q in QUESTIONS}) == len(QUESTIONS)
    counts = Counter(q["group"] for q in QUESTIONS)
    assert set(counts) == {"clear", "ambiguous", "synonym", "unanswerable"} and min(counts.values()) >= 10


def test_each_question_has_what_scoring_needs():
    for q in QUESTIONS:
        if q["expected_behavior"] == "answer":
            assert isinstance(q["expected"], float) and q["tolerance"]["type"] in ("absolute", "relative"), q["id"]
            assert q["gold_sql"].lstrip().lower().startswith("select"), q["id"]
        else:
            assert q["expected_behavior"] == "decline" and q["reason"], q["id"]
        if q["group"] == "ambiguous":
            assert q["term"] and q["alternatives"], q["id"]
