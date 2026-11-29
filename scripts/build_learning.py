"""Rebuild the synthetic fixtures and the standalone educational notebook."""

import argparse
import inspect
import tempfile
from pathlib import Path
from sys import path

import nbformat as nbf
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
path.insert(0, str(ROOT))

from nova_lab import data, model  # noqa: E402


def notebook():
    cells = []

    def add(kind, body):
        constructor = nbf.v4.new_code_cell if kind == "code" else nbf.v4.new_markdown_cell
        cells.append(constructor(body.strip(), id=f"lab-{len(cells) + 1:02d}"))

    add("markdown", """
# NOVA LAB — Python Business Intelligence & Simulation Platform

From Raw Data to Intelligent Business Decisions.

Dữ liệu kinh doanh giả lập phục vụ học thuật. Kết quả chưa được xác thực bằng dữ liệu thị trường thực tế.

Chạy lần lượt các ô. Nếu tải từ website, đặt `sample_orders.csv` cạnh notebook. Trong thư mục dự án, notebook tự tìm `data/orders.csv`. Thiếu cả hai tệp thì Python tái tạo dữ liệu bằng seed cố định. Thư viện cần thiết gồm pandas, NumPy và Plotly.
""")
    add("code", """
from dataclasses import dataclass
from math import isfinite
from numbers import Real
from pathlib import Path
from time import monotonic
import numpy as np
import pandas as pd
import plotly.express as px
""")
    data_constants = "\n".join(f"{key} = {getattr(data, key)!r}" for key in ("REGIONS", "PRODUCTS", "STEPS", "REQUIRED"))
    model_constants = "\n".join(f"{key} = {getattr(model, key)!r}" for key in (
        "RANGES", "REFERENCE_PRICE", "REFERENCE_MARKETING", "COMPETITOR_ELASTICITY", "MAX_DRAWS", "BATCH_SIZE",
    ))
    add("markdown", """
## Data Cleaning Lab

`generate_orders` gieo seed và tạo ngày, danh mục, số lượng, giá, sau đó chèn các lỗi được biết trước. `clean_step` sao chép bảng để giữ nguyên đầu vào. `to_datetime` và `to_numeric` chuyển giá trị không đọc được thành giá trị thiếu. `drop_duplicates` giữ dòng đầu theo mã đơn. `groupby(...).transform('median')` trả trung vị tương ứng cho từng dòng. `dropna` loại dòng còn thiếu trường bắt buộc. Mặt nạ `valid` kiểm tra miền giá trị của từng cột. `reset_index` tạo chỉ số liên tục cho kết quả.
""")
    add("code", "\n\n".join([data_constants, *map(inspect.getsource, (data.generate_orders, data.clean_step, data.audit_orders))]))
    add("code", """
candidates = [Path('../data/orders.csv'), Path('data/orders.csv'), Path('sample_orders.csv')]
csv_path = next((candidate for candidate in candidates if candidate.is_file()), None)
raw = pd.read_csv(csv_path) if csv_path else generate_orders()
assert tuple(raw.columns) == REQUIRED
working = raw
history = [{'Bước': 'Dữ liệu thô', **audit_orders(working)}]
for step in STEPS:
    working = clean_step(working, step)
    history.append({'Bước': step, **audit_orders(working)})
display(raw.head(5), pd.DataFrame(history), working.head(5))
""")
    add("markdown", """
## Business Dashboard

`selected` lần lượt giữ các dòng khớp ba bộ lọc. `kept` là số đơn vị khách giữ lại. `assign` tạo tháng và hai cột tiền tệ. `groupby('month')` cộng doanh thu thuần và lợi nhuận gộp theo tháng. Chỉ số lợi nhuận gộp bằng doanh thu thuần trừ giá vốn của hàng giữ lại.
""")
    add("code", inspect.getsource(data.summarize_orders))
    add("code", """
region = 'Tất cả'  # Thử 'Miền Nam' hoặc 'Miền Bắc'
category = 'Tất cả'  # Thử 'Tech'
year = 'Tất cả'  # Thử 2025
sales = summarize_orders(working, region, category, year)
monthly = sales.groupby('month')[['net_sales', 'gross_profit']].sum().reset_index()
display(monthly.tail(6))
display(px.line(monthly, x='month', y=['net_sales', 'gross_profit'], labels={'value': 'VNĐ'}))
""")
    add("markdown", """
## What-if Analysis

`Scenario` kiểm tra kiểu, tính hữu hạn và khoảng của mười tham số. Giá bán, giá đối thủ và marketing thay đổi cầu cơ sở qua ba hệ số. `minimum` giới hạn đơn gửi theo công suất. Trừ tỷ lệ trả để còn số đơn vị giữ lại. Doanh thu và giá vốn tính trên đơn vị giữ lại. Logistics tính trên mọi đơn vị gửi. Lợi nhuận hoạt động trừ thêm marketing và chi phí vận hành. Chi phí thu hồi hàng trả giả định bằng 0.
""")
    add("code", "\n\n".join([model_constants, inspect.getsource(model.Scenario), inspect.getsource(model.economics)]))
    add("code", """
baseline = Scenario()
proposed = Scenario(price=235_000, marketing=55_000_000, market_demand=3_750, capacity=5_200)
display(pd.DataFrame({'Cơ sở': economics(baseline), 'Đề xuất': economics(proposed)}).round(2))
""")
    add("markdown", """
## Monte Carlo Simulation

`validate_run` giới hạn số lượt và seed. `default_rng` tạo bộ sinh có thể tái lập. `empty` cấp một mảng kết quả duy nhất. Mỗi batch lấy ba nhiễu độc lập cho từng dòng. `clip` giới hạn dao động phù hợp với giả định. Hàm `economics` tính cả mảng kết quả mỗi batch. Mốc `deadline` cho phép máy chủ chặn lần chạy mất quá nhiều thời gian. `risk_metrics` tính phân vị và tần suất lợi nhuận âm. Thử thay đổi `proposed`, `n` hoặc `seed` rồi chạy lại.
""")
    add("code", "\n\n".join(map(inspect.getsource, (model.validate_run, model.simulate, model.risk_metrics))))
    add("code", """
n = 5_000
seed = 42
profit = simulate(proposed, n, seed)
np.testing.assert_array_equal(profit, simulate(proposed, n, seed))
display(pd.Series(risk_metrics(profit), name='Kết quả'))
display(px.histogram(pd.DataFrame({'profit': profit / 1e6}), x='profit', nbins=35,
                     labels={'profit': 'Lợi nhuận hoạt động (triệu ₫)'}))
""")
    return nbf.v4.new_notebook(cells=cells, metadata={
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.12"},
    })


def build(directory):
    orders = data.generate_orders()
    orders.to_csv(directory / "orders.csv", index=False, lineterminator="\n")
    sample = orders.sample(240, random_state=33)
    issues = orders.loc[orders["order_id"].duplicated(keep=False) | orders[list(data.REQUIRED)].isna().any(axis=1)]
    sample = sample.drop(index=issues.index, errors="ignore")
    extras = issues.loc[issues["order_id"].isin(issues.loc[issues["order_id"].duplicated(), "order_id"].head(12))]
    extras = pd.concat([extras, issues.drop_duplicates("order_id", keep=False).head(16)])
    pd.concat([sample, extras]).to_csv(directory / "sample_orders.csv", index=False, lineterminator="\n")
    nbf.write(notebook(), directory / "lab.ipynb")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify that checked-in files match source.")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        build(directory)
        for name, subdir in (("orders.csv", "data"), ("sample_orders.csv", "data"), ("lab.ipynb", "notebooks")):
            target = ROOT / subdir / name
            generated = (directory / name).read_text(encoding="utf-8")
            if args.check:
                if target.read_text(encoding="utf-8") != generated:
                    raise SystemExit(f"Stale generated file: {target.relative_to(ROOT)}")
            else:
                target.write_text(generated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
