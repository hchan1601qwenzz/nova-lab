"""NOVA LAB public Streamlit entrypoint."""

import os
import re
from dataclasses import asdict, replace
from time import perf_counter
from uuid import uuid4

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from nova_lab.brand import BRANDS, PAGE_TITLE, brand_header, sync_browser_identity
from nova_lab.data import (
    PRODUCTS,
    REGIONS,
    ROOT,
    STEPS,
    audit_orders,
    clean_step,
    summarize_orders,
)
from nova_lab.importer import safe_csv
from nova_lab.model import RANGES, Scenario, economics, risk_metrics, simulate
from nova_lab.retail import retail_sales
from nova_lab.runtime import CAP, GATE, VISITOR_CAP, AdmissionError, check_request
from nova_lab.studio import (
    clear_dataset,
    imported_cleaning,
    ready_data,
    studio,
    workspace_indicator,
)
from nova_lab.ui import (
    ASSUMPTIONS,
    FIELDS,
    FULLSCREEN,
    LOSS,
    MINT,
    NOTICE,
    STEP_HELP,
    VND_M,
    csv_download,
    fresh_orders,
    heading,
    landing_months,
    learning,
    money,
    notebook_buttons,
    number,
    plot,
    scenario_fields,
    scenario_frame,
    table,
)

PAGES = {
    "home": "Trang chủ", "import": "Data Import Studio", "cleaning": "Data Cleaning Lab", "dashboard": "Dashboard",
    "whatif": "What-if Analysis", "simulation": "Monte Carlo",
}
MODES = ("Visitor Mode", "Presentation Mode", "Learning Mode")


def navigate(route):
    st.session_state.route = route
    st.session_state.navigation = route
    if route == "home":
        st.query_params.clear()
    else:
        st.query_params["module"] = route


def nav_changed():
    navigate(st.session_state.navigation or st.session_state.route)


def reset_session():
    last_simulation = st.session_state.get("last_simulation")
    st.session_state.clear()
    st.session_state.mode = "Presentation Mode"
    st.session_state.last_simulation = last_simulation
    st.session_state.raw_mode = True
    clear_dataset(st.session_state)
    navigate("import")


def change_raw_mode():
    state = st.session_state
    if state.raw_mode:
        clear_dataset(state)
        navigate("import")
    elif not state.get("active_dataset"):
        clear_dataset(state, empty=False)


def dataset_unready(need_clean=False):
    state = st.session_state
    if state.get("active_dataset"):
        if not need_clean or ready_data() is not None:
            return False
        st.info("Chạy đủ bốn bước và giữ ít nhất một giao dịch hợp lệ để mở khóa phân tích.")
        st.button("Đến Data Cleaning Lab", on_click=navigate, args=("cleaning",))
        return True
    if state.get("empty_workspace"):
        st.info("Awaiting Dataset · Workspace đang chờ dữ liệu giao dịch.")
        st.button("Đến Data Import Studio", type="primary", on_click=navigate, args=("import",))
        return True
    return False


def dataset_presets():
    state = st.session_state
    if "clean_reference" not in state:
        return ASSUMPTIONS
    base, months, capped = state.clean_reference
    with st.expander("Nguồn tham số cơ sở", expanded=True):
        st.write(f"**{state.active_dataset['name']}** · Kỳ tham chiếu {', '.join(months)}")
        st.caption("Giá sau chiết khấu và giá vốn bình quân theo đơn vị giữ lại. Logistics bình quân theo đơn vị gửi. "
                   "Tỷ lệ trả và lượng gửi lấy từ dữ liệu; công suất giả định bằng 115% của tháng cao nhất. "
                   "Giá đối thủ dùng giá tham chiếu. Độ co giãn là giả định. Marketing và vận hành khởi tạo bằng 0.")
        if capped:
            st.warning("Tham số đã giới hạn theo miền mô hình: " + ", ".join(FIELDS[field][0] for field in capped))
    return {
        "Cơ sở": base,
        "Giá bán +10%": replace(base, price=min(RANGES["price"][1], round(base.price * 1.10))),
        "Giá vốn +10%": replace(base, unit_cost=min(RANGES["unit_cost"][1], round(base.unit_cost * 1.10))),
    }


def repository_url():
    url = os.getenv("NOVA_REPO_URL", "")
    if not url:
        try:
            url = st.secrets.get("NOVA_REPO_URL", "")
        except FileNotFoundError:
            return None
    if isinstance(url, str) and re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/?", url, re.ASCII):
        return url
    return None


def show_details():
    return st.session_state.mode != MODES[1] or not st.session_state.get("compact")


def home():
    if st.session_state.get("active_dataset") or st.session_state.get("empty_workspace"):
        heading("NOVA LAB", "Python Business Intelligence & Simulation Platform",
                "From Raw Data to Intelligent Business Decisions.")
        st.button("Mở workspace dữ liệu", type="primary", on_click=navigate, args=("import",))
        repo_url = repository_url()
        if repo_url:
            st.link_button("GitHub repository", repo_url)
        return
    series = landing_months()
    total = series.sum() / 1_000_000_000
    bars = "".join(f'<i style="height:{value / series.max() * 100:.1f}%"></i>' for value in series)
    st.html(f"""
    <section class="hero" aria-labelledby="nova-title">
      <div>
        <div class="eyebrow">NOVA LAB · Academic analytics</div>
        <h1 id="nova-title">Python Business Intelligence <span>&amp; Simulation Platform</span></h1>
        <p><strong>From Raw Data to Intelligent Business Decisions.</strong><br>
        Khám phá dữ liệu bán lẻ và thử nghiệm các quyết định về giá, chi phí và nhu cầu bằng Python.</p>
      </div>
      <div class="cover-card" aria-label="Doanh thu thuần theo tháng, từ 2024 đến 2025">
        <div class="cover-head"><strong>Doanh thu thuần</strong><small>Dữ liệu giả lập</small></div>
        <div class="cover-value">{total:,.2f} <span>tỷ ₫</span></div>
        <div class="cover-bars" aria-hidden="true">{bars}</div>
        <div class="cover-range"><span>Tháng 01/2024</span><span>Tháng 12/2025</span></div>
      </div>
    </section>
    """)
    st.button("Bắt đầu trải nghiệm", type="primary", on_click=navigate, args=("dashboard",))
    st.button("Import tệp giao dịch", on_click=navigate, args=("import",))
    raw_count = len(fresh_orders())
    st.html(f"""
    <div class="facts" aria-label="Quy mô dữ liệu">
      <div class="fact"><strong>{raw_count:,}</strong><span>dòng dữ liệu thô</span></div>
      <div class="fact"><strong>{len(series)}</strong><span>tháng bán hàng</span></div>
      <div class="fact"><strong>4</strong><span>vùng kinh doanh</span></div>
      <div class="fact"><strong>4</strong><span>danh mục sản phẩm</span></div>
    </div>
    <div class="section-title"><h2>Phòng lab phân tích</h2>
      <p>Đi theo quy trình từ kiểm tra dữ liệu đến định lượng rủi ro của một quyết định.</p></div>
    <div class="tiles">
      <article class="tile"><h3>Dashboard</h3><p>Lọc theo năm, vùng và danh mục. Đối chiếu xu hướng doanh thu và lợi nhuận gộp.</p></article>
      <article class="tile"><h3>Data Import Studio</h3><p>Tải tệp CSV hoặc Excel và kiểm tra cấu trúc giao dịch trước khi phân tích.</p></article>
      <article class="tile"><h3>Data Cleaning Lab</h3><p>Chuẩn hóa, bỏ trùng và xử lý lỗi theo từng bước. Tải bản đã làm sạch của phiên.</p></article>
      <article class="tile"><h3>What-if Analysis</h3><p>Thay đổi hoạt động kinh doanh và so sánh tác động đến lợi nhuận kỳ vọng.</p></article>
      <article class="tile"><h3>Monte Carlo</h3><p>Sinh hàng nghìn lượt giả lập để đo phân phối lợi nhuận và xác suất lỗ.</p></article>
    </div>
    <div class="section-title"><h2>Từ dữ liệu đến quyết định</h2></div>
    <div class="processes">
      <article class="process"><h3>Kiểm tra dữ liệu</h3><p>Đọc dữ liệu thô, xem nguồn lỗi, rồi so sánh chất lượng trước và sau khi làm sạch.</p></article>
      <article class="process"><h3>Kiểm định giả định</h3><p>Dùng mô hình theo tháng để so sánh kịch bản cơ sở với các lựa chọn về giá và chi phí.</p></article>
      <article class="process"><h3>Đo lường bất định</h3><p>Thay đổi nhu cầu, giá vốn và tỷ lệ trả hàng ngẫu nhiên. Đọc P05, P50, P95 và tỷ lệ lỗ.</p></article>
    </div>
    """)
    st.subheader("Dự án học thuật và hướng dẫn sử dụng", anchor=False)
    st.write("NOVA LAB nghiên cứu cách dùng Python để so sánh quyết định kinh doanh trong điều kiện bất định. "
             "Chọn công cụ ở thanh điều hướng; mở thanh bên để chuyển sang chế độ thuyết trình hoặc học tập.")
    st.caption("Công nghệ · Python, Streamlit, pandas, NumPy, Plotly và Jupyter")
    repo_url = repository_url()
    if repo_url:
        st.link_button("GitHub repository", repo_url)
    else:
        st.caption("GitHub repository · Đang chờ địa chỉ kho mã nguồn.")


def save_dashboard_filters():
    st.session_state.dashboard_filters = tuple(st.session_state[key] for key in ("region", "category", "year"))


@st.cache_data(max_entries=32, show_spinner=False)
def dashboard_summary(filters):
    orders = fresh_orders(clean=True)
    return aggregate_dashboard(orders, summarize_orders(orders, *filters))


def aggregate_dashboard(orders, selected):
    monthly = selected.groupby("month")[["net_sales", "gross_profit"]].sum().reset_index()
    categories = selected.groupby("category")["net_sales"].sum().sort_values()
    return (selected["net_sales"].sum(), selected["gross_profit"].sum(), len(selected),
            monthly, categories, selected.drop(columns="month").head(300).copy(), orders.head(20).copy())


def dashboard_csv(filters):
    return summarize_orders(fresh_orders(clean=True), *filters).to_csv(index=False).encode("utf-8-sig")


def dashboard():
    heading("Dữ liệu bán lẻ", "Business Dashboard",
            "Xem doanh thu thuần và lợi nhuận gộp theo tháng, danh mục hoặc vùng kinh doanh.")
    if dataset_unready(need_clean=True):
        return
    custom = ready_data()
    filters = st.session_state.get("dashboard_filters", ("Tất cả", "Tất cả", "Tất cả"))
    dimensions = [
        ("Vùng", "region", REGIONS if custom is None else sorted(custom["region"].unique())),
        ("Danh mục", "category", PRODUCTS if custom is None else sorted(custom["category"].unique())),
        ("Năm", "year", (2024, 2025) if custom is None else sorted(custom["date"].dt.year.unique())),
    ]
    for col, (label, key, domain), default in zip(st.columns(3), dimensions, filters, strict=True):
        options = ["Tất cả", *domain]
        col.selectbox(label, options, index=options.index(default), key=key, on_change=save_dashboard_filters)
    filters = tuple(st.session_state[key] for _, key, _ in dimensions)
    t0 = perf_counter()
    if custom is None:
        total, gross, rows, monthly, categories, preview, inputs = dashboard_summary(filters)
    else:
        total, gross, rows, monthly, categories, preview, inputs = aggregate_dashboard(custom, retail_sales(custom, *filters))
        st.session_state.stage_analyzed = True
    seconds = perf_counter() - t0
    metrics = st.columns(4)
    metrics[0].metric("Doanh thu thuần", money(total))
    metrics[1].metric("Lợi nhuận gộp", money(gross))
    metrics[2].metric("Biên lợi nhuận gộp", f"{gross / total:.1%}" if total else "—")
    metrics[3].metric("Dòng đơn hàng", number(rows))
    chart_grid = st.container(key="dashboard_charts")
    trend, breakdown = chart_grid.columns([3, 2])
    with trend:
        st.subheader("Xu hướng theo tháng", anchor=False)
        figure = go.Figure()
        for field, label in (("net_sales", "Doanh thu"), ("gross_profit", "Lợi nhuận gộp")):
            figure.add_scatter(x=monthly["month"], y=monthly[field] / VND_M, name=label, mode="lines+markers")
        plot(figure, "dashboard_trend", y="Triệu ₫")
    with breakdown:
        st.subheader("Doanh thu theo danh mục", anchor=False)
        figure = go.Figure(go.Bar(y=categories.index, x=categories / VND_M, orientation="h", marker_color=MINT))
        plot(figure, "dashboard_category", x="Triệu ₫")
    if show_details():
        st.subheader("Dòng đơn hàng", anchor=False)
        table(preview, "dashboard_orders")
        st.caption("Xem trước tối đa 300 dòng. CSV bao gồm toàn bộ dữ liệu khớp bộ lọc.")
        export = (lambda: dashboard_csv(filters)) if custom is None else (lambda: safe_csv(retail_sales(custom, *filters)))
        csv_download("Tải dữ liệu đã lọc", export, "dashboard", "dashboard_csv")
    learning("dashboard", inputs, preview, seconds, extra_functions=(retail_sales,) if custom is not None else ())


def cleaning():
    if st.session_state.get("active_dataset"):
        imported_cleaning(navigate)
        return
    heading("Chuẩn bị dữ liệu", "Data Cleaning Lab",
            "Chạy từng bước theo thứ tự và theo dõi số lỗi còn lại trên bản sao trong phiên này.")
    if dataset_unready():
        return
    raw = fresh_orders()
    state = st.session_state
    progress = state.get("clean_progress", 0)
    working = state.get("clean_working", raw)
    for idx, step in enumerate(STEPS):
        with st.expander(f"{'✓ ' if idx < progress else ''}{step}"):
            st.write(STEP_HELP[idx])
    actions = st.columns([2, 1])
    next_label = "Chạy bước tiếp theo" if progress < len(STEPS) else "Đã chạy tất cả các bước"
    if actions[0].button(next_label, type="primary", disabled=progress >= len(STEPS)):
        t0 = perf_counter()
        updated = clean_step(working, STEPS[progress])
        state.clean_history = [*state.get("clean_history", []), {"Bước": STEPS[progress], **audit_orders(updated)}]
        state.clean_seconds = perf_counter() - t0
        state.clean_previous = working.head(20).copy()
        state.clean_working = updated
        state.clean_progress = progress + 1
        st.rerun()
    if actions[1].button("Đặt lại dữ liệu"):
        for key in tuple(state):
            if key.startswith("clean_"):
                del state[key]
        st.rerun()
    st.progress(progress / len(STEPS), text=f"Tiến độ làm sạch · {progress}/{len(STEPS)} bước")
    if progress < len(STEPS):
        st.caption(f"Bước tiếp theo · {STEPS[progress]}")
    original, current = audit_orders(raw), audit_orders(working)
    table(pd.DataFrame([{"Bước": "Dữ liệu thô", **original}, *state.get("clean_history", [])]), "clean_audit", 210)
    st.write(f"**{number(current['Dòng dữ liệu'])} dòng** trong bản hiện tại")
    if show_details():
        table(working.head(250), "clean_preview")
        csv_download("Tải bản hiện tại", lambda: working.to_csv(index=False).encode("utf-8-sig"), "cleaning", "clean_csv")
    learning("cleaning", state.get("clean_previous", raw), working, state.get("clean_seconds"))


def whatif():
    heading("Kinh tế đơn vị · VNĐ/tháng", "What-if Analysis",
            "Xem tác động của giả định về giá, chi phí và nhu cầu lên một tháng kinh doanh.")
    state = st.session_state
    if dataset_unready(need_clean=True):
        return
    presets = dataset_presets()
    preset = st.selectbox("Kịch bản mẫu", tuple(presets), key="whatif_preset")
    profiles = state.setdefault("whatif_profiles", {})
    with st.form(f"whatif_{preset}_{state.get('import_upload_version', 0)}"):
        values = scenario_fields(profiles.get(preset, presets[preset]), granular=bool(state.get("active_dataset")))
        submitted = st.form_submit_button("Tính kịch bản", type="primary")
    if submitted:
        try:
            t0 = perf_counter()
            scenario = Scenario(**values)
            result = economics(scenario)
            seconds = perf_counter() - t0
        except ValueError as exc:
            st.warning(str(exc))
        else:
            profiles[preset] = scenario
            state.whatif_result = (scenario, result, seconds)
    saved = state.setdefault("whatif_saved", {})
    last = state.get("whatif_result")
    if last is None:
        learning("whatif", scenario_frame(presets[preset]))
        return
    scenario, result, seconds = last
    st.subheader("Kết quả kịch bản", anchor=False)
    columns = st.columns(4)
    columns[0].metric("Doanh thu thuần", money(result["revenue"]))
    columns[1].metric("Lợi nhuận hoạt động", money(result["profit"]))
    columns[2].metric("Nhu cầu ước tính", number(result["demand"]))
    columns[3].metric("Đơn vị gửi", number(result["shipped"]))
    flows = go.Figure(go.Waterfall(
        x=["Doanh thu", "Giá vốn", "Logistics", "Marketing", "Vận hành", "Lợi nhuận"],
        y=[result["revenue"] / VND_M, -result["cost_goods"] / VND_M, -result["logistics"] / VND_M,
           -scenario.marketing / VND_M, -scenario.opex / VND_M, 0],
        measure=["relative"] * 5 + ["total"], increasing={"marker": {"color": MINT}},
        decreasing={"marker": {"color": LOSS}}, totals={"marker": {"color": "#213e54"}},
    ))
    plot(flows, "whatif_flows", y="Triệu ₫")
    if st.button("Lưu để so sánh", key="save_whatif", disabled=len(saved) >= 5):
        saved[f"Kịch bản {len(saved) + 1}"] = (scenario, result)
    if saved and st.button("Xóa so sánh What-if"):
        saved.clear()
        st.rerun()
    base = economics(presets["Cơ sở"])
    comparison = [("Cơ sở", presets["Cơ sở"], base), *[(label, *row) for label, row in saved.items()],
                  ("Lần tính gần nhất", scenario, result)]
    output = pd.DataFrame([{"Kịch bản": label, "Giá bán (₫)": item.price, "Doanh thu (₫)": flow["revenue"],
                            "Lợi nhuận (₫)": flow["profit"], "So với cơ sở (₫)": flow["profit"] - base["profit"]}
                           for label, item, flow in comparison])
    st.subheader("So sánh kịch bản", anchor=False)
    table(output.round(0), "whatif_comparison", 215)
    if show_details():
        export = pd.DataFrame([{"scenario": label, **asdict(item), **{f"result_{k}": v for k, v in flow.items()}}
                               for label, item, flow in comparison])
        csv_download("Tải so sánh kịch bản", lambda: export.to_csv(index=False).encode("utf-8-sig"), "what-if", "whatif_csv")
    learning("whatif", scenario_frame(scenario), output, seconds)


def simulation():
    heading("Phân tích rủi ro · VNĐ/tháng", "Monte Carlo Simulation",
            "Tính phân phối lợi nhuận khi nhu cầu, giá vốn và tỷ lệ trả hàng dao động.")
    state = st.session_state
    if dataset_unready(need_clean=True):
        return
    presets = dataset_presets()
    mode = state.mode
    cap = VISITOR_CAP if mode == MODES[0] else CAP
    default_draws = min(cap, 50_000 if mode == MODES[1] else 5_000)
    preset = st.selectbox("Kịch bản mẫu", tuple(presets), key="mc_preset")
    profiles = state.setdefault("mc_profiles", {})
    profile = (mode, preset)
    base, default_n, default_seed = profiles.get(profile, (presets[preset], default_draws, 42))
    recent = state.get("whatif_result")
    use_whatif = bool(recent) and st.checkbox("Dùng tham số What-if gần nhất", key="use_whatif")
    if use_whatif:
        base = recent[0]
    with st.form(f"monte_carlo_{mode}_{preset}_{use_whatif}_{state.get('import_upload_version', 0)}"):
        values = scenario_fields(base, granular=bool(state.get("active_dataset")))
        count_col, seed_col = st.columns(2)
        draws = count_col.number_input("Số lượt mô phỏng", 100, cap, default_n, step=100)
        seed = seed_col.number_input("Seed", 0, 2**32 - 1, default_seed, step=1)
        run = st.form_submit_button("Run Simulation", type="primary")
    if run:
        try:
            scenario = Scenario(**values)
            state.last_simulation = check_request(mode, draws, seed, state.get("last_simulation"))
            with st.spinner("Đang tính mô phỏng…"), GATE.slot() as deadline:
                t0 = perf_counter()
                profit = simulate(scenario, draws, seed, deadline)
                stats = risk_metrics(profit)
                seconds = perf_counter() - t0
            profiles[profile] = (scenario, draws, seed)
            state.mc_result = (scenario, draws, seed, profit, stats, seconds)
        except (AdmissionError, ValueError, TimeoutError) as exc:
            st.warning(str(exc))
        except MemoryError:
            st.warning("Không đủ RAM để tính mô phỏng. Hãy giảm số lượt hoặc thử lại sau.")
    last = state.get("mc_result")
    if last is None:
        st.info("Chọn tham số rồi nhấn Run Simulation để tính một lượt phân tích mới.")
        learning("simulation", scenario_frame(base, draws, seed))
        return
    scenario, n, used_seed, profit, stats, seconds = last
    st.subheader("Kết quả mô phỏng", anchor=False)
    st.caption(f"{n:,} lượt · Seed {used_seed} · Execution Time {seconds * 1000:,.1f} ms")
    metrics = st.columns(4)
    metrics[0].metric("Lợi nhuận trung bình", money(stats["mean"]))
    metrics[1].metric("P05 lợi nhuận", money(stats["p05"]))
    metrics[2].metric("P95 lợi nhuận", money(stats["p95"]))
    metrics[3].metric("Xác suất lỗ giả lập", f"{stats['loss_rate']:.1%}")
    counts, edges = np.histogram(profit / VND_M, bins=35)
    centers = (edges[1:] + edges[:-1]) / 2
    figure = go.Figure(go.Bar(x=centers, y=counts, width=np.diff(edges) * .92,
                               marker_color=[LOSS if center < 0 else MINT for center in centers]))
    if edges[0] <= 0 <= edges[-1]:
        figure.add_vline(x=0, line_dash="dot", line_color=LOSS)
    plot(figure, "mc_histogram", x="Lợi nhuận (triệu ₫)", y="Số lượt")
    saved = state.setdefault("mc_saved", {})
    if st.button("Lưu tóm tắt để so sánh", disabled=len(saved) >= 5):
        saved[f"Kịch bản {len(saved) + 1}"] = (scenario, n, used_seed, stats)
    if saved and st.button("Xóa so sánh Monte Carlo"):
        saved.clear()
        st.rerun()
    comparison = [*saved.items(), ("Lần chạy gần nhất", (scenario, n, used_seed, stats))]
    comparison_data = pd.DataFrame([{"Kịch bản": label, "Số lượt": size, "Seed": s, "P05 (₫)": v["p05"],
                                     "P50 (₫)": v["p50"], "P95 (₫)": v["p95"], "Lỗ (%)": v["loss_rate"] * 100}
                                    for label, (_, size, s, v) in comparison]).round(1)
    st.subheader("So sánh kịch bản", anchor=False)
    table(comparison_data, "simulation_comparison", 220)

    def export_profit():
        return pd.DataFrame({"draw": np.arange(1, n + 1), "profit_vnd": profit}).to_csv(index=False).encode()

    if show_details():
        summary_data = pd.DataFrame([{"scenario": label, "draws": size, "seed": s, **asdict(item), **v}
                                     for label, (item, size, s, v) in comparison])
        csv_download("Tải các lượt mô phỏng", export_profit, "monte-carlo", "mc_csv")
        csv_download("Tải tóm tắt so sánh", lambda: summary_data.to_csv(index=False).encode("utf-8-sig"), "monte-carlo-summary", "mc_summary")
    learning("simulation", scenario_frame(scenario, n, used_seed), pd.DataFrame({"profit_vnd": profit[:20]}), seconds)
    if state.get("active_dataset"):
        with st.expander("Decide · Ghi nhận quyết định"):
            choice = st.radio("Hành động với kịch bản này", ("Theo dõi thêm", "Thử nghiệm nhỏ", "Giữ kịch bản cơ sở"),
                              key="stage_decision_choice")
            if st.button("Lưu quyết định trong phiên"):
                state.stage_decided = choice
                st.rerun()
            if state.get("stage_decided"):
                st.success("Quyết định đã lưu · " + state.stage_decided)


def main():
    st.set_page_config(page_title=PAGE_TITLE, page_icon=str(BRANDS / "favicon-32x32.png"),
                       layout="wide", initial_sidebar_state="collapsed")
    state = st.session_state
    if "session_id" not in state:
        state.session_id = uuid4().hex
    if "route" not in state:
        route = st.query_params.get("module", "home")
        state.route = route if route in PAGES else "home"
        state.navigation = state.route
    st.html(ROOT / "assets/site.css")
    sync_browser_identity()
    with st.sidebar:
        st.html(brand_header(sidebar=True))
        st.title("Chế độ sử dụng", anchor=False)
        mode = st.selectbox("Chế độ", MODES, key="mode")
        if mode == MODES[1]:
            st.checkbox("Chữ lớn", value=True, key="large_text")
            st.checkbox("Ẩn nội dung phụ", value=True, key="compact")
            st.checkbox("Start From Raw Data", key="raw_mode", on_change=change_raw_mode)
            st.button("Reset Presentation Workspace", on_click=reset_session)
        if mode == MODES[2]:
            st.caption("Chọn một module, rồi mở phần mã Python để thực hành và xem dữ liệu của lần chạy.")
            notebook_buttons("sidebar")
        st.caption(NOTICE)
    if mode == MODES[1] and state.get("large_text"):
        st.html("""<style>
        html{font-size:clamp(16px,1.45vw,21px)}
        [data-testid="stMetricValue"]{font-size:clamp(1.2rem,2.25vw,2rem);line-height:1.15}
        </style>""")
    st.html(brand_header())
    st.segmented_control("Điều hướng", list(PAGES), format_func=PAGES.__getitem__, key="navigation",
                         label_visibility="collapsed", on_change=nav_changed)
    indicator = st.container()
    if mode == MODES[1]:
        st.html(FULLSCREEN, unsafe_allow_javascript=True)
    routes = {"home": home, "import": lambda: studio(navigate), "dashboard": dashboard, "cleaning": cleaning,
              "whatif": whatif, "simulation": simulation}
    try:
        routes[state.route]()
    except (OSError, pd.errors.ParserError):
        st.error("Không thể đọc dữ liệu dự án. Hãy tải lại trang hoặc dùng bản offline.")
    with indicator:
        workspace_indicator()
    st.html(f'<footer class="footer-note">NOVA LAB · {NOTICE}</footer>')


if __name__ == "__main__":
    main()
