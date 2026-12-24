import duckdb
import pytest

from sql_guard import UnsafeSQL, check_sql, run_sql


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "g.duckdb"
    with duckdb.connect(str(path)) as con:
        con.execute("create table t as select range as n from range(1000)")
    return path


@pytest.mark.parametrize("sql", [
    "select 1", "  -- note\n SELECT count(*) from t", "with x as (select 1) select * from x", "(select 1) union (select 2)",
])
def test_select_is_allowed(sql):
    assert check_sql(sql) == sql


@pytest.mark.parametrize("sql", [
    "", "delete from t", "drop table t", "update t set n = 1", "insert into t values (1)", "create table u as select 1",
    "select 1; drop table t", "select 1; select 2", "with x as (select 1) insert into t select * from x",
    "copy t to 'out.csv'", "attach 'x.db'", "set threads = 1", "pragma show_tables", "describe t", "show tables",
    "export database 'x'", "install httpfs", "load httpfs", "call pragma_version()",
])
def test_everything_else_is_blocked(sql):
    with pytest.raises(UnsafeSQL):
        check_sql(sql)


@pytest.mark.parametrize("sql", [
    "select * from read_csv('{file}')", "select * from read_text('{file}')", "select * from '{file}'",
    "select * from glob('{folder}/*')",
])
def test_queries_cannot_read_files(db, tmp_path, sql):
    secret = tmp_path / "secret.csv"
    secret.write_text("key\nhunter2\n")
    with pytest.raises(duckdb.Error):
        run_sql(sql.format(file=secret.as_posix(), folder=tmp_path.as_posix()), db)


def test_environment_variables_are_not_readable(db, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "hunter2")
    try:
        _, rows, _ = run_sql("select getenv('LLM_API_KEY')", db)
    except duckdb.Error:
        return
    assert "hunter2" not in str(rows)


def test_row_limit(db):
    _, rows, truncated = run_sql("select n from t", db)
    assert len(rows) == 200 and truncated


def test_timeout_interrupts_a_runaway_query(db):
    with pytest.raises(duckdb.Error):
        run_sql("select count(*) from range(100000000) a, range(100000000) b where a.range * b.range = 7", db, timeout=0.5)
