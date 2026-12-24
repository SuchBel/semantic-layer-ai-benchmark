"""Double-check every gold answer two ways: re-run the gold SQL, and ask the semantic layer."""
import sys
from collections import Counter
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from semantic_layer import DB_PATH, SemanticLayer  # noqa: E402


def within(actual, expected, tolerance):
    allowed = tolerance["value"] * abs(expected) if tolerance["type"] == "relative" else tolerance["value"]
    return abs(actual - expected) <= allowed + 1e-9


def load_questions():
    return yaml.safe_load((ROOT / "questions.yaml").read_text(encoding="utf-8"))["questions"]


def semantic_value(layer, check):
    result = layer.query_metric(check["metric"], check.get("dimensions", []), check["filters"])
    values = [row[check["metric"]] for row in result["rows"] if row[check["metric"]] is not None]
    return max(values) if check.get("pick") == "max" else values[0]


def verify():
    questions = load_questions()
    answerable = [q for q in questions if q["expected_behavior"] == "answer"]
    with duckdb.connect(str(DB_PATH), read_only=True) as con:
        gold = {q["id"]: float(con.execute(q["gold_sql"]).fetchall()[0][0]) for q in answerable}
    layer = SemanticLayer()
    problems, blind_spots = [], []
    for q in answerable:
        if abs(gold[q["id"]] - q["expected"]) > 0.001:
            problems.append(f"{q['id']}: gold SQL now gives {gold[q['id']]}, file says {q['expected']}")
        other = semantic_value(layer, q["semantic_check"])
        if not within(other, q["expected"], q["tolerance"]):
            problems.append(f"{q['id']}: semantic layer gives {other}, gold SQL gives {q['expected']}")
        for name, alt in q.get("alternatives", {}).items():
            if within(alt["value"], q["expected"], q["tolerance"]):
                blind_spots.append(f"{q['id']}: '{name}' ({alt['value']}) passes as {q['expected']}")
    return questions, answerable, problems, blind_spots


if __name__ == "__main__":
    questions, answerable, problems, blind_spots = verify()
    print(f"{len(questions)} questions: {dict(Counter(q['group'] for q in questions))}")
    print(f"{len(answerable)} numeric answers checked against gold SQL and the semantic layer, {len(problems)} mismatches")
    for line in problems:
        print("  MISMATCH", line)
    print(f"{len(blind_spots)} alternative definitions too close to tell apart by number:")
    for line in blind_spots:
        print("  ", line)
    sys.exit(1 if problems else 0)
