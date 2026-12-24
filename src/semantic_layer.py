"""Governed access to metrics: MetricFlow compiles the SQL, we run it read-only.

Callers choose a metric, dimensions and filters. They never write SQL.
"""
import os
import re
import threading
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = ROOT / "dbt"
DB_PATH = ROOT / "warehouse" / "olist.duckdb"
CATALOG_PATH = ROOT / "semantic" / "catalog.yml"

MAX_ROWS = 200
TIMEOUT_SECONDS = 30
TIME_GRAINS = ("month", "quarter", "year")
COUNT_UNITS = ("orders", "items", "customers")
# Filter values are placed inside SQL strings, so only plain characters are accepted.
SAFE_VALUE = re.compile(r"^[A-Za-z0-9_ .\-]{1,64}$")
DATE_FORMATS = {
    "date": re.compile(r"^\d{4}-\d{2}-\d{2}$"),
    "month": re.compile(r"^\d{4}-(0[1-9]|1[0-2])$"),
    "year": re.compile(r"^\d{4}$"),
}


class SemanticError(ValueError):
    """A request the semantic layer cannot serve. The message is safe to show to an agent."""


def _date_bounds(kind: str, value: str) -> tuple[str, str]:
    """First day of the period and first day after it."""
    from datetime import date, timedelta

    if not isinstance(value, str) or not DATE_FORMATS[kind].match(value):
        raise SemanticError(f"Bad {kind} value: {value!r}")
    try:
        if kind == "year":
            start, end = date(int(value), 1, 1), date(int(value) + 1, 1, 1)
        elif kind == "month":
            year, month = map(int, value.split("-"))
            start = date(year, month, 1)
            end = date(year + month // 12, month % 12 + 1, 1)
        else:
            start = date.fromisoformat(value)
            end = start + timedelta(days=1)
    except ValueError as error:
        raise SemanticError(f"Bad {kind} value: {value!r}") from error
    return start.isoformat(), end.isoformat()


def _label(dimension: str, value) -> str | None:
    """Readable group labels: 2018-03, 2018-Q1, 2018."""
    if value is None:
        return None
    if dimension == "month":
        return value.strftime("%Y-%m")
    if dimension == "quarter":
        return f"{value.year}-Q{(value.month - 1) // 3 + 1}"
    if dimension == "year":
        return str(value.year)
    return str(value)


def _release_warehouse() -> None:
    """Close the connection dbt opened, so queries can run on a read-only one."""
    from dbt.adapters.duckdb.connections import DuckDBConnectionManager

    DuckDBConnectionManager.close_all_connections()


class SemanticLayer:
    def __init__(self, db_path: Path = DB_PATH, catalog_path: Path = CATALOG_PATH, dbt_dir: Path = DBT_DIR):
        self.catalog = yaml.safe_load(catalog_path.read_text(encoding="utf-8"))
        self.db_path = db_path
        self.dbt_dir = dbt_dir
        self._engine = None

    # ---- catalog ----
    def list_metrics(self) -> list[dict]:
        return [{"name": name, "definition": m["definition"], "synonyms": m["synonyms"]}
                for name, m in self.catalog["metrics"].items()]

    def describe_metric(self, name: str) -> dict:
        metric = self._metric(name)
        certified = [term for term, d in self.catalog["certified_defaults"].items() if d.get("metric") == name]
        return {"name": name, **metric, "certified_default_for": certified}

    def _metric(self, name: str) -> dict:
        if name not in self.catalog["metrics"]:
            raise SemanticError(f"Unknown metric {name!r}. Available: {', '.join(self.catalog['metrics'])}")
        return self.catalog["metrics"][name]

    # ---- request building ----
    def _group_name(self, metric: str, dimension: str) -> str:
        allowed = self._metric(metric)["dimensions"]
        if dimension not in allowed:
            raise SemanticError(f"{metric} cannot be split or filtered by {dimension!r}. Allowed: {', '.join(allowed)}")
        return self.catalog["dimensions"][dimension]

    def build_where(self, metric: str, filters: list[dict]) -> list[str]:
        """Turn structured filters into MetricFlow where clauses, validating every part."""
        self._metric(metric)
        clauses = []
        time = "{{ TimeDimension('metric_time', 'day') }}"
        for item in filters:
            if not isinstance(item, dict) or set(item) != {"dimension", "op", "value"}:
                raise SemanticError("Each filter needs exactly: dimension, op, value")
            dimension, op, value = item["dimension"], item["op"], item["value"]
            if op not in ("=", "!=", "in", ">=", "<="):
                raise SemanticError(f"Unsupported operator {op!r}")
            if dimension in DATE_FORMATS:
                if op not in ("=", ">=", "<="):
                    raise SemanticError(f"{dimension} filters support =, >= and <=")
                start, end = _date_bounds(dimension, value)
                if op in ("=", ">="):
                    clauses.append(f"{time} >= '{start}'")
                if op in ("=", "<="):
                    clauses.append(f"{time} < '{end}'")
                continue
            ref = "{{ Dimension('%s') }}" % self._group_name(metric, dimension)
            values = value if op == "in" else [value]
            if not isinstance(values, list) or not values:
                raise SemanticError("'in' needs a non-empty list; other operators need one value")
            if not all(isinstance(v, str) and SAFE_VALUE.match(v) for v in values):
                raise SemanticError(f"Unsafe or non-text filter value: {value!r}")
            if op == "in":
                clauses.append(f"{ref} in ({', '.join(repr(v) for v in values)})")
            elif op in ("=", "!="):
                clauses.append(f"{ref} {op} '{values[0]}'")
            else:
                raise SemanticError(f"{op} is only supported on date, month and year")
        return clauses

    # ---- execution ----
    @property
    def engine(self):
        if self._engine is None:
            os.environ["OLIST_DB_PATH"] = self.db_path.as_posix()
            os.environ.setdefault("DO_NOT_TRACK", "1")
            from dbt_metricflow.cli.cli_configuration import CLIConfiguration

            config = CLIConfiguration()
            config.setup(dbt_profiles_path=self.dbt_dir, dbt_project_path=self.dbt_dir, configure_file_logging=False)
            self._engine = config.mf
        return self._engine

    def compile(self, metric: str, dimensions=(), filters=(), grain: str | None = None) -> tuple[str, list[str]]:
        """Return (SQL, output dimension names) without running anything."""
        from metricflow.engine.metricflow_engine import MetricFlowQueryRequest

        self._metric(metric)
        names = list(dimensions)
        if grain:
            if grain not in TIME_GRAINS:
                raise SemanticError(f"grain must be one of {', '.join(TIME_GRAINS)}")
            if grain not in names:
                names.insert(0, grain)
        group_by = [self._group_name(metric, name) for name in names]
        where = self.build_where(metric, list(filters))
        request = MetricFlowQueryRequest.create(
            metric_names=[metric],
            group_by_names=group_by or None,
            where_constraints=where or None,
        )
        sql = self.engine.explain(request).sql_statement.without_descriptions.sql
        _release_warehouse()
        return sql, names

    def query_metric(self, metric: str, dimensions=(), filters=(), grain: str | None = None) -> dict:
        sql, names = self.compile(metric, dimensions, filters, grain)
        info = self._metric(metric)
        with duckdb.connect(str(self.db_path), read_only=True) as con:
            timer = threading.Timer(TIMEOUT_SECONDS, con.interrupt)
            timer.start()
            try:
                cursor = con.execute(sql)
                columns = [c[0] for c in cursor.description]
                fetched = cursor.fetchall()
            finally:
                timer.cancel()

        order = [self.catalog["dimensions"][n] for n in names]
        index = [next(i for i, c in enumerate(columns) if c == g or c.startswith(g)) for g in order]
        value_at = columns.index(metric)
        rows = []
        for record in fetched:
            row = {n: _label(n, record[i]) for n, i in zip(names, index)}
            value = record[value_at]
            if value is None:
                row[metric] = None
            elif info["unit"] in COUNT_UNITS:
                row[metric] = int(value)
            else:
                row[metric] = round(float(value), 4)
            rows.append(row)
        time_names = [n for n in names if n in TIME_GRAINS]
        if time_names:
            rows.sort(key=lambda r: tuple(str(r[n]) for n in names))
        else:
            rows.sort(key=lambda r: (r[metric] is None, -(r[metric] or 0)))

        low, high = info["valid_range"]
        outside = [r for r in rows if r[metric] is not None and not low <= r[metric] <= high]
        return {
            "metric": metric,
            "version": info["version"],
            "definition": info["definition"],
            "unit": info["unit"],
            "rows": rows[:MAX_ROWS],
            "total_rows": len(rows),
            "truncated": len(rows) > MAX_ROWS,
            "warnings": [f"{len(outside)} value(s) outside the valid range {info['valid_range']}"] if outside else [],
        }
