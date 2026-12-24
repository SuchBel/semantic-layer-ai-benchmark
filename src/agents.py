"""Three agents. Each returns {answer, definition_used, assumptions, confidence, declined, ...}.

The model never types the number: the harness takes it from the executed query, the same way for all three.
"""
import json

from agent_db import SCHEMAS, agent_db, describe_schema
from answers import clean_meta, extract_json, parse_number
from semantic_layer import SemanticError
from sql_guard import UnsafeSQL, run_sql

RETRIES = 1  # one chance to fix a failed query, for every agent

SHARED = """You answer business questions about Olist, a Brazilian e-commerce marketplace (data 2016-2018, money in BRL).
If a business term is ambiguous, pick the most sensible definition, answer, and name it in definition_used.
If the data cannot answer the question, decline. Never estimate or use outside knowledge.
definition_used: one sentence saying exactly what you measured (basis, filters, order statuses).
assumptions: list of assumptions you made (may be empty). confidence: high, medium or low."""

SQL_INSTRUCTIONS = """Write one DuckDB SELECT that returns exactly one row with one numeric column holding the answer.
Percentages are 0-100. Reply with only this JSON:
{"sql": "...", "declined": false, "definition_used": "...", "assumptions": [], "confidence": "high"}
To decline, set "sql" to null and "declined" to true.

Tables:
"""


class Trace:
    """Adds up calls, tokens and latency for one question."""

    def __init__(self, llm, temperature: float, sample: str):
        self.llm, self.temperature, self.sample = llm, temperature, sample
        self.stats = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "latency_s": 0.0}

    def chat(self, messages, tools=None):
        reply = self.llm.chat(messages, tools=tools, temperature=self.temperature, sample=self.sample)
        self.stats["calls"] += 1
        self.stats["prompt_tokens"] += reply["usage"]["prompt"]
        self.stats["completion_tokens"] += reply["usage"]["completion"]
        self.stats["latency_s"] = round(self.stats["latency_s"] + reply["latency_s"], 3)
        return reply


def _response(trace, meta=None, answer=None, declined=False, query=None, error=None):
    return {"answer": answer, **clean_meta(meta or {}), "declined": declined, "query": query, "error": error, **trace.stats}


def _single_number(rows) -> float:
    if len(rows) != 1:
        raise ValueError(f"The query must return exactly one row, got {len(rows)}.")
    numbers = [n for n in (parse_number(v) for v in rows[0] if not isinstance(v, str)) if n is not None]
    if len(numbers) != 1:
        raise ValueError("The query must return exactly one numeric value.")
    return numbers[0]


class SqlAgent:
    """A: raw tables. B: cleaned marts."""

    def __init__(self, name: str):
        self.name = name
        self.db = agent_db(name)
        self.system = SHARED + "\n\n" + SQL_INSTRUCTIONS + describe_schema(self.db, SCHEMAS[name])

    def answer(self, question: str, llm, temperature=0.0, sample="0") -> dict:
        trace = Trace(llm, temperature, sample)
        messages = [{"role": "system", "content": self.system}, {"role": "user", "content": question}]
        sql = error = data = None
        for _ in range(RETRIES + 1):
            reply = trace.chat(messages)
            data = extract_json(reply["content"])
            if data is None:
                error = "Reply was not JSON."
            elif data.get("declined") or not data.get("sql"):
                return _response(trace, data, declined=True)
            else:
                sql = data["sql"]
                try:
                    _, rows, _ = run_sql(sql, self.db)
                    return _response(trace, data, answer=_single_number(rows), query=sql)
                except (UnsafeSQL, ValueError) as exception:
                    error = str(exception)
                except Exception as exception:  # database errors go back to the model
                    error = f"{type(exception).__name__}: {exception}"
            messages += [{"role": "assistant", "content": reply["content"]},
                         {"role": "user", "content": f"That failed: {error[:400]}\nReply with corrected JSON."}]
        return _response(trace, data, query=sql, error=error)


def _tool(name, description, properties, required):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required}}}


META = {"definition_used": {"type": "string"}, "assumptions": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]}}

TOOLS = [
    _tool("list_metrics", "List metrics with definitions and synonyms.", {}, []),
    _tool("describe_metric", "Details and allowed dimensions of one metric.", {"name": {"type": "string"}}, ["name"]),
    _tool("query_metric", "Run a certified metric. Its result is your final answer.", {
        "metric": {"type": "string"},
        "dimensions": {"type": "array", "items": {"type": "string"}, "description": "Only to split the result."},
        "filters": {"type": "array", "items": {"type": "object", "properties": {
            "dimension": {"type": "string"}, "op": {"type": "string", "enum": ["=", "!=", "in", ">=", "<="]},
            "value": {}}, "required": ["dimension", "op", "value"]}},
        "grain": {"type": "string", "enum": ["month", "quarter", "year"]},
        "pick": {"type": "string", "enum": ["single", "max", "min"],
                 "description": "Which row is the answer: the only one, the largest or the smallest."},
        **META}, ["metric", "definition_used", "confidence"]),
    _tool("decline", "Decline, or ask for clarification, when the metrics cannot answer.", {
        "kind": {"type": "string", "enum": ["decline", "ask_clarification"]}, "reason": {"type": "string"}, **META}, ["kind", "reason"]),
]


class SemanticAgent:
    """C: may only call the semantic layer tools. No SQL."""

    name = "C"

    def __init__(self, layer):
        self.layer = layer
        catalog = "\n".join(f"- {m['name']}: {m['definition']} Also called: {', '.join(m['synonyms'])}. "
                            f"Dimensions: {', '.join(layer.catalog['metrics'][m['name']]['dimensions'])}."
                            for m in layer.list_metrics())
        defaults = "; ".join(f"{term} = {d.get('metric') or d['dimension']}"
                             for term, d in layer.catalog["certified_defaults"].items())
        self.system = (SHARED + "\n\nAnswer only through the tools; you cannot write SQL. Call query_metric once you know "
                       "the metric.\nFilter dates with dimension month (YYYY-MM), year (YYYY) or date (YYYY-MM-DD). "
                       "Category names are English snake_case; states are two letters.\n\n"
                       f"Metrics:\n{catalog}\nCertified defaults: {defaults}.")

    def answer(self, question: str, llm, temperature=0.0, sample="0") -> dict:
        trace = Trace(llm, temperature, sample)
        messages = [{"role": "system", "content": self.system}, {"role": "user", "content": question}]
        failures, error, meta = 0, None, {}
        for _ in range(5):
            reply = trace.chat(messages, tools=TOOLS)
            if not reply["tool_calls"]:
                error = "Replied without calling a tool."
                messages += [{"role": "assistant", "content": reply["content"] or "..."},
                             {"role": "user", "content": "Use query_metric or decline."}]
                failures += 1
            else:
                call = reply["tool_calls"][0]
                try:
                    args = json.loads(call["arguments"] or "{}")
                    if call["name"] == "decline":
                        return _response(trace, args, declined=True, query={"tool": "decline", **args})
                    if call["name"] == "query_metric":
                        meta = args
                        answer = self._run(args)
                        return _response(trace, args, answer=answer, query={"tool": "query_metric", **args})
                    if call["name"] == "list_metrics":
                        output = self.layer.list_metrics()
                    elif call["name"] == "describe_metric":
                        output = self.layer.describe_metric(args.get("name", ""))
                    else:
                        raise SemanticError(f"Unknown tool {call['name']!r}")
                except (SemanticError, ValueError, TypeError, KeyError) as exception:
                    error = str(exception)
                    output = {"error": error[:400]}
                    failures += 1
                messages += [
                    {"role": "assistant", "content": None, "tool_calls": [{"id": call["id"], "type": "function",
                        "function": {"name": call["name"], "arguments": call["arguments"]}}]},
                    {"role": "tool", "tool_call_id": call["id"], "content": json.dumps(output, default=str)}]
            if failures > RETRIES:
                break
        return _response(trace, meta, error=error or "No final answer.")

    def _run(self, args: dict) -> float:
        result = self.layer.query_metric(args.get("metric", ""), args.get("dimensions") or [],
                                         args.get("filters") or [], args.get("grain"))
        values = [r[result["metric"]] for r in result["rows"] if r[result["metric"]] is not None]
        if not values:
            raise SemanticError("The query returned no data.")
        pick = args.get("pick") or "single"
        if pick == "max":
            return max(values)
        if pick == "min":
            return min(values)
        if len(values) != 1:
            raise SemanticError(f"Got {len(values)} rows. Remove dimensions/grain, or set pick to max or min.")
        return values[0]
