"""Streamlit import and cleaning views for one active workspace."""

import json
from datetime import datetime
from html import escape
from inspect import getsource
from pathlib import PurePosixPath
from time import perf_counter
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from nova_lab.data import REQUIRED, ROOT, STEPS
from nova_lab.importer import (
    FILE_MB,
    ROW_LIMIT,
    ImportIssue,
    check_deadline,
    import_slot,
    read_candidate,
    safe_csv,
    sheet_names,
    xlsx_export,
)
from nova_lab.retail import (
    clean_retail_step,
    invalid_retail,
    normalize_retail,
    profile_retail,
    retail_baseline,
)
from nova_lab.runtime import AdmissionError
from nova_lab.ui import csv_download, heading, number, table

DEMO = ROOT / "demo_data"
STEP_NOTES = (
    "Chuẩn hóa ngày ISO và DD/MM/YYYY, số có dấu phân nhóm, đơn vị tiền, phần trăm, vùng và danh mục.",
    "Giữ dòng đầu tiên cho mỗi mã đơn. Mã đơn thiếu được xử lý ở bước tiếp theo.",
    "Bù giá từ trung vị hợp lệ của cùng danh mục. Dùng 0 cho chiết khấu hoặc logistics thiếu; bỏ dòng thiếu trường thiết yếu.",
    "Loại dòng vi phạm quy tắc về ngày, vùng, danh mục, số lượng, chiết khấu, hàng trả hoặc ngưỡng giá.",
)
STAGES = ("Import", "Explore", "Clean", "Analyze", "Simulate", "Decide")
MODEL_KEYS = ("region", "category", "year", "dashboard_filters", "use_whatif")
MODEL_PREFIXES = ("whatif_", "mc_", "monte_carlo_", "dashboard_", "lesson_", "details_", "import_view_")


@st.cache_data(max_entries=1, show_spinner=False)
def library_manifest():
    return json.loads((DEMO / "manifest.json").read_text(encoding="utf-8"))


def clear_dataset(state, empty=True):
    """Invalidate all work derived from the previous dataset in this session."""
    for key in tuple(state):
        if key in MODEL_KEYS or key.startswith((*MODEL_PREFIXES, "clean_", "stage_")):
            del state[key]
    for key in ("active_dataset", "import_candidate", "import_pending", "import_sheet_names"):
        state.pop(key, None)
    state.empty_workspace = empty
    state.import_upload_version = state.get("import_upload_version", 0) + 1


def activate_dataset(state, candidate, name, source, seconds):
    if candidate.missing:
        raise ImportIssue("Thiếu cột bắt buộc. Hãy sửa tiêu đề hoặc ánh xạ cột rồi kiểm tra lại.")
    clear_dataset(state)
    state.active_dataset = {
        "candidate": candidate, "name": name, "source": source, "seconds": seconds,
        "time": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%H:%M:%S · %d/%m/%Y (ICT)"),
    }


def ready_data():
    state = st.session_state
    if state.get("active_dataset") and state.get("clean_progress") == len(STEPS):
        frame = state.get("clean_working")
        if frame is not None and not frame.empty:
            return frame
    return None


def workspace_indicator():
    state = st.session_state
    dataset = state.get("active_dataset")
    if not (dataset or state.get("empty_workspace") or state.route == "import"):
        return
    progress = state.get("clean_progress", 0)
    if dataset:
        candidate = dataset["candidate"]
        status = f"{progress}/{len(STEPS)} bước làm sạch"
        details = f"{dataset['source']} · {number(len(candidate.raw))} dòng thô · {status} · {dataset['time']}"
        detail = f"<strong>{escape(dataset['name'])}</strong><span>{escape(details)}</span>"
    elif state.get("empty_workspace"):
        detail = "<strong>Awaiting Dataset</strong><span>Workspace đang trống</span>"
    else:
        detail = "<strong>NOVA Retail · Demo có sẵn</strong><span>12,072 dòng thô · Có thể thay bằng tệp của bạn</span>"
    st.html(f'<div class="dataset-indicator"><small>ACTIVE DATASET</small><div>{detail}</div></div>')
    if dataset or state.get("empty_workspace"):
        completed = (bool(dataset), state.get("stage_explored"), ready_data() is not None,
                     state.get("stage_analyzed"), bool(state.get("mc_result")),
                     state.get("stage_decided"))
        stepper = "".join(
            f'<li class="{"done" if done else "pending"}"><span aria-hidden="true">{"✓" if done else index}</span>'
            f'{name}<span class="nova-sr">{" · Đã hoàn thành" if done else " · Chưa hoàn thành"}</span></li>'
            for index, (name, done) in enumerate(zip(STAGES, completed, strict=True), start=1)
        )
        st.html(f'<ol class="import-stepper" aria-label="Tiến độ workspace">{stepper}</ol>')


def display_raw(frame):
    # A raw column can legitimately contain numbers, strings and blanks.
    return frame.astype("string").fillna("")


def preview(candidate, key):
    raw = candidate.raw
    if not len(raw.columns):
        return
    size, scope = st.columns(2)
    limit = size.selectbox("Số dòng xem trước", [10, 50, 100, 500], key=f"{key}_limit")
    failures = scope.checkbox("Chỉ xem dòng cần kiểm tra", key=f"{key}_issues", disabled=not candidate.affected)
    chosen = st.multiselect("Cột hiển thị", list(raw.columns), default=list(raw.columns), key=f"{key}_columns")
    query = st.text_input("Tìm theo mã đơn hoặc nội dung ô", key=f"{key}_search", max_chars=80).strip()
    selected = raw.loc[list(candidate.affected)] if failures else raw
    if query:
        mask = pd.Series(False, index=selected.index)
        for field in (chosen or list(raw.columns)):
            mask |= selected[field].astype("string").str.contains(query, case=False, regex=False, na=False)
        selected = selected.loc[mask]
    if chosen:
        table(display_raw(selected[chosen].head(limit)), f"{key}_raw")
        st.caption(f"{len(selected):,} dòng khớp · Sắp xếp bản xem trước bằng tiêu đề cột.")
    with st.expander("Kiểu dữ liệu và thống kê theo cột"):
        stats = pd.DataFrame({
            "Cột": raw.columns, "Kiểu lưu trữ": raw.dtypes.astype(str).values,
            "Ô trống": raw.isna().sum().values, "Số giá trị khác nhau": raw.nunique().values,
        })
        table(stats, f"{key}_types")


def candidate_validation(data, kind, file_bytes, sheet, elapsed):
    a, b, c, d = st.columns(4)
    a.metric("Dung lượng", f"{file_bytes / 1024:,.1f} KiB")
    b.metric("Dòng giao dịch", number(len(data.raw)))
    c.metric("Cột phát hiện", len(data.detected))
    d.metric("Thời gian kiểm tra", f"{elapsed:.2f} s")
    st.caption(f"{kind.upper()}" + (f" · Sheet {sheet}" if sheet else " · UTF-8"))
    if data.missing:
        st.error("Schema chưa hợp lệ. Thiếu: " + ", ".join(data.missing) + ". Hãy ánh xạ bên dưới hoặc sửa dòng tiêu đề.")
    else:
        st.success("Schema hợp lệ. Các lỗi chất lượng có thể được xử lý trong Data Cleaning Lab.")
    st.write("**Bắt buộc** · " + ", ".join(REQUIRED))
    st.write("**Phát hiện** · " + ", ".join(data.detected))
    if data.unsupported:
        st.caption("Cột ngoài schema, sẽ bỏ qua khi import · " + ", ".join(data.unsupported))
    bad = ", ".join(f"{field} ({count})" for field, count in data.types.items() if count)
    st.caption("Ô sai kiểu sau khi thử chuẩn hóa · " + (bad or "0"))


def import_zone():
    state = st.session_state
    upload_key = f"studio_upload_{state.get('import_upload_version', 0)}"
    if state.get("import_zone_key") != upload_key:
        old_upload = state.get("import_zone_key")
        if old_upload:
            state.pop(old_upload, None)
        state.import_zone_key = upload_key
    with st.container(key="upload_zone", border=True):
        st.subheader("Tải tệp giao dịch", anchor=False)
        st.caption(f"CSV UTF-8 hoặc Excel .xlsx · {FILE_MB} MiB · tối đa {ROW_LIMIT:,} dòng và 24 cột")
        chosen = st.file_uploader("Kéo thả tệp hoặc chọn Browse files", type=["csv", "xlsx"],
                                  max_upload_size=FILE_MB, key=upload_key)
        if chosen is None:
            return
        name = PurePosixPath(chosen.name.replace("\\", "/")).name[:120]
        token = (chosen.file_id, name, chosen.size)
        if state.get("import_pending") != token:
            state.import_pending = token
            state.pop("import_candidate", None)
            state.pop("import_sheet_names", None)
        st.text(f"{name} · {chosen.size / 1024:,.1f} KiB")
        if chosen.size > FILE_MB * 1024**2:
            st.error("Tệp vượt giới hạn dung lượng.")
            return
        payload = chosen.getvalue()
        sheet = None
        try:
            if name.lower().endswith(".xlsx"):
                if "import_sheet_names" not in state:
                    state.import_sheet_names = sheet_names(payload)
                names = state.import_sheet_names
                default = next((idx for idx, item in enumerate(names) if item.casefold() == "transactions"), 0)
                sheet = st.selectbox("Sheet Excel", names, index=default, key=f"sheet_{token[0]}")
            staged = state.get("import_candidate")
            if staged and staged[0] != sheet:
                state.pop("import_candidate", None)
                staged = None
            mapping = {}
            if staged and staged[1].missing:
                with st.expander("Ánh xạ cột bắt buộc", expanded=True):
                    for field in staged[1].missing:
                        source = st.selectbox(f"Cột cho {field}", ("Chưa chọn", *staged[1].unsupported),
                                              key=f"map_{token[0]}_{field}")
                        if source != "Chưa chọn":
                            mapping[source] = field
            left, right = st.columns(2)
            if left.button("Kiểm tra tệp", type="primary"):
                start = perf_counter()
                with st.spinner("Đang đọc và kiểm tra schema…"):
                    data = read_candidate(payload, name, sheet, mapping)
                state.import_candidate = (sheet, data, perf_counter() - start)
                st.rerun()
            if right.button("Hủy import"):
                state.pop("import_candidate", None)
                state.pop("import_pending", None)
                state.import_upload_version = state.get("import_upload_version", 0) + 1
                st.rerun()
        except (ImportIssue, AdmissionError, MemoryError) as exc:
            st.warning(str(exc) or "Máy chủ không còn đủ bộ nhớ cho lần đọc này.")
    staged = state.get("import_candidate")
    if not staged:
        return
    sheet, data, elapsed = staged
    candidate_validation(data, name.rsplit(".", 1)[-1], chosen.size, sheet, elapsed)
    if st.button("Import dữ liệu", disabled=bool(data.missing), type="primary"):
        activate_dataset(state, data, name, f"Tệp {name.rsplit('.', 1)[-1].upper()}", elapsed)
        st.rerun()
    if data.metrics:
        preview(data, f"staged_{data.fingerprint[:12]}")


def library():
    st.subheader("Dataset Library", anchor=False)
    manifest = library_manifest()
    state = st.session_state
    for col, kind, title, description in zip(
        st.container(key="dataset_library").columns(3),
        ("Raw", "Sample", "Dictionary"),
        ("NOVA Retail — Full Raw Dataset", "NOVA Retail — Sample Dataset", "Data Dictionary"),
        ("Giao dịch đầy đủ có lỗi được cài để trình diễn.", "Bản rút gọn giữ các ví dụ lỗi chính.",
         "Schema, kiểu dữ liệu, đơn vị và quy tắc của từng trường."),
        strict=True,
    ):
        with col, st.container(border=True):
            st.markdown(f"**{title}**")
            st.caption(description)
            if kind == "Dictionary":
                path = DEMO / "DATA_DICTIONARY.xlsx"
                st.caption(f"{manifest['dictionary_rows']} trường × {manifest['dictionary_columns']} cột · {path.stat().st_size / 1024:.1f} KiB")
                st.download_button("Download Excel", path.read_bytes, path.name, key="dictionary_xlsx", on_click="ignore")
                continue
            stem = f"NOVA_Retail_{kind}_Data"
            profile = manifest["datasets"][kind]
            st.caption(f"{profile['rows']:,} dòng × {profile['columns']} cột")
            for extension, label, mimetype in (
                ("xlsx", "Download Excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                ("csv", "Download CSV", "text/csv"),
            ):
                path = DEMO / f"{stem}.{extension}"
                st.download_button(f"{label} · {path.stat().st_size / 1024:,.0f} KiB", path.read_bytes,
                                   path.name, mimetype, key=f"library_{kind}_{extension}", on_click="ignore")
            if st.button("Use Demo Dataset" if kind == "Raw" else "Use Sample Dataset", key=f"use_{kind}"):
                try:
                    start = perf_counter()
                    path = DEMO / f"{stem}.csv"
                    candidate = read_candidate(path.read_bytes(), path.name)
                    activate_dataset(state, candidate, path.name, "Thư viện NOVA Retail", perf_counter() - start)
                    st.rerun()
                except (ImportIssue, AdmissionError, OSError, MemoryError) as exc:
                    st.warning(str(exc) if isinstance(exc, (ImportIssue, AdmissionError)) else "Không thể nạp bộ demo.")


def studio(navigate):
    heading("NOVA Retail workspace", "Data Import Studio",
            "Nạp giao dịch, kiểm tra schema và xem dữ liệu thô trước khi chạy Python.")
    st.caption("Môi trường học tập. Chỉ dùng dữ liệu giả lập hoặc đã ẩn danh; tránh thông tin cá nhân và dữ liệu bí mật.")
    import_zone()
    state = st.session_state
    dataset = state.get("active_dataset")
    if dataset:
        candidate = dataset["candidate"]
        st.subheader("Data Preview", anchor=False)
        st.caption(f"Đã kiểm tra và import trong {dataset['seconds']:.2f} giây · Tệp gốc chỉ dùng trong phiên này.")
        summary = candidate.metrics
        for col, key in zip(st.columns(4), ("Định dạng cần chuẩn hóa", "Mã đơn trùng",
                                            "Dòng thiếu / sai kiểu", "Dòng sai quy tắc"), strict=True):
            col.metric(key, number(summary[key]))
        state.stage_explored = True
        preview(candidate, "import_view_active")
        a, b = st.columns(2)
        a.button("Mở Data Cleaning Lab", type="primary", on_click=navigate, args=("cleaning",))
        b.button("Reset Dataset", on_click=clear_dataset, args=(state,))
    library()


def run_retail_steps(state, stop, deadline):
    candidate = state.active_dataset["candidate"]
    start_at = state.get("clean_progress", 0)
    working = state.get("clean_working", candidate.raw)
    records = list(state.get("clean_history", []))
    reports = list(state.get("clean_reports", []))
    for index in range(start_at, stop):
        check_deadline(deadline)
        step = STEPS[index]
        before, _, before_mask = profile_retail(working, normalized=index > 0)
        t0 = perf_counter()
        updated = clean_retail_step(working, step)
        elapsed = perf_counter() - t0
        after, _, after_mask = profile_retail(updated, normalized=True)
        common = working.index.intersection(updated.index)
        fixed = int((before_mask.loc[common] & ~after_mask.loc[common]).sum())
        views = working.index[before_mask][:12]
        if not len(views):
            views = working.index[:12]
        records.append({"Bước": step, "Phát hiện": before["Dòng có vấn đề"], "Sửa": fixed,
                        "Loại": len(working) - len(updated), "Còn lỗi": after["Dòng có vấn đề"],
                        "Giây Python": round(elapsed, 4)})
        reports.append((working.loc[views].copy(), updated.loc[views.intersection(updated.index)].copy()))
        working = updated
    check_deadline(deadline)
    state.clean_history = records
    state.clean_reports = reports
    state.clean_working = working
    state.clean_progress = stop
    if stop == len(STEPS) and not working.empty:
        state.clean_reference = retail_baseline(working)


def reset_retail_cleaning():
    state = st.session_state
    for key in tuple(state):
        if key in MODEL_KEYS or key.startswith((*MODEL_PREFIXES, "clean_", "stage_analyzed", "stage_decision", "stage_decided")):
            del state[key]


def imported_cleaning(navigate):
    heading("Python Cleaning Pipeline", "Data Cleaning Lab",
            "Chạy từng bước và đối chiếu đúng các dòng có vấn đề trước và sau.")
    state = st.session_state
    progress = state.get("clean_progress", 0)
    st.progress(progress / len(STEPS), text=f"Tiến độ làm sạch · {progress}/{len(STEPS)} bước")
    run = None
    if progress < len(STEPS):
        cols = st.columns(3)
        target = cols[0].selectbox("Bước muốn xem", STEPS, index=progress, key="clean_step_selection")
        if cols[0].button("Run Step", disabled=STEPS.index(target) != progress):
            run = progress + 1
        if cols[1].button("Run Next Step", type="primary"):
            run = progress + 1
        if cols[2].button("Run All Steps"):
            run = len(STEPS)
    st.button("Reset Cleaning", on_click=reset_retail_cleaning, disabled=not progress)
    if run:
        try:
            with st.spinner("Đang chạy pipeline Python…"), import_slot() as deadline:
                run_retail_steps(state, run, deadline)
        except (ImportIssue, AdmissionError, MemoryError) as exc:
            st.warning(str(exc) or "Không đủ bộ nhớ để làm sạch tệp.")
        else:
            state.pop("clean_step_selection", None)
            st.rerun()
    if progress:
        table(pd.DataFrame(state.clean_history), "retail_clean_history", 200)
    for index, (step, note) in enumerate(zip(STEPS, STEP_NOTES, strict=True)):
        with st.expander(f"{'✓ ' if index < progress else ''}{step}", expanded=bool(progress and index == progress - 1)):
            st.caption(note)
            before, after, code = st.tabs(["Dữ liệu trước", "Dữ liệu sau", "Mã Python"])
            if index < progress:
                first, last = state.clean_reports[index]
                with before:
                    table(display_raw(first), f"step_before_{index}", 205)
                with after:
                    if last.empty:
                        st.caption("Các dòng minh họa đã được loại bỏ.")
                    else:
                        table(display_raw(last), f"step_after_{index}", 205)
            else:
                before.caption("Chạy bước này để xem dữ liệu đầu vào.")
                after.caption("Chưa có dữ liệu đầu ra.")
            with code:
                st.code(getsource(clean_retail_step), language="python", line_numbers=True)
                if index in (0, 3):
                    st.code(getsource(normalize_retail if index == 0 else invalid_retail), language="python", line_numbers=True)
    if progress == len(STEPS):
        result = state.clean_working
        if result.empty:
            st.warning("Không còn giao dịch hợp lệ. Kiểm tra lại tệp trước khi phân tích.")
            return
        st.success(f"{number(len(result))} giao dịch sẵn sàng cho Dashboard và mô phỏng.")
        csv_download("Download Cleaned Dataset · CSV", lambda: safe_csv(result), "nova-cleaned", "retail_clean_csv")
        if st.button("Chuẩn bị bản Excel"):
            try:
                with st.spinner("Đang tạo Excel…"):
                    state.clean_excel = xlsx_export(result)
            except (ImportIssue, AdmissionError, MemoryError) as exc:
                st.warning(str(exc) or "Không đủ bộ nhớ để xuất Excel.")
        if "clean_excel" in state:
            st.download_button("Download Cleaned Dataset · Excel", state.clean_excel, "nova-cleaned.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore")
        st.button("Mở Business Dashboard", type="primary", on_click=navigate, args=("dashboard",))
