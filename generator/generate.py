"""Generate 2 years of synthetic sales for a fictional burger chain.

Run from the project folder:  python -m generator.generate
Writes CSV files to data/generated/ (ignored by Git).
"""
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
START, END = "2024-01-01", "2025-12-31"
OUT = Path(__file__).resolve().parent.parent / "data" / "generated"

rng = np.random.default_rng(SEED)  # fixed seed = same data on every run

# ---------- 1. Stores (size = how busy the store is) ----------
STORES = pd.DataFrame([
    (1, "Munich Central Station", "Munich", "2019-05-01", 1.4),
    (2, "Berlin Alexanderplatz", "Berlin", "2018-03-15", 1.3),
    (3, "Hamburg Altona", "Hamburg", "2020-09-01", 1.0),
    (4, "Cologne Ehrenfeld", "Cologne", "2021-06-01", 0.9),
    (5, "Passau Old Town", "Passau", "2022-04-01", 0.6),
], columns=["store_id", "name", "city", "opened_on", "size"])

# ---------- 2. Products (popularity = average units per store per day) ----------
P = [  # id, name, category, price, launched, discontinued, popularity
    (1, "Classic Burger", "burger", 5.49, "2018-01-01", None, 60),
    (2, "Double Cheeseburger", "burger", 6.99, "2018-01-01", None, 45),
    (3, "Crispy Chicken Burger", "burger", 6.49, "2018-01-01", None, 40),
    (4, "Veggie Burger", "burger", 5.99, "2020-01-01", None, 20),
    (5, "Spicy Bean Burger", "burger", 5.79, "2021-03-01", "2024-09-30", 12),
    (6, "Halloumi Burger", "burger", 6.79, "2025-04-01", None, 18),
    (7, "BBQ Bacon Burger", "burger", 7.49, "2019-06-01", None, 25),
    (8, "Fries", "side", 2.99, "2018-01-01", None, 90),
    (9, "Sweet Potato Fries", "side", 3.49, "2022-02-01", "2025-03-31", 22),
    (10, "Onion Rings", "side", 3.29, "2018-01-01", None, 25),
    (11, "Chicken Nuggets (9)", "side", 4.49, "2018-01-01", None, 35),
    (12, "Side Salad", "side", 3.19, "2019-01-01", None, 10),
    (13, "Cola", "drink", 2.49, "2018-01-01", None, 80),
    (14, "Lemonade", "drink", 2.49, "2018-01-01", None, 30),
    (15, "Iced Tea", "drink", 2.69, "2020-05-01", None, 22),
    (16, "Mango Shake", "drink", 3.99, "2023-05-01", "2025-08-31", 15),
    (17, "Coffee", "drink", 2.19, "2018-01-01", None, 25),
    (18, "Chocolate Sundae", "dessert", 2.99, "2018-01-01", None, 18),
    (19, "Apple Pie", "dessert", 2.49, "2018-01-01", None, 14),
    (20, "Cookie", "dessert", 1.49, "2021-01-01", None, 20),
]
PRODUCTS = pd.DataFrame(P, columns=["product_id", "name", "category", "price_eur",
                                    "launched_on", "discontinued_on", "popularity"])

# ---------- 3. Promotions (two weeks, 20-30 % off) ----------
PROMOTIONS = pd.DataFrame([
    (1, 2, "2024-02-05", "2024-02-18", 25),
    (2, 13, "2024-06-10", "2024-06-23", 20),
    (3, 4, "2024-09-02", "2024-09-15", 30),
    (4, 11, "2024-11-11", "2024-11-24", 20),
    (5, 1, "2025-01-13", "2025-01-26", 25),
    (6, 6, "2025-04-07", "2025-04-20", 30),
    (7, 15, "2025-07-07", "2025-07-20", 20),
    (8, 7, "2025-10-06", "2025-10-19", 25),
], columns=["promo_id", "product_id", "start_date", "end_date", "discount_pct"])

# ---------- 4. Demand patterns ----------
DAYPART_SHARE = {"breakfast": 0.07, "lunch": 0.35, "afternoon": 0.15, "dinner": 0.33, "late": 0.10}
WEEKDAY_FACTOR = [0.85, 0.90, 0.95, 1.00, 1.20, 1.30, 1.05]  # Monday ... Sunday
PROMO_UPLIFT = 1.4  # a promoted product sells 40 % more


def build_sales() -> pd.DataFrame:
    """Every combination of date x store x product x daypart, then a random quantity."""
    dates = pd.date_range(START, END, freq="D")
    grid = pd.MultiIndex.from_product(
        [dates, STORES.store_id, PRODUCTS.product_id, list(DAYPART_SHARE)],
        names=["sale_date", "store_id", "product_id", "daypart"],
    ).to_frame(index=False)

    grid = grid.merge(STORES[["store_id", "size"]], on="store_id")
    grid = grid.merge(PRODUCTS[["product_id", "category", "price_eur", "launched_on",
                                "discontinued_on", "popularity"]], on="product_id")

    # keep only days on which the product was on the menu
    launched = pd.to_datetime(grid.launched_on)
    ended = pd.to_datetime(grid.discontinued_on)
    on_menu = (grid.sale_date >= launched) & (ended.isna() | (grid.sale_date <= ended))
    grid = grid[on_menu].copy()

    # seasonality: drinks and desserts peak in July, everything else almost flat
    day_of_year = grid.sale_date.dt.day_of_year
    summer = np.cos(2 * np.pi * (day_of_year - 196) / 365)  # +1 in mid-July, -1 in January
    strength = np.where(grid.category.isin(["drink", "dessert"]), 0.35, 0.05)
    season = 1 + strength * summer

    trend = 1 + 0.05 * (grid.sale_date - pd.Timestamp(START)).dt.days / 365  # +5 % a year
    weekday = np.array(WEEKDAY_FACTOR)[grid.sale_date.dt.day_of_week]
    daypart = grid.daypart.map(DAYPART_SHARE)

    # promotions: uplift and discount on the promoted product during its dates
    grid["discount_pct"] = 0.0
    for p in PROMOTIONS.itertuples():
        active = (grid.product_id == p.product_id) & grid.sale_date.between(p.start_date, p.end_date)
        grid.loc[active, "discount_pct"] = p.discount_pct
    promo = np.where(grid.discount_pct > 0, PROMO_UPLIFT, 1.0)

    expected = grid.popularity * grid["size"] * daypart * weekday * season * trend * promo
    grid["quantity"] = rng.poisson(expected)  # random whole numbers around the expected value
    grid = grid[grid.quantity > 0]  # no sale = no row

    unit_price = grid.price_eur * (1 - grid.discount_pct / 100)
    grid["revenue_eur"] = (grid.quantity * unit_price).round(2)
    grid["sale_date"] = grid.sale_date.dt.date
    cols = ["sale_date", "store_id", "product_id", "daypart", "quantity", "revenue_eur"]
    return grid[cols].reset_index(drop=True)


def plant_errors(sales: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Break a few rows on purpose so the validation step has something real to catch."""
    log = []

    # (a) missing days: delete every row of 3 store-days
    for store_id, day in [(2, "2024-03-12"), (4, "2024-08-27"), (5, "2025-02-03")]:
        day = pd.Timestamp(day).date()
        sales = sales[~((sales.store_id == store_id) & (sales.sale_date == day))]
        log.append(("missing_day", store_id, day, None))

    picks = rng.choice(sales.index, size=95, replace=False)
    neg, dup, rev = picks[:20], picks[20:50], picks[50:75]

    # (b) negative quantities
    sales.loc[neg, "quantity"] = -sales.loc[neg, "quantity"]
    log += [("negative_quantity", None, None, int(i)) for i in neg]

    # (c) wrong revenue: price typed 10x too high
    sales.loc[rev, "revenue_eur"] = (sales.loc[rev, "revenue_eur"] * 10).round(2)
    log += [("wrong_revenue", None, None, int(i)) for i in rev]

    # (d) sales of a discontinued product after its end date (Spicy Bean Burger, ended 2024-09-30)
    ghost = sales[sales.product_id == 1].sample(15, random_state=SEED).copy()
    ghost["product_id"] = 5
    ghost = ghost[pd.to_datetime(ghost.sale_date) > "2024-09-30"]
    log += [("outside_menu_dates", None, None, None)] * len(ghost)

    # (e) duplicate rows
    sales = pd.concat([sales, sales.loc[dup], ghost], ignore_index=True)
    log += [("duplicate_row", None, None, None)] * len(dup)

    sales = sales.sample(frac=1, random_state=SEED).reset_index(drop=True)  # shuffle row order
    errors = pd.DataFrame(log, columns=["error_type", "store_id", "sale_date", "row_index"])
    return sales, errors


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sales, errors = plant_errors(build_sales())

    STORES.drop(columns="size").to_csv(OUT / "stores.csv", index=False)
    PRODUCTS.drop(columns="popularity").to_csv(OUT / "products.csv", index=False)
    PROMOTIONS.to_csv(OUT / "promotions.csv", index=False)
    sales.to_csv(OUT / "sales.csv", index=False)
    errors.to_csv(OUT / "planted_errors.csv", index=False)

    print(f"sales rows: {len(sales):,}  |  revenue: {sales.revenue_eur.sum():,.0f} EUR")
    print("planted errors:", errors.error_type.value_counts().to_dict())
    print(f"files written to {OUT}")


if __name__ == "__main__":
    main()
