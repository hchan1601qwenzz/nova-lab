from io import BytesIO
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

import pandas as pd
import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest
from xlsxwriter import Workbook

from nova_lab.data import ROOT, STEPS
from nova_lab.importer import (
    FILE_BYTES,
    ImportIssue,
    read_candidate,
    safe_csv,
    xlsx_export,
)
from nova_lab.model import economics, simulate
from nova_lab.retail import clean_retail_step, retail_baseline, retail_sales

DEMO = ROOT / "demo_data"
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
OOXML = {"sheet": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


@pytest.fixture(autouse=True)
def deterministic_admission(monkeypatch):
    monkeypatch.setattr("nova_lab.importer.GATE.check_memory", lambda: 0)
    monkeypatch.setattr("nova_lab.importer.IMPORT_RSS", 2 * 1024**3)


def prepare(raw):
    for step in STEPS:
        raw = clean_retail_step(raw, step)
    return raw


def test_demo_csv_and_workbooks_have_identical_prepared_rows():
    for kind, count, clean_count in (("Raw", 50_280, 49_684), ("Sample", 800, 785)):
        stem = f"NOVA_Retail_{kind}_Data"
        csv_path = DEMO / f"{stem}.csv"
        book_path = DEMO / f"{stem}.xlsx"
        csv_candidate = read_candidate(csv_path.read_bytes(), csv_path.name)
        xlsx_candidate = read_candidate(book_path.read_bytes(), book_path.name, "Transactions")
        assert csv_candidate.raw.shape == (count, 13)
        assert csv_candidate.metrics == xlsx_candidate.metrics
        assert csv_candidate.metrics["Mã đơn trùng"] == (280 if kind == "Raw" else 8)
        cleaned = prepare(csv_candidate.raw)
        assert len(cleaned) == clean_count
        pd.testing.assert_frame_equal(cleaned, prepare(xlsx_candidate.raw))
        with ZipFile(book_path) as workbook:
            with workbook.open("xl/worksheets/sheet2.xml") as sheet:
                panes = (element for _, element in ElementTree.iterparse(sheet) if element.tag.endswith("}pane"))
                assert next(panes).attrib["topLeftCell"] == "A2"
            table = ElementTree.fromstring(workbook.read("xl/tables/table1.xml"))
            assert table.find("sheet:autoFilter", OOXML).attrib["ref"] == f"A1:M{count + 1}"


def test_import_rejects_busy_or_low_memory(monkeypatch):
    from nova_lab.importer import import_slot

    with import_slot(), pytest.raises(ImportIssue, match="một tệp khác"):
        with import_slot():
            pytest.fail("Second upload acquired the occupied slot")
    monkeypatch.setattr("nova_lab.importer.GATE.check_memory", lambda: 3 * 1024**3)
    with pytest.raises(ImportIssue, match="RAM"), import_slot():
        pytest.fail("Upload acquired resources above the configured limit")
    readings = iter((3 * 1024**3, 0))
    monkeypatch.setattr("nova_lab.importer.GATE.check_memory", lambda: next(readings))
    with import_slot():
        pass


def test_schema_mapping_and_format_errors():
    sample = (DEMO / "NOVA_Retail_Sample_Data.csv").read_bytes()
    mismatch = sample.replace(b"order_id,date", b"order_reference,date", 1)
    assert read_candidate(mismatch, "columns.csv").missing == ("order_id",)
    assert not read_candidate(mismatch, "columns.csv", mapping={"order_reference": "order_id"}).missing
    with pytest.raises(ImportIssue, match="rỗng"):
        read_candidate(b"", "empty.csv")
    with pytest.raises(ImportIssue, match="vượt quá"):
        read_candidate(b" " * (FILE_BYTES + 1), "large.csv")
    with pytest.raises(ImportIssue, match="Định dạng"):
        read_candidate(sample, "fake.xlsx", "Transactions")
    with pytest.raises(ImportIssue, match="không đọc được"):
        read_candidate(b"order_id,date\n\xff,2025-01-01", "invalid.csv")
    with patch("nova_lab.importer.ROW_LIMIT", 3), pytest.raises(ImportIssue, match="vượt quá"):
        read_candidate(sample, "too-many.csv")


def test_excel_formula_rejected_and_exports_are_inert():
    stream = BytesIO()
    with Workbook(stream, {"in_memory": True}) as book:
        page = book.add_worksheet("Transactions")
        page.write_row(0, 0, ["order_id", "date"])
        page.write_formula(1, 0, "=1+2")
    with pytest.raises(ImportIssue, match="công thức"):
        read_candidate(stream.getvalue(), "formula.xlsx", "Transactions")
    frame = pd.DataFrame({"order_id": [" =1+2", "+3", "-ab", "@local"], "units": [1, 2, 3, 4]})
    csv = safe_csv(frame).decode("utf-8-sig")
    assert all("'" + value in csv for value in frame["order_id"])
    with BytesIO(xlsx_export(frame)) as data:
        workbook = load_workbook(data, read_only=True, data_only=False)
        try:
            values = list(workbook["Transactions"].iter_rows(min_row=2))
            assert [row[0].value for row in values] == list(frame["order_id"])
            assert all(row[0].data_type == "s" for row in values)
        finally:
            workbook.close()


def click(app, label):
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception


def app_start(module="import"):
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=40)
    app.query_params["module"] = module
    app.run()
    assert not app.exception
    return app


def import_with_widget(app, name, data, mime):
    app.file_uploader[0].set_value((name, data, mime)).run()
    assert not app.exception
    click(app, "Kiểm tra tệp")
    click(app, "Import dữ liệu")


def select_module(app, key):
    app.get("button_group")[0].set_value(key).run()
    assert not app.exception


def test_empty_workspace_and_replacement_end_to_end():
    first, second = app_start("dashboard"), app_start()
    first.selectbox(key="mode").select("Presentation Mode").run()
    first.checkbox(key="raw_mode").check().run()
    assert first.session_state["empty_workspace"]
    select_module(first, "dashboard")
    assert not first.metric
    select_module(first, "simulation")
    assert not first.number_input
    select_module(first, "import")

    xlsx_name = "NOVA_Retail_Sample_Data.xlsx"
    import_with_widget(first, xlsx_name, (DEMO / xlsx_name).read_bytes(), EXCEL)
    click(first, "Mở Data Cleaning Lab")
    click(first, "Run Step")
    click(first, "Run Next Step")
    click(first, "Run All Steps")
    assert first.session_state["clean_progress"] == 4
    reference = first.session_state["clean_reference"][0]
    click(first, "Mở Business Dashboard")
    assert next(metric.value for metric in first.metric if metric.label == "Dòng đơn hàng") == "785"
    select_module(first, "whatif")
    click(first, "Tính kịch bản")
    assert first.session_state["whatif_result"][0].price == reference.price
    select_module(first, "simulation")
    click(first, "Run Simulation")
    assert first.session_state["mc_result"][0].price == reference.price
    assert "active_dataset" not in second.session_state

    csv_name = "NOVA_Retail_Sample_Data.csv"
    sample = pd.read_csv(DEMO / csv_name)
    amounts = pd.to_numeric(sample["price"], errors="coerce")
    sample["price"] = amounts.mul(1.6).where(amounts.notna(), sample["price"])
    replacement = sample.to_csv(index=False).encode()
    import_with_widget(second, "replacement.csv", replacement, "text/csv")
    click(second, "Mở Data Cleaning Lab")
    click(second, "Run All Steps")
    assert second.session_state["clean_reference"][0].price > reference.price * 1.5
    assert first.session_state["active_dataset"]["name"] == xlsx_name
    assert second.session_state["active_dataset"]["name"] == "replacement.csv"
    select_module(first, "import")
    import_with_widget(first, "replacement.csv", replacement, "text/csv")
    assert "mc_result" not in first.session_state and "whatif_result" not in first.session_state
    click(first, "Reset Presentation Workspace")
    assert first.session_state["empty_workspace"] and "active_dataset" not in first.session_state
    assert second.session_state["clean_progress"] == 4


def test_retail_price_changes_propagate_to_analytics_and_models():
    path = DEMO / "NOVA_Retail_Sample_Data.csv"
    clean = prepare(read_candidate(path.read_bytes(), path.name).raw)
    modified = clean.assign(price=clean["price"] * 1.6)
    baseline, months, clipped = retail_baseline(clean)
    other, other_months, _ = retail_baseline(modified)
    assert months == other_months and not clipped
    assert retail_sales(modified)["net_sales"].sum() > retail_sales(clean)["net_sales"].sum()
    assert economics(other)["profit"] > economics(baseline)["profit"]
    assert not (simulate(baseline, 100) == simulate(other, 100)).all()
