"""Deterministic academic dataset and order-line analysis."""

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REGIONS = ("Miền Bắc", "Miền Trung", "Miền Nam", "Tây Nguyên")
PRODUCTS = ("Home", "Office", "Personal", "Tech")
STEPS = ("Chuẩn hóa", "Bỏ bản ghi trùng", "Xử lý giá trị thiếu", "Xử lý dữ liệu bất hợp lệ")
REQUIRED = ("order_id", "date", "region", "category", "units", "price", "unit_cost", "returned")


def generate_orders(size=12_000, seed=417, inject=True):
    """Create order lines and known quality issues for the cleaning exercise."""
    rng = np.random.default_rng(seed)
    category = rng.integers(0, len(PRODUCTS), size)
    day = rng.integers(0, 731, size)
    dates = pd.Timestamp("2024-01-01") + pd.to_timedelta(day, unit="D")
    price = np.round(np.take([245_000, 310_000, 165_000, 455_000], category) * rng.uniform(.93, 1.07, size), -3)
    units = np.clip(rng.poisson((2.4 + day / 900) * (1 + .22 * (np.asarray(dates.month) >= 10))) + 1, 1, 18)
    orders = pd.DataFrame({
        "order_id": [f"NV-{i:05d}" for i in range(size)],
        "date": dates.strftime("%Y-%m-%d"),
        "region": rng.choice(REGIONS, size, p=[.31, .17, .41, .11]),
        "category": np.take(PRODUCTS, category),
        "units": units,
        "price": price,
        "unit_cost": np.round(price * rng.uniform(.39, .64, size), -3),
        "returned": (rng.random(size) < .055).astype(int) * units,
    })
    if not inject:
        return orders
    defects = rng.permutation(size)
    orders.loc[defects[:135], "category"] = orders.loc[defects[:135], "category"].str.upper() + " "
    orders.loc[defects[135:185], "unit_cost"] = np.nan
    orders.loc[defects[185:215], "price"] = np.nan
    orders.loc[defects[215:235], "date"] = "2024-02-31"
    orders.loc[defects[235:258], "units"] = -2
    return pd.concat([orders, orders.iloc[defects[258:330]]], ignore_index=True)


def read_orders(path=ROOT / "data" / "orders.csv"):
    """Read the bundled fixture into a fresh DataFrame."""
    orders = pd.read_csv(path)
    if tuple(orders.columns) != REQUIRED or orders.empty:
        raise ValueError("Bộ dữ liệu không đúng schema.")
    return orders


def clean_step(orders, step):
    """Return a new DataFrame after a single cleaning operation."""
    orders = orders.copy(deep=True)
    if step == STEPS[0]:
        orders["date"] = pd.to_datetime(orders["date"], format="%Y-%m-%d", errors="coerce")
        orders["category"] = orders["category"].astype("string").str.strip().str.title()
        orders["region"] = orders["region"].astype("string").str.strip()
        for field in ("units", "price", "unit_cost", "returned"):
            orders[field] = pd.to_numeric(orders[field], errors="coerce")
    elif step == STEPS[1]:
        orders = orders.drop_duplicates("order_id", keep="first")
    elif step == STEPS[2]:
        for field in ("price", "unit_cost"):
            median_by_category = orders.groupby("category")[field].transform("median")
            orders[field] = orders[field].fillna(median_by_category)
        orders = orders.dropna(subset=REQUIRED)
    elif step == STEPS[3]:
        valid = (
            orders["region"].isin(REGIONS) & orders["category"].isin(PRODUCTS)
            & (orders["units"] > 0) & orders["returned"].between(0, orders["units"])
            & (orders["price"] > 0) & (orders["unit_cost"] > 0)
        )
        orders = orders.loc[valid]
    else:
        raise ValueError("Bước làm sạch không hợp lệ.")
    return orders.reset_index(drop=True)


def clean_orders(orders):
    """Apply the documented steps in sequence."""
    for step in STEPS:
        orders = clean_step(orders, step)
    return orders


def audit_orders(orders):
    """Count remaining quality issues, including pre-normalization dates."""
    date = pd.to_datetime(orders["date"], format="%Y-%m-%d", errors="coerce")
    return {
        "Dòng dữ liệu": len(orders),
        "Mã đơn trùng": int(orders["order_id"].duplicated().sum()),
        "Ô thiếu / sai ngày": int(orders.drop(columns="date").isna().sum().sum() + date.isna().sum()),
        "Dòng sai quy tắc": int((
            ~orders["category"].isin(PRODUCTS) | ~orders["region"].isin(REGIONS)
            | (orders["units"] <= 0) | (orders["returned"] < 0)
            | (orders["returned"] > orders["units"]) | (orders["price"] <= 0)
            | (orders["unit_cost"] <= 0)
        ).sum()),
    }


def summarize_orders(orders, region="Tất cả", category="Tất cả", year="Tất cả"):
    """Filter order lines and calculate net sales and gross profit."""
    selected = orders
    if region != "Tất cả":
        selected = selected.loc[selected["region"].eq(region)]
    if category != "Tất cả":
        selected = selected.loc[selected["category"].eq(category)]
    if year != "Tất cả":
        selected = selected.loc[selected["date"].dt.year.eq(year)]
    kept = selected["units"] - selected["returned"]
    return selected.assign(
        month=selected["date"].dt.to_period("M").dt.to_timestamp(),
        net_sales=kept * selected["price"],
        gross_profit=kept * (selected["price"] - selected["unit_cost"]),
    )
