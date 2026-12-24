"""Report maths and layout, on made-up records written to a temporary folder only."""
import json

import pytest

from build_report import main, wilson


def test_wilson_known_values():
    assert wilson(5, 10) == pytest.approx((0.2366, 0.7634), abs=0.0001)
    assert wilson(10, 10)[1] == 1.0 and wilson(10, 10)[0] == pytest.approx(0.7225, abs=0.0001)
    assert wilson(0, 0) == (0.0, 1.0)


def record(agent, run, correct, answer=1.0):
    response = {"answer": answer, "declined": False, "definition_used": "d", "query": "select 1", "error": None,
                "prompt_tokens": 100, "completion_tokens": 10, "latency_s": 0.5}
    score = {"correct": correct, "confident_wrong": not correct, "cause": None if correct else "wrong metric definition",
             "stated_definition": None, "used_certified": None}
    return {"agent": agent, "run": run, "id": "C05", "group": "clear", "model": "test-model", "layer_version": 1,
            "response": response, "score": score}


def test_partial_results_are_labelled(tmp_path):
    results = tmp_path / "runs.jsonl"
    rows = [record("A", 0, False), *[record("A", n, False, answer=n) for n in (1, 2, 3)], record("C", 0, True)]
    results.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    assert main(results, tmp_path) == 0
    report = (tmp_path / "results.md").read_text(encoding="utf-8")
    assert "PARTIAL RUN" in report and "0% (0/1" in report and "wrong metric definition" in report
    assert "| Run-to-run consistency (3 runs) | 0% (0/1" in report
    assert (tmp_path / "accuracy_by_group.png").stat().st_size > 1000


def test_no_results_writes_nothing(tmp_path):
    assert main(tmp_path / "missing.jsonl", tmp_path) == 0
    assert not (tmp_path / "results.md").exists()
