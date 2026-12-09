"""Check the staged sales, quarantine bad rows, move clean rows into `sales`.

Run from the project folder:  python -m pipeline.validate
Each staged row gets ONE reason: the first check it fails, in this order:
  1. duplicate_row            same date + store + product + daypart seen before
  2. unknown_store_or_product store_id / product_id not in the dimension tables
  3. invalid_daypart          not one of the 5 dayparts
  4. non_positive_quantity    quantity missing, zero or negative
  5. outside_menu_dates       sold before launch or after discontinuation
  6. wrong_revenue            revenue != quantity x price x (1 - promo discount)
Rows with no reason are clean. A 7th check, missing_store_days, looks for days
on which a store has no rows at all (nothing to quarantine, but it is logged).
"""
import uuid

from sqlalchemy import text

from db.database import engine
from db.models import DAYPART_SQL

CHECKS = [
    "duplicate_row", "unknown_store_or_product", "invalid_daypart",
    "non_positive_quantity", "outside_menu_dates", "wrong_revenue",
]

# One row per staged sale, with the reason it fails (NULL = clean)
CHECKED_ROWS = f"""
CREATE TEMP TABLE checked ON COMMIT DROP AS
WITH enriched AS (
    SELECT st.*,
           p.product_id IS NULL OR s.store_id IS NULL AS unknown_key,
           p.price_eur, p.launched_on, p.discontinued_on,
           COALESCE(pr.discount_pct, 0) AS discount_pct,
           ROW_NUMBER() OVER (
               PARTITION BY st.sale_date, st.store_id, st.product_id, st.daypart
               ORDER BY st.row_id
           ) AS copy_no
    FROM sales_staging st
    LEFT JOIN products p ON p.product_id = st.product_id
    LEFT JOIN stores s ON s.store_id = st.store_id
    LEFT JOIN promotions pr
           ON pr.product_id = st.product_id
          AND st.sale_date BETWEEN pr.start_date AND pr.end_date
)
SELECT row_id, sale_date, store_id, product_id, daypart, quantity, revenue_eur,
       CASE
           WHEN copy_no > 1 THEN 'duplicate_row'
           WHEN unknown_key THEN 'unknown_store_or_product'
           WHEN daypart IS NULL OR daypart NOT IN ({DAYPART_SQL}) THEN 'invalid_daypart'
           WHEN quantity IS NULL OR quantity <= 0 THEN 'non_positive_quantity'
           WHEN sale_date < launched_on
             OR (discontinued_on IS NOT NULL AND sale_date > discontinued_on) THEN 'outside_menu_dates'
           WHEN revenue_eur IS NULL
             OR ABS(revenue_eur - quantity * price_eur * (1 - discount_pct / 100)) > 0.01
                THEN 'wrong_revenue'
       END AS reason
FROM enriched
"""

# Every day each store should have sales: from its opening day (or the first day in the data) to the last day
EXPECTED_STORE_DAYS = """
WITH bounds AS (SELECT MIN(sale_date) AS first_day, MAX(sale_date) AS last_day FROM sales_staging)
SELECT s.store_id, d::date AS day
FROM stores s
CROSS JOIN bounds b
CROSS JOIN generate_series(GREATEST(b.first_day, s.opened_on), b.last_day, interval '1 day') AS d
"""

# ...and the ones among them that have no rows at all
MISSING_STORE_DAYS = f"""
SELECT e.store_id, e.day
FROM ({EXPECTED_STORE_DAYS}) AS e
WHERE NOT EXISTS (
    SELECT 1 FROM sales_staging st WHERE st.store_id = e.store_id AND st.sale_date = e.day
)
ORDER BY e.store_id, e.day
"""

LOG_CHECK = text("""
INSERT INTO dq_runs (run_id, check_name, rows_checked, rows_failed, status)
VALUES (:run_id, :check_name, :rows_checked, :rows_failed, :status)
""")


def main() -> None:
    run_id = str(uuid.uuid4())  # groups the 7 log rows of this run

    with engine.begin() as conn:  # one transaction: everything below succeeds, or nothing changes
        conn.execute(text("TRUNCATE sales, sales_quarantine RESTART IDENTITY"))
        conn.execute(text(CHECKED_ROWS))

        total = conn.execute(text("SELECT COUNT(*) FROM checked")).scalar_one()
        failed = dict(conn.execute(text(
            "SELECT reason, COUNT(*) FROM checked WHERE reason IS NOT NULL GROUP BY reason"
        )).all())

        conn.execute(text("""
            INSERT INTO sales_quarantine
                   (row_id, sale_date, store_id, product_id, daypart, quantity, revenue_eur, reason)
            SELECT row_id, sale_date, store_id, product_id, daypart, quantity, revenue_eur, reason
            FROM checked WHERE reason IS NOT NULL
        """))
        conn.execute(text("""
            INSERT INTO sales (sale_date, store_id, product_id, daypart, quantity, revenue_eur)
            SELECT sale_date, store_id, product_id, daypart, quantity, revenue_eur
            FROM checked WHERE reason IS NULL
        """))

        missing = conn.execute(text(MISSING_STORE_DAYS)).all()
        expected_days = conn.execute(text(f"SELECT COUNT(*) FROM ({EXPECTED_STORE_DAYS}) AS e")).scalar_one()

        for check in CHECKS:
            n = failed.get(check, 0)
            conn.execute(LOG_CHECK, dict(run_id=run_id, check_name=check, rows_checked=total,
                                         rows_failed=n, status="fail" if n else "pass"))
        conn.execute(LOG_CHECK, dict(run_id=run_id, check_name="missing_store_days",
                                     rows_checked=expected_days, rows_failed=len(missing),
                                     status="fail" if missing else "pass"))

    # ---------- report ----------
    clean = total - sum(failed.values())
    print(f"Validation run {run_id[:8]}: {total:,} staged rows checked")
    for check in CHECKS:
        n = failed.get(check, 0)
        print(f"  {'FAIL' if n else 'pass'}  {check:<26} {n:>5} rows quarantined")
    print(f"  {'FAIL' if missing else 'pass'}  {'missing_store_days':<26} {len(missing):>5} store-days",
          [f"store {s} on {d}" for s, d in missing])
    print(f"Clean rows moved to sales: {clean:,}")


if __name__ == "__main__":
    main()
