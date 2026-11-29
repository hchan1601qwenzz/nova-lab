"""Calculate and draw offline charts from the same models used by the app."""

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nova_lab.data import (  # noqa: E402
    STEPS,
    audit_orders,
    clean_step,
    read_orders,
    summarize_orders,
)
from nova_lab.model import Scenario, economics, risk_metrics, simulate  # noqa: E402

INK = "#102b2e"
MINT = "#126f5d"
LOSS = "#b34f48"
NOTE = "Dữ liệu giả lập phục vụ học thuật · Kết quả chưa được xác thực bằng dữ liệu thị trường thực tế"


def chart(title, description):
    figure, axis = plt.subplots(figsize=(12.8, 7.2), dpi=150)
    figure.set_facecolor("#f4f7f7")
    figure.subplots_adjust(left=.15, right=.93, top=.76, bottom=.20)
    figure.text(.085, .925, "NOVA LAB", color=MINT, fontsize=16, weight="bold")
    figure.text(.085, .855, title, color=INK, fontsize=28, weight="bold")
    figure.text(.085, .806, description, color="#52636e", fontsize=12)
    figure.text(.085, .075, NOTE, color="#52636e", fontsize=11)
    axis.set_axisbelow(True)
    axis.grid(axis="y", color="#dce5e8")
    axis.spines[["left", "right", "top"]].set_visible(False)
    axis.spines["bottom"].set_color("#dce5e8")
    axis.tick_params(axis="both", length=0, pad=8, labelcolor=INK)
    return figure, axis


def save(figure, path):
    figure.savefig(path)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "snapshots")
    downloads = parser.parse_args().out
    downloads.mkdir(parents=True, exist_ok=True)

    working = read_orders()
    columns = ["Mã đơn trùng", "Ô thiếu / sai ngày", "Dòng sai quy tắc"]
    raw = audit_orders(working)
    for step in STEPS:
        working = clean_step(working, step)
    after = audit_orders(working)
    figure, axis = chart("Data Cleaning Lab", f"{len(working):,} dòng sau bốn bước làm sạch")
    bars = axis.bar(columns, [raw[column] for column in columns], color=[MINT, "#426a9b", LOSS], width=.55)
    axis.bar_label(bars, padding=4)
    axis.set_ylim(0, max(raw[column] for column in columns) * 1.17)
    axis.set_ylabel("Số lỗi ở dữ liệu thô")
    axis.text(.99, .96, f"Còn lại sau làm sạch: {sum(after[column] for column in columns)}",
              transform=axis.transAxes, ha="right", color=MINT, va="top")
    save(figure, downloads / "data-cleaning.png")

    data = summarize_orders(working).groupby("month")[["net_sales", "gross_profit"]].sum() / 1_000_000
    figure, axis = chart("Business Dashboard", "Xu hướng doanh thu thuần và lợi nhuận gộp · 2024–2025")
    for field, label, color in (("net_sales", "Doanh thu thuần", MINT), ("gross_profit", "Lợi nhuận gộp", "#426a9b")):
        axis.plot(data.index, data[field], color=color, linewidth=2.5, marker="o", markersize=4, label=label)
    axis.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    axis.xaxis.set_major_formatter(mdates.DateFormatter("%m/%Y"))
    axis.set_ylabel("Triệu ₫")
    axis.legend(loc="lower right", frameon=False)
    save(figure, downloads / "dashboard.png")

    cases = [Scenario(), Scenario(price=235_000, marketing=55_000_000, market_demand=3_750, capacity=5_200),
             Scenario(unit_cost=137_000, logistics=24_000, return_rate=.10, opex=220_000_000)]
    values = [economics(item)["profit"] / 1_000_000 for item in cases]
    figure, axis = chart("What-if Analysis", "Lợi nhuận hoạt động kỳ vọng theo tháng · Triệu ₫")
    bars = axis.bar(["Cơ sở", "Mở rộng thị trường", "Áp lực chi phí"], values,
                    color=[MINT if value >= 0 else LOSS for value in values], width=.52)
    axis.bar_label(bars, fmt="%.1f", padding=5)
    axis.axhline(0, color="#52636e", linewidth=1)
    axis.margins(y=.16)
    save(figure, downloads / "what-if.png")

    profit = simulate(Scenario(), 50_000, 42)
    metrics = risk_metrics(profit)
    figure, axis = chart("Monte Carlo Simulation", f"Kịch bản cơ sở · 50.000 lượt · Seed 42 · Tỷ lệ lỗ giả lập {metrics['loss_rate']:.1%}")
    counts, edges = np.histogram(profit / 1_000_000, bins=35)
    centers = (edges[:-1] + edges[1:]) / 2
    axis.bar(centers, counts, width=np.diff(edges) * .93, color=[LOSS if center < 0 else MINT for center in centers])
    for label in ("p05", "p95"):
        axis.axvline(metrics[label] / 1_000_000, label=f"{label.upper()} · {metrics[label] / 1_000_000:.1f} tr ₫",
                    color="#426a9b", linewidth=1.3, linestyle="--")
    axis.legend(loc="upper left", frameon=False)
    axis.set_xlabel("Lợi nhuận (triệu ₫)")
    axis.set_ylabel("Số lượt")
    save(figure, downloads / "monte-carlo.png")


if __name__ == "__main__":
    main()
