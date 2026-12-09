"""Database tables for MenuMind, defined with SQLAlchemy 2.0."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Numeric,
    String, Text, UniqueConstraint, func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

DAYPARTS = ("breakfast", "lunch", "afternoon", "dinner", "late")
DAYPART_SQL = ", ".join(f"'{d}'" for d in DAYPARTS)


class Base(DeclarativeBase):
    pass


# ---------- Dimension tables: the "who / what" ----------
class Store(Base):
    __tablename__ = "stores"

    store_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    city: Mapped[str] = mapped_column(String(50))
    opened_on: Mapped[date] = mapped_column(Date)


class Product(Base):
    __tablename__ = "products"

    product_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    category: Mapped[str] = mapped_column(String(20))
    price_eur: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    launched_on: Mapped[date] = mapped_column(Date)
    discontinued_on: Mapped[date | None] = mapped_column(Date)

    __table_args__ = (
        CheckConstraint("price_eur > 0", name="ck_products_price_positive"),
        CheckConstraint(
            "category IN ('burger', 'side', 'drink', 'dessert')",
            name="ck_products_category",
        ),
        CheckConstraint(
            "discontinued_on IS NULL OR discontinued_on > launched_on",
            name="ck_products_dates",
        ),
    )


class Promotion(Base):
    __tablename__ = "promotions"

    promo_id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.product_id"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))

    __table_args__ = (
        CheckConstraint("discount_pct > 0 AND discount_pct < 100", name="ck_promo_discount"),
        CheckConstraint("end_date >= start_date", name="ck_promo_dates"),
    )


# ---------- Staging: raw data lands here first, no rules ----------
class SalesStaging(Base):
    __tablename__ = "sales_staging"

    row_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sale_date: Mapped[date | None] = mapped_column(Date)
    store_id: Mapped[int | None]
    product_id: Mapped[int | None]
    daypart: Mapped[str | None] = mapped_column(String(20))
    quantity: Mapped[int | None]
    revenue_eur: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    loaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# ---------- Fact table: clean sales only, strict rules ----------
class Sales(Base):
    __tablename__ = "sales"

    sale_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sale_date: Mapped[date] = mapped_column(Date)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.store_id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.product_id"))
    daypart: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[int]
    revenue_eur: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    __table_args__ = (
        UniqueConstraint("sale_date", "store_id", "product_id", "daypart", name="uq_sales_grain"),
        CheckConstraint("quantity > 0", name="ck_sales_quantity_positive"),
        CheckConstraint("revenue_eur >= 0", name="ck_sales_revenue"),
        CheckConstraint(f"daypart IN ({DAYPART_SQL})", name="ck_sales_daypart"),
    )


# ---------- Quarantine: rows that failed a check, with the reason ----------
class SalesQuarantine(Base):
    __tablename__ = "sales_quarantine"

    row_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sale_date: Mapped[date | None] = mapped_column(Date)
    store_id: Mapped[int | None]
    product_id: Mapped[int | None]
    daypart: Mapped[str | None] = mapped_column(String(20))
    quantity: Mapped[int | None]
    revenue_eur: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    reason: Mapped[str] = mapped_column(Text)
    quarantined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# ---------- Data-quality log: one row per check per run ----------
class DQRun(Base):
    __tablename__ = "dq_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36))
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    check_name: Mapped[str] = mapped_column(String(50))
    rows_checked: Mapped[int]
    rows_failed: Mapped[int]
    status: Mapped[str] = mapped_column(String(10))

    __table_args__ = (
        CheckConstraint("status IN ('pass', 'fail')", name="ck_dq_status"),
    )
