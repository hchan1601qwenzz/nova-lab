"""Extend the established synthetic NOVA Retail generator for the presentation."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nova_lab.data import REGIONS, STEPS, generate_orders  # noqa: E402
from nova_lab.retail import (  # noqa: E402
    clean_retail_step,
    profile_retail,
    retail_baseline,
    retail_sales,
)

FIELDS = [
    ("order_id", "Bắt buộc", "Chuỗi", "Mã dòng đơn, duy nhất sau khi bỏ trùng."),
    ("date", "Bắt buộc", "Ngày", "Ngày giao dịch. Hỗ trợ ISO và DD/MM/YYYY."),
    ("region", "Bắt buộc", "Chuỗi", "Một trong bốn vùng bán hàng của NOVA."),
    ("category", "Bắt buộc", "Chuỗi", "Một trong Home, Office, Personal, Tech."),
    ("units", "Bắt buộc", "Số nguyên", "Số đơn vị gửi, từ 1 đến 500."),
    ("price", "Bắt buộc", "VNĐ/đơn vị", "Giá trước chiết khấu, từ 1 đến 2.000.000."),
    ("unit_cost", "Bắt buộc", "VNĐ/đơn vị", "Giá vốn, từ 1 đến 1.500.000."),
    ("returned", "Bắt buộc", "Số nguyên", "Số lượng trả, từ 0 đến số lượng gửi."),
    ("branch", "Tùy chọn", "Chuỗi", "Chi nhánh trong vùng, khoảng trắng được chuẩn hóa."),
    ("segment", "Tùy chọn", "Chuỗi", "Phân khúc bán lẻ, doanh nghiệp hoặc thành viên."),
    ("channel", "Tùy chọn", "Chuỗi", "Kênh Cửa hàng, Website hoặc Sàn TMĐT."),
    ("discount", "Tùy chọn", "Tỷ lệ", "Chiết khấu từ 0 đến 0,8. Có thể nhập dạng 10%."),
    ("logistics_cost", "Tùy chọn", "VNĐ/đơn vị gửi", "Chi phí logistics, từ 0 đến 300.000."),
]


def data_package():
    rng = np.random.default_rng(11417)
    first = generate_orders(inject=False)
    more = generate_orders(38_000, seed=418, inject=False)
    more["order_id"] = [f"NV-{index:05d}" for index in range(len(first), len(first) + len(more))]
    raw = pd.concat([first, more], ignore_index=True)
    branches = dict(zip(REGIONS, (("Hà Nội", "Hải Phòng"), ("Đà Nẵng", "Huế"),
                                  ("TP. HCM", "Cần Thơ"), ("Đà Lạt", "Buôn Ma Thuột")), strict=True))
    raw["branch"] = [branches[region][choice] for region, choice in zip(raw["region"], rng.integers(0, 2, len(raw)), strict=True)]
    raw["segment"] = rng.choice(["Cá nhân", "Doanh nghiệp", "Thành viên"], len(raw))
    raw["channel"] = rng.choice(["Cửa hàng", "Website", "Sàn TMĐT"], len(raw))
    raw["discount"] = rng.choice([0, .05, .10, .15, .20], len(raw), p=[.45, .15, .20, .15, .05])
    raw["logistics_cost"] = np.where(raw["channel"].eq("Cửa hàng"), 5_000, rng.integers(12, 29, len(raw)) * 1_000)
    raw = raw.astype(object)

    plans = [
        ("Thiếu giá bán", "price", 180, lambda value: None),
        ("Thiếu giá vốn", "unit_cost", 150, lambda value: None),
        ("Ngày DD/MM/YYYY", "date", 180, lambda value: pd.Timestamp(value).strftime("%d/%m/%Y")),
        ("Ngày không tồn tại", "date", 38, lambda value: "31/02/2025"),
        ("Giá có ký hiệu ₫ và dấu phân nhóm", "price", 140, lambda value: f"{value:,.0f}".replace(",", ".") + " ₫"),
        ("Chi phí có dấu phân nhóm", "logistics_cost", 100, lambda value: f"{value:,.0f} VND"),
        ("Số lượng dạng chữ", "units", 45, lambda value: "lỗi số"),
        ("Số lượng âm", "units", 55, lambda value: -3),
        ("Chiết khấu ngoài miền", "discount", 56, lambda value: "125%"),
        ("Chiết khấu định dạng phần trăm", "discount", 100, lambda value: f"{value:.0%}"),
        ("Danh mục viết hoa và thừa khoảng trắng", "category", 140, lambda value: f"  {value.upper()}  "),
        ("Vùng viết thường", "region", 80, lambda value: value.lower()),
        ("Khoảng trắng ở chi nhánh", "branch", 80, lambda value: f"  {value} "),
        ("Dòng có giá ngoại lệ", "price", 36, lambda value: 25_000_000),
        ("Lượng trả lớn hơn lượng gửi", "returned", 48, lambda value: 999),
        ("Danh mục ngoài schema", "category", 38, lambda value: "Other"),
    ]
    shuffled = rng.permutation(np.arange(30, len(raw)))
    rows_used = []
    demo = []
    offset = 0
    for example, (label, field, count, edit) in enumerate(plans):
        rows = np.r_[example, shuffled[offset:offset + count - 1]]
        offset += count - 1
        rows_used.extend(rows.tolist())
        for index in rows:
            raw.at[index, field] = edit(raw.at[index, field])
        demo.append((label, field, count, int(rows[0]) + 2, raw.at[rows[0], "order_id"]))
    duplicates = shuffled[offset:offset + 280]
    duplicate_demo_row = len(raw) + 2
    duplicate_demo_id = raw.at[duplicates[0], "order_id"]
    raw = pd.concat([raw, raw.loc[duplicates]], ignore_index=True)
    demo.append(("Bản ghi trùng", "order_id", len(duplicates), duplicate_demo_row, duplicate_demo_id))
    pool = raw.iloc[30:50_000].drop(index=[*rows_used, *duplicates], errors="ignore")
    sample = pd.concat([raw.iloc[:30], raw.loc[duplicates[:8]], pool.sample(754, random_state=17),
                        raw.iloc[50_000:50_008]], ignore_index=True)
    return raw, sample, demo


def package_profile(frame):
    metrics, _, _ = profile_retail(frame)
    cleaned = frame
    history = [metrics]
    for step in STEPS:
        cleaned = clean_retail_step(cleaned, step)
        history.append(profile_retail(cleaned, normalized=True)[0])
    baseline, months, capped = retail_baseline(cleaned)
    sales = retail_sales(cleaned)
    return {"rows": len(frame), "columns": len(frame.columns), "quality": history,
            "baseline": baseline.__dict__, "months": months, "capped": capped,
            "revenue_vnd": float(sales["net_sales"].sum()), "gross_profit_vnd": float(sales["gross_profit"].sum())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "demo_data")
    parser.add_argument("--workbook-input", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    raw, sample, demo = data_package()
    profiles = {}
    tables = {}
    for suffix, frame in (("Raw", raw), ("Sample", sample)):
        name = f"NOVA_Retail_{suffix}_Data"
        frame.to_csv(args.out / f"{name}.csv", index=False, encoding="utf-8-sig", lineterminator="\n")
        profiles[suffix] = package_profile(frame)
        records = frame.astype(object).where(pd.notna(frame), None).values.tolist()
        tables[suffix] = [list(frame.columns), *records]
    manifest = {"datasets": profiles, "issues": demo, "dictionary_rows": len(FIELDS), "dictionary_columns": 4}
    (args.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8", newline="\n")
    args.workbook_input.parent.mkdir(parents=True, exist_ok=True)
    args.workbook_input.write_text(json.dumps({"tables": tables, "profile": manifest, "fields": FIELDS},
                                            ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
