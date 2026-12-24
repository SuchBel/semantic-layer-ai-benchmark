import duckdb
import pytest

from load_raw import TABLES, load


@pytest.fixture
def raw_dir(tmp_path):
    for table, (file, types) in TABLES.items():
        column = next(iter(types), "id")
        (tmp_path / file).write_text(f'"{column}","n"\n"01037",1\n', encoding="utf-8")
    return tmp_path


def test_load_is_idempotent(raw_dir, tmp_path):
    db = tmp_path / "w.duckdb"
    assert load(raw_dir, db) == load(raw_dir, db) == {t: 1 for t in TABLES}


def test_zip_prefix_keeps_leading_zero(raw_dir, tmp_path):
    db = tmp_path / "w.duckdb"
    load(raw_dir, db)
    with duckdb.connect(str(db), read_only=True) as con:
        assert con.execute("select customer_zip_code_prefix from raw.customers").fetchone()[0] == "01037"


def test_missing_file_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError):
        load(tmp_path, tmp_path / "w.duckdb")
