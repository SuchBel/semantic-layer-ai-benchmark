"""Run the agents on the questions. Resumable: finished (agent, question, run) triples are skipped.

    python src/run_benchmark.py --phase primary
    python src/run_benchmark.py --ids C01,B01,U07        # small trial
"""
import argparse
import json
import sys
import time
from itertools import zip_longest
from pathlib import Path

import yaml

from agents import SemanticAgent, SqlAgent
from llm import LLM, BudgetExhausted
from scorer import score
from semantic_layer import SemanticLayer

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results" / "runs.jsonl"
PRIMARY_TEMPERATURE, CONSISTENCY_TEMPERATURE, CONSISTENCY_RUNS = 0.0, 0.7, 3


def load_questions(ids=None) -> list[dict]:
    questions = yaml.safe_load((ROOT / "questions.yaml").read_text(encoding="utf-8"))["questions"]
    if ids:
        unknown = set(ids) - {q["id"] for q in questions}
        if unknown:
            raise SystemExit(f"Unknown question ids: {', '.join(sorted(unknown))}")
        return [q for q in questions if q["id"] in ids]
    # Round-robin over groups, so a partial run still covers every group.
    groups = {}
    for q in questions:
        groups.setdefault(q["group"], []).append(q)
    return [q for row in zip_longest(*groups.values()) for q in row if q]


def done_records(path: Path) -> dict:
    if not path.exists():
        return {}
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return {r["key"]: r for r in records}


def describe(record: dict, verbose: bool) -> str:
    response = record["response"]
    mark = "ok " if record["score"]["correct"] else "BAD"
    answer = "declined" if response["declined"] else response["answer"]
    tokens = response["prompt_tokens"] + response["completion_tokens"]
    line = f"{mark} {record['id']} {record['agent']}  answer={answer}  tokens={tokens}"
    if verbose:
        line += f"\n      definition: {response['definition_used'] or 'none stated'}"
    return line


def plan(phase: str) -> list[tuple[int, float]]:
    primary = [(0, PRIMARY_TEMPERATURE)]
    repeats = [(n, CONSISTENCY_TEMPERATURE) for n in range(1, CONSISTENCY_RUNS + 1)]
    return {"primary": primary, "consistency": repeats, "all": primary + repeats}[phase]


def run(agents: dict, questions: list, llm, phase: str, layer_version: int, results: Path = RESULTS,
        verbose: bool = False) -> tuple[int, int]:
    """Returns (finished, total). Stops cleanly when a daily limit is reached."""
    results.parent.mkdir(parents=True, exist_ok=True)
    finished = done_records(results)
    tasks = [(run_no, temp, q, name) for run_no, temp in plan(phase) for q in questions for name in agents]
    model = llm.config["model"]
    complete = 0
    for run_no, temperature, question, name in tasks:
        key = f"{model}|v{layer_version}|run{run_no}|{question['id']}|{name}"
        if key in finished:
            complete += 1
            if verbose:  # replay a stored answer, for demos
                print(f"[stored] {describe(finished[key], verbose)}")
            continue
        try:
            response = agents[name].answer(question["question"], llm, temperature=temperature, sample=f"run{run_no}")
        except BudgetExhausted as limit:
            print(f"\nStopped: {limit}\nRe-run the same command later to continue.")
            break
        except Exception as error:
            print(f"\nStopped on {question['id']} agent {name}: {type(error).__name__}: {error}")
            break
        record = {"key": key, "model": model, "layer_version": layer_version, "run": run_no, "temperature": temperature,
                  "agent": name, "id": question["id"], "group": question["group"], "response": response,
                  "score": score(question, response), "ts": int(time.time())}
        with results.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, default=str) + "\n")
        complete += 1
        print(f"[{complete}/{len(tasks)}] {describe(record, verbose)}")
    return complete, len(tasks)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--phase", choices=["primary", "consistency", "all"], default="primary")
    parser.add_argument("--agents", default="A,B,C")
    parser.add_argument("--ids", help="comma-separated question ids")
    args = parser.parse_args()

    llm = LLM()
    if not llm.config["api_key"]:
        print("LLM_API_KEY is empty. Copy .env.example to .env and add your key.")
        return 1
    layer = SemanticLayer()
    names = [n.strip().upper() for n in args.agents.split(",")]
    agents = {n: SemanticAgent(layer) if n == "C" else SqlAgent(n) for n in names}
    questions = load_questions(args.ids.split(",") if args.ids else None)
    complete, total = run(agents, questions, llm, args.phase, layer.catalog["layer_version"],
                          verbose=bool(args.ids))
    requests, tokens = llm.usage_since(86400)
    print(f"\n{complete} of {total} done. Last 24 hours: {requests} requests, {tokens:,} tokens.")
    return 0 if complete == total else 2


if __name__ == "__main__":
    sys.exit(main())
