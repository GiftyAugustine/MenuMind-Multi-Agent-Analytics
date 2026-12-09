"""Prove that the validation catches exactly the errors the generator planted."""
import pytest

from pipeline import ingest, validate

# planted error type (generator)  ->  quarantine reason (validation)
REASON_FOR = {
    "duplicate_row": "duplicate_row",
    "negative_quantity": "non_positive_quantity",
    "outside_menu_dates": "outside_menu_dates",
    "wrong_revenue": "wrong_revenue",
}


@pytest.mark.parametrize("error_type", REASON_FOR)
def test_each_planted_error_is_quarantined(pipeline_run, query, error_type):
    planted = int((pipeline_run.error_type == error_type).sum())
    caught = query("SELECT COUNT(*) FROM sales_quarantine WHERE reason = :r", r=REASON_FOR[error_type])
    assert planted > 0
    assert caught == planted


def test_missing_store_days_are_logged(pipeline_run, query):
    planted = int((pipeline_run.error_type == "missing_day").sum())
    logged = query("""
        SELECT rows_failed FROM dq_runs
        WHERE check_name = 'missing_store_days' ORDER BY id DESC LIMIT 1
    """)
    assert logged == planted


def test_no_row_is_lost(query):
    staged = query("SELECT COUNT(*) FROM sales_staging")
    clean = query("SELECT COUNT(*) FROM sales")
    quarantined = query("SELECT COUNT(*) FROM sales_quarantine")
    assert staged == clean + quarantined


def test_clean_sales_have_consistent_revenue(query):
    bad = query("""
        SELECT COUNT(*)
        FROM sales s
        JOIN products p USING (product_id)
        LEFT JOIN promotions pr
               ON pr.product_id = s.product_id AND s.sale_date BETWEEN pr.start_date AND pr.end_date
        WHERE ABS(s.revenue_eur - s.quantity * p.price_eur * (1 - COALESCE(pr.discount_pct, 0) / 100)) > 0.01
    """)
    assert bad == 0


def test_pipeline_can_run_twice(query):
    before = query("SELECT COUNT(*) FROM sales")
    ingest.main()
    validate.main()
    assert query("SELECT COUNT(*) FROM sales") == before
