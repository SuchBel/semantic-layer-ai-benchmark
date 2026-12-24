"""Load the raw Olist CSVs into DuckDB (schema `raw`). Safe to re-run: every table is replaced."""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "warehouse" / "olist.duckdb"

# table name -> (CSV file, column types that must not be inferred)
TABLES = {
    "orders": ("olist_orders_dataset.csv", {}),
    "order_items": ("olist_order_items_dataset.csv", {}),
    "order_payments": ("olist_order_payments_dataset.csv", {}),
    "order_reviews": ("olist_order_reviews_dataset.csv", {}),
    # Zip prefixes are codes, not numbers: keep leading zeros.
    "customers": ("olist_customers_dataset.csv", {"customer_zip_code_prefix": "VARCHAR"}),
    "sellers": ("olist_sellers_dataset.csv", {"seller_zip_code_prefix": "VARCHAR"}),
    "products": ("olist_products_dataset.csv", {}),
    "category_translation": ("product_category_name_translation.csv", {}),
    "geolocation": ("olist_geolocation_dataset.csv", {"geolocation_zip_code_prefix": "VARCHAR"}),
}


def load(raw_dir: Path = RAW_DIR, db_path: Path = DB_PATH) -> dict[str, int]:
    missing = [f for f, _ in TABLES.values() if not (raw_dir / f).exists()]
    if missing:
        raise FileNotFoundError(f"Missing in {raw_dir}: {', '.join(missing)}. See README for download steps.")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    counts = {}
    with duckdb.connect(str(db_path)) as con:
        con.execute("begin")
        con.execute("create schema if not exists raw")
        for table, (file, types) in TABLES.items():
            path = (raw_dir / file).as_posix().replace("'", "''")
            options = "header=true, sample_size=-1"
            if types:
                options += ", types={" + ", ".join(f"'{c}': '{t}'" for c, t in types.items()) + "}"
            con.execute(f"create or replace table raw.{table} as select * from read_csv('{path}', {options})")
            counts[table] = con.execute(f"select count(*) from raw.{table}").fetchall()[0][0]
        con.execute("commit")
    return counts


if __name__ == "__main__":
    for name, rows in load().items():
        print(f"raw.{name:<22} {rows:>10,} rows")
    print(f"Warehouse: {DB_PATH.relative_to(ROOT)}")
