"""Give each SQL agent its own database holding only the tables it may see."""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = ROOT / "warehouse" / "olist.duckdb"
SCHEMAS = {"A": "raw", "B": "marts"}


def agent_db(agent: str, warehouse: Path = WAREHOUSE, rebuild: bool = False) -> Path:
    path = warehouse.parent / f"agent_{agent.lower()}.duckdb"
    if path.exists() and not rebuild and path.stat().st_mtime >= warehouse.stat().st_mtime:
        return path
    schema = SCHEMAS[agent]
    path.unlink(missing_ok=True)
    with duckdb.connect(str(path)) as con:
        con.execute(f"attach '{warehouse.as_posix()}' as source (read_only)")
        con.execute(f"create schema {schema}")
        tables = con.execute("select table_name from information_schema.tables "
                             f"where table_catalog = 'source' and table_schema = '{schema}' order by 1").fetchall()
        for (table,) in tables:
            con.execute(f"create table {schema}.{table} as select * from source.{schema}.{table}")
        con.execute("detach source")
    return path


def describe_schema(path: Path, schema: str, sample_rows: int = 2) -> str:
    """Compact schema text: columns with types, then a few truncated sample rows."""
    lines = []
    with duckdb.connect(str(path), read_only=True) as con:
        tables = con.execute("select table_name from information_schema.tables "
                             f"where table_schema = '{schema}' order by 1").fetchall()
        for (table,) in tables:
            columns = con.execute(f"describe {schema}.{table}").fetchall()
            lines.append(f"{schema}.{table}({', '.join(f'{c[0]} {c[1]}' for c in columns)})")
            for row in con.execute(f"select * from {schema}.{table} order by all limit {sample_rows}").fetchall():
                lines.append("  e.g. " + " | ".join(str(v)[:12] for v in row))
    return "\n".join(lines)
