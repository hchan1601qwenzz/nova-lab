"""Normalize, clean and analyze imported NOVA Retail order lines."""

from dataclasses import replace

import numpy as np
import pandas as pd

from nova_lab.data import PRODUCTS, REGIONS, REQUIRED, STEPS, summarize_orders
from nova_lab.model import RANGES, Scenario, economics

EXTRA = ("branch", "segment", "channel", "discount", "logistics_cost")
NUMERIC = ("units", "price", "unit_cost", "returned", "discount", "logistics_cost")
MONEY_FIELDS = ("price", "unit_cost", "logistics_cost")
TEXT_FIELDS = ("order_id", "region", "category", "branch", "segment", "channel")
LIMITS = {"units": 500, "price": 2_000_000, "unit_cost": 1_500_000, "logistics_cost": 300_000}


def normalize_retail(raw):
    """Parse documented date and number formats and standardize text labels."""
    orders = raw.copy()
    dates = orders["date"].astype("string").str.strip()
    vietnamese = dates.str.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", na=False)
    dates = dates.mask(vietnamese, dates.str.replace(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", r"\3-\2-\1", regex=True))
    dates = dates.str.replace(r"T00:00:00$", "", regex=True).str.replace(r" 00:00:00$", "", regex=True)
    orders["date"] = pd.to_datetime(dates, format="%Y-%m-%d", errors="coerce")
    for field in TEXT_FIELDS:
        if field in orders:
            text = orders[field].astype("string").str.strip()
            if field == "category":
                text = text.str.title()
            elif field == "region":
                text = text.str.casefold().map({item.casefold(): item for item in REGIONS}).fillna(text)
            orders[field] = text.replace("", pd.NA)
    for field in NUMERIC:
        if field not in orders:
            continue
        text = orders[field].astype("string").str.strip()
        if field in MONEY_FIELDS:
            text = text.str.replace(r"(?i)\s*(?:VND|VNĐ|₫|đ)$", "", regex=True).str.strip()
        grouped = text.str.fullmatch(r"[+-]?\d{1,3}(?:[ ,.]\d{3})+", na=False)
        if field != "discount":
            text = text.mask(grouped, text.str.replace(r"[ ,.]", "", regex=True))
        percents = text.str.endswith("%", na=False) if field == "discount" else None
        if percents is not None:
            text = text.str.rstrip("%").str.replace(",", ".", regex=False)
        values = pd.to_numeric(text, errors="coerce").replace([np.inf, -np.inf], np.nan).astype("float64")
        orders[field] = values.mask(percents, values / 100) if percents is not None else values
    return orders


def invalid_retail(orders):
    """Return the row-level business-rule violations after parsing."""
    bad = (
        ~orders["region"].isin(REGIONS) | ~orders["category"].isin(PRODUCTS)
        | ~orders["date"].dt.year.between(2000, 2100)
        | ~orders["returned"].between(0, orders["units"])
        | orders["returned"].mod(1).ne(0) | orders["units"].mod(1).ne(0)
    )
    for field, ceiling in LIMITS.items():
        if field in orders:
            floor = 0 if field == "logistics_cost" else 1
            bad |= ~orders[field].between(floor, ceiling)
    if "discount" in orders:
        bad |= ~orders["discount"].between(0, .8)
    return bad


def profile_retail(orders, normalized=False):
    """Count defects and retain masks for the first affected rows."""
    parsed = orders if normalized else normalize_retail(orders)
    changed = pd.Series(False, index=orders.index)
    type_errors = {}
    if not normalized:
        for field in ("date", *NUMERIC, *TEXT_FIELDS):
            if field not in orders:
                continue
            source = orders[field].astype("string").str.strip()
            available = source.notna() & source.ne("").fillna(False)
            cast_failed = available & parsed[field].isna()
            if field in ("date", *NUMERIC):
                type_errors[field] = int(cast_failed.sum())
            if field in TEXT_FIELDS:
                revised = orders[field].astype("string").ne(parsed[field].astype("string")).fillna(False)
            elif field == "date":
                revised = source.ne(parsed[field].dt.strftime("%Y-%m-%d")).fillna(False)
            else:
                revised = pd.to_numeric(source, errors="coerce").astype("float64").ne(parsed[field])
            changed |= (available & parsed[field].notna() & revised).fillna(False)
    needed = [name for name in (*REQUIRED, "discount", "logistics_cost") if name in parsed]
    missing = parsed[needed].isna().any(axis=1)
    duplicates = parsed["order_id"].notna() & parsed["order_id"].duplicated()
    invalid = invalid_retail(parsed) & ~missing
    affected = changed | missing | duplicates | invalid
    return {
        "Dòng dữ liệu": len(orders),
        "Định dạng cần chuẩn hóa": int(changed.sum()),
        "Mã đơn trùng": int(duplicates.sum()),
        "Dòng thiếu / sai kiểu": int(missing.sum()),
        "Dòng sai quy tắc": int(invalid.sum()),
        "Dòng có vấn đề": int(affected.sum()),
    }, type_errors, affected


def clean_retail_step(orders, step):
    """Run one ordered cleaning step without mutating its input."""
    if step == STEPS[0]:
        return normalize_retail(orders)
    if step == STEPS[1]:
        duplicate = orders["order_id"].notna() & orders["order_id"].duplicated()
        return orders.loc[~duplicate].copy()
    if step == STEPS[2]:
        data = orders.copy()
        for field in ("price", "unit_cost"):
            healthy = data[field].between(1, LIMITS[field])
            median = data[field].where(healthy).groupby(data["category"]).transform("median")
            data[field] = data[field].fillna(median)
        for field in ("discount", "logistics_cost"):
            if field in data:
                data[field] = data[field].fillna(0)
        return data.dropna(subset=REQUIRED)
    if step == STEPS[3]:
        return orders.loc[~invalid_retail(orders)].copy()
    raise ValueError("Bước làm sạch không hợp lệ.")


def retail_sales(orders, *filters):
    """Preserve the list price and calculate sales using price after discount."""
    effective = orders["price"] * (1 - orders.get("discount", 0))
    sales = summarize_orders(orders.assign(price=effective), *filters)
    return sales.rename(columns={"price": "effective_price"}).assign(price=orders.loc[sales.index, "price"])


def retail_baseline(orders):
    """Calibrate a monthly reference from the latest three observed months."""
    months = orders["date"].dt.to_period("M")
    recent = orders.loc[months.isin(sorted(months.unique())[-3:])]
    period = recent["date"].dt.to_period("M")
    shipped = float(recent["units"].sum())
    kept = recent["units"] - recent["returned"]
    weights = kept if kept.sum() else recent["units"]
    observed_price = (recent["price"] * (1 - recent.get("discount", 0)) * weights).sum() / weights.sum()
    monthly = recent.groupby(period)["units"].sum()
    derived = {
        "price": observed_price,
        "unit_cost": (recent["unit_cost"] * weights).sum() / weights.sum(),
        "return_rate": recent["returned"].sum() / shipped,
        "logistics": (recent.get("logistics_cost", 0) * recent["units"]).sum() / shipped,
        "capacity": monthly.max() * 1.15,
        "competitor_price": observed_price,
    }
    bounded = {}
    capped = []
    for field, value in derived.items():
        low, high = RANGES[field]
        if not low <= value <= high:
            capped.append(field)
        limited = max(low, min(high, float(value)))
        bounded[field] = round(limited, 4) if field == "return_rate" else round(limited)
    reference = Scenario(**bounded, marketing=0, opex=0)
    multiplier = economics(reference, demand=1)["demand"]
    calibrated = float(monthly.mean() / multiplier)
    ceiling = RANGES["market_demand"][1]
    if calibrated > ceiling:
        capped.append("market_demand")
    baseline = replace(reference, market_demand=round(min(calibrated, ceiling)))
    return baseline, tuple(map(str, sorted(period.unique()))), tuple(capped)
