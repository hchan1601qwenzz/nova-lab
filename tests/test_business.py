from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from time import monotonic

import numpy as np
import pandas as pd
import pytest

from nova_lab.data import (
    ROOT,
    STEPS,
    audit_orders,
    clean_orders,
    clean_step,
    read_orders,
    summarize_orders,
)
from nova_lab.model import Scenario, economics, risk_metrics, simulate, validate_run
from nova_lab.runtime import AdmissionError, SimulationGate, check_request


def test_data_validation_progress_and_copy():
    raw = read_orders()
    before = raw.copy(deep=True)
    assert audit_orders(raw) == {"Dòng dữ liệu": 12_072, "Mã đơn trùng": 72, "Ô thiếu / sai ngày": 100, "Dòng sai quy tắc": 158}
    work = raw
    sizes = [12_072, 12_000, 11_980, 11_957]
    for step, size in zip(STEPS, sizes, strict=True):
        work = clean_step(work, step)
        assert len(work) == size
    assert audit_orders(work) == {"Dòng dữ liệu": 11_957, "Mã đơn trùng": 0, "Ô thiếu / sai ngày": 0, "Dòng sai quy tắc": 0}
    pd.testing.assert_frame_equal(before, raw)
    pd.testing.assert_frame_equal(work, clean_orders(raw))
    sample = read_orders(ROOT / "data/sample_orders.csv")
    assert 200 <= len(sample) <= 300
    assert sample["order_id"].duplicated().any()


def test_financial_formula_with_inventory_and_returns():
    scenario = Scenario(price=250_000, competitor_price=250_000, market_demand=1_000, capacity=800,
                        unit_cost=100_000, logistics=10_000, marketing=30_000_000, return_rate=.1, opex=50_000_000)
    assert economics(scenario) == {
        "demand": 1_000, "shipped": 800, "kept": 720, "revenue": 180_000_000,
        "cost_goods": 72_000_000, "logistics": 8_000_000, "profit": 20_000_000,
    }
    assert economics(replace(scenario, capacity=0))["profit"] == -80_000_000
    assert economics(replace(scenario, price=280_000))["demand"] < economics(scenario)["demand"]
    assert economics(replace(scenario, competitor_price=280_000))["demand"] > economics(scenario)["demand"]


def test_dashboard_filters_and_financials():
    df = summarize_orders(clean_orders(read_orders()), "Miền Nam", "Tech", 2025)
    assert len(df) > 0
    assert df["region"].eq("Miền Nam").all() and df["category"].eq("Tech").all()
    assert df["date"].dt.year.eq(2025).all()
    assert df["net_sales"].sum() == ((df["units"] - df["returned"]) * df["price"]).sum()
    assert df["gross_profit"].sum() == ((df["units"] - df["returned"]) * (df["price"] - df["unit_cost"])).sum()


def test_simulation_seed_and_bounds():
    base = Scenario()
    profit = simulate(base, 100_000, 42)
    np.testing.assert_array_equal(profit, simulate(base, 100_000, 42))
    np.testing.assert_array_equal(profit[:5_001], simulate(base, 5_001, 42))
    assert not np.array_equal(profit[:5000], simulate(base, 5000, 43))
    assert len(profit) == 100_000 and not profit.flags.writeable
    result = risk_metrics(profit)
    assert result["p05"] <= result["p50"] <= result["p95"]
    assert result["loss_rate"] == (profit < 0).sum() / len(profit)


@pytest.mark.parametrize("draws, seed", [(0, 42), (100_001, 42), (100., 42), (100, -1), (100, 2**32), (100, True)])
def test_simulation_rejects_invalid_input(draws, seed):
    with pytest.raises(ValueError):
        validate_run(draws, seed)


@pytest.mark.parametrize("kwargs", [{"price": 0}, {"price": "250000"}, {"return_rate": float("nan")},
                                   {"return_rate": -1}, {"capacity": True}, {"elasticity": float("inf")}])
def test_scenario_validation(kwargs):
    with pytest.raises(ValueError):
        Scenario(**kwargs)


def test_backend_admission_and_timeouts(monkeypatch):
    with pytest.raises(ValueError):
        check_request("Visitor Mode", 100_000, 42)
    with pytest.raises(AdmissionError):
        check_request("Visitor Mode", 5_000, 42, last_run=monotonic())
    with pytest.raises(TimeoutError):
        simulate(Scenario(), 5_000, deadline=monotonic() - 1)
    monkeypatch.setenv("NOVA_SIM_WORKERS", "1")
    monkeypatch.setenv("NOVA_QUEUE_SIZE", "0")
    monkeypatch.setenv("NOVA_RSS_LIMIT_MB", "4096")
    gate = SimulationGate()

    def enter():
        with gate.slot() as deadline:
            return deadline

    with ThreadPoolExecutor(max_workers=1) as pool:
        with gate.slot():
            with pytest.raises(AdmissionError, match="Hàng đợi"):
                pool.submit(enter).result(timeout=1)
        assert pool.submit(enter).result(timeout=1) > monotonic()
