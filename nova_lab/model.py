"""Validated monthly unit economics and reproducible Monte Carlo simulation."""

from dataclasses import dataclass
from math import isfinite
from numbers import Real
from time import monotonic

import numpy as np

REFERENCE_PRICE = 250_000
REFERENCE_MARKETING = 30_000_000
COMPETITOR_ELASTICITY = .35
MAX_DRAWS = 100_000
BATCH_SIZE = 4_096

# Backend ranges are also used by the app's typed controls.
RANGES = {
    "price": (25_000, 1_500_000), "elasticity": (-4.0, 0.0),
    "marketing": (0, 400_000_000), "market_demand": (0, 40_000),
    "competitor_price": (25_000, 1_500_000), "unit_cost": (0, 1_000_000),
    "logistics": (0, 300_000), "return_rate": (0.0, .65),
    "opex": (0, 1_000_000_000), "capacity": (0, 60_000),
}


@dataclass(frozen=True)
class Scenario:
    price: float = 250_000
    elasticity: float = -1.4
    marketing: float = 30_000_000
    market_demand: float = 3_200
    competitor_price: float = 260_000
    unit_cost: float = 112_000
    logistics: float = 18_000
    return_rate: float = .06
    opex: float = 185_000_000
    capacity: float = 4_200

    def __post_init__(self):
        for field, (minimum, maximum) in RANGES.items():
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value):
                raise ValueError(f"{field} phải là số hữu hạn.")
            if not minimum <= value <= maximum:
                raise ValueError(f"{field} phải nằm trong [{minimum}, {maximum}].")


def economics(scenario, demand=None, unit_cost=None, return_rate=None):
    """Calculate expected units and VND cash flows with scalar or array inputs."""
    demand = scenario.market_demand if demand is None else demand
    unit_cost = scenario.unit_cost if unit_cost is None else unit_cost
    return_rate = scenario.return_rate if return_rate is None else return_rate
    price_factor = (scenario.price / REFERENCE_PRICE) ** scenario.elasticity
    competitor_factor = (scenario.competitor_price / REFERENCE_PRICE) ** COMPETITOR_ELASTICITY
    marketing_factor = .75 + .25 * np.sqrt(scenario.marketing / REFERENCE_MARKETING)
    requested = demand * price_factor * competitor_factor * marketing_factor
    shipped = np.minimum(requested, scenario.capacity)
    kept = shipped * (1 - return_rate)
    revenue = kept * scenario.price
    cost_goods = kept * unit_cost
    cost_logistics = shipped * scenario.logistics
    profit = revenue - cost_goods - cost_logistics - scenario.marketing - scenario.opex
    return {
        "demand": requested, "shipped": shipped, "kept": kept, "revenue": revenue,
        "cost_goods": cost_goods, "logistics": cost_logistics, "profit": profit,
    }


def validate_run(n, seed):
    if type(n) is not int or not 100 <= n <= MAX_DRAWS:
        raise ValueError(f"Số lượt phải là số nguyên từ 100 đến {MAX_DRAWS:,}.")
    if type(seed) is not int or not 0 <= seed <= 2**32 - 1:
        raise ValueError("Seed phải là số nguyên từ 0 đến 2³² − 1.")


def simulate(scenario, n=5_000, seed=42, deadline=None):
    """Run bounded NumPy batches from independent random variables per draw."""
    validate_run(n, seed)
    rng = np.random.default_rng(seed)
    profit = np.empty(n, dtype=np.float64)
    for start in range(0, n, BATCH_SIZE):
        if deadline is not None and monotonic() >= deadline:
            raise TimeoutError("Mô phỏng đã vượt quá thời gian cho phép.")
        stop = min(start + BATCH_SIZE, n)
        shocks = rng.standard_normal((stop - start, 3))
        demand = scenario.market_demand * np.clip(1 + .18 * shocks[:, 0], 0, 2)
        unit_cost = scenario.unit_cost * np.clip(1 + .08 * shocks[:, 1], 0, 2)
        returns = np.clip(scenario.return_rate + .025 * shocks[:, 2], 0, .85)
        profit[start:stop] = economics(scenario, demand, unit_cost, returns)["profit"]
    if deadline is not None and monotonic() >= deadline:
        raise TimeoutError("Mô phỏng đã vượt quá thời gian cho phép.")
    profit.flags.writeable = False
    return profit


def risk_metrics(profit):
    """Summarize one simulation in VND and estimate the frequency of losses."""
    p05, p50, p95 = np.quantile(profit, (.05, .50, .95))
    return {
        "mean": float(profit.mean()), "p05": float(p05), "p50": float(p50),
        "p95": float(p95), "loss_rate": float(np.mean(profit < 0)),
    }
