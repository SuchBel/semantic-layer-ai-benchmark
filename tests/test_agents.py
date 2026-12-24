"""Agents and harness end to end with a scripted model. Needs the built warehouse."""
import json

import pytest

from agents import SemanticAgent, SqlAgent
from run_benchmark import load_questions, run
from semantic_layer import DB_PATH, DBT_DIR, SemanticLayer

pytestmark = pytest.mark.skipif(
    not (DB_PATH.exists() and (DBT_DIR / "target" / "semantic_manifest.json").exists()),
    reason="run the loader and dbt build first",
)


class Scripted:
    """Stands in for the LLM and replays fixed replies."""

    config = {"model": "fake"}

    def __init__(self, *replies):
        self.replies = list(replies)
        self.seen = []

    def chat(self, messages, tools=None, temperature=0.0, sample="0"):
        self.seen.append(list(messages))
        reply = self.replies.pop(0)
        return {"content": "", "tool_calls": [], "usage": {"prompt": 1, "completion": 1}, "latency_s": 0.0, **reply}


def text(**data):
    return {"content": json.dumps(data)}


def tool(name, **args):
    return {"tool_calls": [{"id": "c1", "name": name, "arguments": json.dumps(args)}]}


def test_raw_and_marts_agents_see_only_their_own_tables():
    a, b = SqlAgent("A"), SqlAgent("B")
    assert "raw.orders(" in a.system and "marts." not in a.system
    assert "marts.fct_orders(" in b.system and "raw." not in b.system
    reply = a.answer("q", Scripted(text(sql="select count(*) from marts.fct_orders"), text(sql=None, declined=True)))
    assert reply["declined"]


def test_sql_agent_takes_the_number_from_the_query_and_can_retry():
    llm = Scripted(text(sql="select nope"), text(sql="select count(*) from raw.orders", confidence="high"))
    reply = SqlAgent("A").answer("How many orders?", llm)
    assert reply["answer"] == 99441 and reply["calls"] == 2 and reply["error"] is None


def test_sql_agent_gives_up_on_unsafe_sql():
    llm = Scripted(text(sql="drop table raw.orders"), text(sql="delete from raw.orders"))
    reply = SqlAgent("A").answer("q", llm)
    assert reply["answer"] is None and not reply["declined"] and "SELECT" in reply["error"]


def test_semantic_agent_query_pick_and_decline():
    agent = SemanticAgent(SemanticLayer())
    reply = agent.answer("q", Scripted(tool("query_metric", metric="order_count", definition_used="d", confidence="high")))
    assert reply["answer"] == 98207 and reply["calls"] == 1
    reply = agent.answer("q", Scripted(tool("query_metric", metric="revenue_net", dimensions=["category"], pick="max")))
    assert reply["answer"] > 1_000_000
    assert agent.answer("q", Scripted(tool("decline", kind="decline", reason="no data")))["declined"]


def test_semantic_agent_recovers_from_one_bad_call():
    llm = Scripted(tool("query_metric", metric="profit"), tool("query_metric", metric="order_count"))
    reply = SemanticAgent(SemanticLayer()).answer("q", llm)
    assert reply["answer"] == 98207 and "Unknown metric" in llm.seen[1][-1]["content"]


def test_harness_is_resumable(tmp_path):
    questions = load_questions(["U01", "C05"])
    agents = {"C": SemanticAgent(SemanticLayer())}
    results = tmp_path / "runs.jsonl"
    llm = Scripted(tool("decline", kind="decline", reason="x"), tool("decline", kind="decline", reason="x"))
    assert run(agents, questions, llm, "primary", 1, results) == (2, 2)
    assert run(agents, questions, Scripted(), "primary", 1, results) == (2, 2)
    assert len(results.read_text().splitlines()) == 2
