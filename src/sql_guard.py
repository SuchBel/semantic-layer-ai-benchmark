"""Run model-written SQL safely: one SELECT, read-only, no file or network access, row limit, timeout."""
import re
import threading
from pathlib import Path

import duckdb

MAX_ROWS = 200
TIMEOUT_SECONDS = 30
LEADING_COMMENTS = re.compile(r"^(\s|--[^\n]*\n|/\*.*?\*/)*", re.S)


class UnsafeSQL(ValueError):
    pass


def check_sql(sql: str) -> str:
    """Return the statement if it is a single SELECT; raise UnsafeSQL otherwise."""
    if not isinstance(sql, str) or not sql.strip():
        raise UnsafeSQL("No SQL given.")
    try:
        statements = duckdb.extract_statements(sql)
    except duckdb.Error as error:
        raise UnsafeSQL(f"SQL could not be parsed: {error}") from error
    if len(statements) != 1:
        raise UnsafeSQL("Exactly one statement is allowed.")
    body = LEADING_COMMENTS.sub("", sql, count=1).lstrip("( \n\t").lower()
    if statements[0].type != duckdb.StatementType.SELECT or not re.match(r"(select|with)\b", body):
        raise UnsafeSQL("Only SELECT queries are allowed.")
    return sql


def run_sql(sql: str, db_path: Path, max_rows: int = MAX_ROWS, timeout: float = TIMEOUT_SECONDS):
    """Return (column names, rows, truncated)."""
    check_sql(sql)
    con = duckdb.connect(str(db_path), read_only=True, config={"enable_external_access": False})
    try:
        con.execute("set lock_configuration = true")
        timer = threading.Timer(timeout, con.interrupt)
        timer.start()
        try:
            cursor = con.execute(sql)
            columns = [c[0] for c in cursor.description]
            rows = cursor.fetchmany(max_rows + 1)
        finally:
            timer.cancel()
    finally:
        con.close()
    return columns, rows[:max_rows], len(rows) > max_rows
