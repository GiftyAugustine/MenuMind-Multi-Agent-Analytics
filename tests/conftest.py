"""Shared test setup: run the whole Milestone 1 pipeline once against the local database."""
import pandas as pd
import pytest
from sqlalchemy import text

from db.database import engine
from generator import generate
from pipeline import ingest, validate


def database_is_up() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def pipeline_run():
    """Generate -> ingest -> validate once for all tests; return the answer key."""
    if not database_is_up():
        pytest.skip("PostgreSQL is not running (start it with: docker compose up -d)")
    generate.main()
    ingest.main()
    validate.main()
    return pd.read_csv(generate.OUT / "planted_errors.csv")


@pytest.fixture
def query(pipeline_run):
    """Small helper: run SQL and return the single value."""
    def run(sql: str, **params):
        with engine.connect() as conn:
            return conn.execute(text(sql), params).scalar_one()
    return run
