"""Load the generated CSV files into PostgreSQL.

Run from the project folder:  python -m pipeline.ingest
- stores, products, promotions -> their tables (small, loaded with pandas)
- sales.csv -> sales_staging (300k rows, loaded with PostgreSQL COPY = fast)
Every run starts from empty tables, so it is safe to run again.
"""
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from db.database import engine

DATA = Path(__file__).resolve().parent.parent / "data" / "generated"
SALES_COLUMNS = ["sale_date", "store_id", "product_id", "daypart", "quantity", "revenue_eur"]


def read_csv(name: str, date_cols: list[str]) -> pd.DataFrame:
    """Read a CSV and turn its date columns from text into real dates."""
    df = pd.read_csv(DATA / name)
    for col in date_cols:
        df[col] = pd.to_datetime(df[col]).dt.date
    return df


def reset_tables() -> None:
    """Empty all data tables (children first, because of the foreign keys)."""
    with engine.begin() as conn:
        conn.execute(text(
            "TRUNCATE sales, sales_quarantine, sales_staging, promotions, products, stores, dq_runs "
            "RESTART IDENTITY"
        ))


def load_dimensions() -> None:
    stores = read_csv("stores.csv", ["opened_on"])
    products = read_csv("products.csv", ["launched_on", "discontinued_on"])
    promotions = read_csv("promotions.csv", ["start_date", "end_date"])
    products["discontinued_on"] = products["discontinued_on"].where(products["discontinued_on"].notna(), None)

    with engine.begin() as conn:  # one transaction: all three load, or none
        stores.to_sql("stores", conn, if_exists="append", index=False)
        products.to_sql("products", conn, if_exists="append", index=False)
        promotions.to_sql("promotions", conn, if_exists="append", index=False)
    print(f"stores: {len(stores)}, products: {len(products)}, promotions: {len(promotions)}")


def load_sales_staging() -> None:
    """Stream sales.csv straight into PostgreSQL with COPY."""
    copy_sql = f"COPY sales_staging ({', '.join(SALES_COLUMNS)}) FROM STDIN WITH (FORMAT csv, HEADER true)"
    raw = engine.raw_connection()  # COPY needs the driver's own connection
    try:
        with raw.cursor() as cur, open(DATA / "sales.csv", encoding="utf-8") as f:
            with cur.copy(copy_sql) as copy:
                while chunk := f.read(1024 * 1024):  # 1 MB at a time
                    copy.write(chunk)
        raw.commit()
    finally:
        raw.close()

    with engine.connect() as conn:
        rows = conn.execute(text("SELECT COUNT(*) FROM sales_staging")).scalar_one()
    print(f"sales_staging: {rows:,} rows")


def main() -> None:
    reset_tables()
    load_dimensions()
    load_sales_staging()


if __name__ == "__main__":
    main()
