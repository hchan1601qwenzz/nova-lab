"""Presentation and education components shared by NOVA LAB pages."""

from dataclasses import asdict
from inspect import getsource

import pandas as pd
import streamlit as st

from nova_lab.data import (
    ROOT,
    audit_orders,
    clean_orders,
    clean_step,
    read_orders,
    summarize_orders,
)
from nova_lab.lessons import WALKTHROUGHS
from nova_lab.model import (
    RANGES,
    Scenario,
    economics,
    risk_metrics,
    simulate,
    validate_run,
)

MINT = "#126f5d"
SECONDARY = "#426a9b"
LOSS = "#b34f48"
VND_M = 1_000_000
NOTICE = "Dữ liệu kinh doanh giả lập phục vụ học thuật. Kết quả chưa được xác thực bằng dữ liệu thị trường thực tế."
FIELDS = {
    "price": ("Giá bán / đơn vị (₫)", 5_000),
    "elasticity": ("Độ co giãn cầu theo giá", .1),
    "marketing": ("Ngân sách marketing / tháng (₫)", 1_000_000),
    "market_demand": ("Nhu cầu cơ sở / tháng (đơn vị)", 100),
    "competitor_price": ("Giá đối thủ / đơn vị (₫)", 5_000),
    "unit_cost": ("Giá vốn / đơn vị (₫)", 1_000),
    "logistics": ("Logistics / đơn vị gửi (₫)", 1_000),
    "return_rate": ("Tỷ lệ hàng trả lại (%)", .5),
    "opex": ("Chi phí vận hành / tháng (₫)", 5_000_000),
    "capacity": ("Công suất tồn kho / tháng (đơn vị)", 100),
}
ASSUMPTIONS = {
    "Cơ sở": Scenario(),
    "Mở rộng thị trường": Scenario(price=235_000, marketing=55_000_000, market_demand=3_750, capacity=5_200),
    "Áp lực chi phí": Scenario(unit_cost=137_000, logistics=24_000, return_rate=.10, opex=220_000_000),
}
STEP_HELP = (
    "Ép kiểu ngày và số. Bỏ khoảng trắng, chuẩn hóa cách viết danh mục.",
    "Giữ lần xuất hiện đầu tiên của mỗi order_id để tránh tính trùng doanh thu.",
    "Bù giá bán và giá vốn bằng trung vị cùng danh mục, sau đó bỏ dòng còn thiếu trường bắt buộc.",
    "Giữ đúng vùng và danh mục. Kiểm tra số lượng dương, khoảng hàng trả và giá dương.",
)


@st.cache_data(max_entries=2, show_spinner=False)
def fresh_orders(clean=False):
    base = read_orders()
    return clean_orders(base) if clean else base


@st.cache_data(max_entries=1, show_spinner=False)
def landing_months():
    orders = summarize_orders(fresh_orders(clean=True))
    return orders.groupby("month")["net_sales"].sum()


def money(amount):
    return f"{amount / VND_M:,.1f} tr ₫"


def number(value):
    return f"{value:,.0f}"


def heading(tag, title, description):
    st.html(f'<div class="section-tag">{tag}</div>')
    st.title(title, anchor=False)
    st.write(description)


def plot(figure, key, x="", y="", height=325):
    figure.update_layout(
        height=height, margin=dict(l=10, r=12, t=15, b=10),
        colorway=[MINT, SECONDARY, LOSS], paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
        font=dict(color="#263c47", size=15 if st.session_state.get("large_text") else 12),
        legend=dict(orientation="h", y=-.24), separators=".,",
        xaxis_title=x, yaxis_title=y,
    )
    figure.update_xaxes(showgrid=False, automargin=True)
    figure.update_yaxes(gridcolor="#e5eeeb", zerolinecolor="#c0cfcc", automargin=True)
    st.plotly_chart(figure, width="stretch", theme=None, key=key, config={"displaylogo": False, "scrollZoom": False})


def table(frame, key, height=247):
    st.dataframe(frame, hide_index=True, width="stretch", height=height, key=key)


def csv_download(label, data, name, key):
    session_tag = st.session_state.session_id
    st.download_button(label, data, f"{name}-{session_tag}.csv", "text/csv", key=key, on_click="ignore")


def scenario_fields(scenario, granular=False):
    values = {}
    columns = st.columns(2)
    for index, (field, (label, step)) in enumerate(FIELDS.items()):
        low, high = RANGES[field]
        value = getattr(scenario, field)
        if field == "return_rate":
            values[field] = columns[index % 2].slider(
                label, 0.0, high * 100, round(value * 100, 2), .01 if granular else step,
                format="%.2f%%" if granular else "%.1f%%",
            ) / 100
            continue
        cast = float if field == "elasticity" else int
        values[field] = columns[index % 2].number_input(
            label, cast(low), cast(high), cast(value), step=1 if granular and cast is int else step,
        )
    return values


def scenario_frame(scenario, draws=None, seed=None):
    items = []
    for field, value in asdict(scenario).items():
        adjusted = value * 100 if field == "return_rate" else value
        items.append({"Tham số": FIELDS[field][0], "Giá trị": f"{adjusted:g}"})
    if draws is not None:
        items += [{"Tham số": "Số lượt", "Giá trị": str(draws)}, {"Tham số": "Seed", "Giá trị": str(seed)}]
    return pd.DataFrame(items)


LESSONS = {
    "dashboard": (
        (summarize_orders,),
        "Lọc vùng, danh mục và năm. Trừ hàng trả khỏi đơn vị gửi. Nhân số đơn vị giữ lại với giá bán hoặc chênh lệch giá–vốn.",
        "Dashboard dùng doanh thu thuần và lợi nhuận gộp theo dòng đơn đã làm sạch. Chỉ số này chưa trừ logistics, marketing và chi phí vận hành.",
    ),
    "cleaning": (
        (clean_step, audit_orders),
        " ".join(STEP_HELP),
        "Áp dụng bốn bước theo thứ tự. Đối chiếu số dòng và lỗi trước/sau mỗi lần chạy để thấy các quyết định làm sạch ảnh hưởng đến dữ liệu.",
    ),
    "whatif": (
        (Scenario, economics),
        "Ước lượng nhu cầu qua lũy thừa giá và giá đối thủ cùng hiệu ứng marketing căn bậc hai. Giới hạn đơn gửi bằng tồn kho, trừ hàng trả, sau đó tính doanh thu, giá vốn và các chi phí.",
        "Các phép tính theo tháng. Giá đối thủ có độ co giãn chéo 0,35. Hàng hoàn giả định thu hồi đầy đủ giá vốn. Logistics tính trên mọi đơn vị gửi. Số lượng kỳ vọng được giữ ở dạng thập phân trong công thức.",
    ),
    "simulation": (
        (economics, validate_run, simulate, risk_metrics),
        "Từ seed, sinh ba nhiễu chuẩn độc lập cho mỗi lượt. Giới hạn nhiễu, chạy mô hình theo batch, rồi tính phân vị lợi nhuận và tỷ lệ lượt bị lỗ.",
        "Độ lệch chuẩn giả định là 18% cho nhu cầu, 8% cho giá vốn và 2,5 điểm phần trăm cho tỷ lệ trả hàng. Hệ số nhu cầu và giá vốn giới hạn 0–2, tỷ lệ trả giới hạn 0–85%. P05/P95 là phân vị của các lượt giả lập.",
    ),
}


def notebook_buttons(key):
    st.download_button("Tải Jupyter Notebook", (ROOT / "notebooks/lab.ipynb").read_bytes,
                       "NOVA-LAB.ipynb", "application/x-ipynb+json", key=f"nb_{key}", on_click="ignore")
    st.download_button("Tải dữ liệu mẫu CSV", (ROOT / "data/sample_orders.csv").read_bytes,
                       "sample_orders.csv", "text/csv", key=f"sample_{key}", on_click="ignore")


def learning(module, inputs=None, outputs=None, seconds=None, extra_functions=()):
    functions, explanation, methodology = LESSONS[module]
    is_learning = st.session_state.mode == "Learning Mode"
    detail = st.expander("Mã Python, dữ liệu và phương pháp", expanded=is_learning,
                         key=f"details_{module}", on_change="rerun")
    if not detail.open:
        return
    with detail:
        code, algorithm, input_tab, output_tab, notes = st.tabs([
            "View Python Code", "Explain Algorithm", "Input Data", "Output Data", "Methodology",
        ], key=f"lesson_{module}", on_change="rerun")
        if code.open:
            with code:
                for function in (*extra_functions, *functions):
                    st.code(getsource(function), language="python", line_numbers=True)
                if is_learning:
                    notebook_buttons(module)
        if algorithm.open:
            with algorithm:
                st.write(explanation)
                for function in functions:
                    st.markdown(f"**`{function.__name__}`**")
                    for lines, note in WALKTHROUGHS[function.__name__].items():
                        st.markdown(f"- Dòng {lines} · {note}")
        if input_tab.open:
            with input_tab:
                if inputs is not None:
                    table(inputs.head(20), f"input_{module}")
                else:
                    st.caption("Chạy công cụ để xem dữ liệu đầu vào của lần chạy.")
        if output_tab.open:
            with output_tab:
                if outputs is not None:
                    table(outputs.head(20), f"output_{module}")
                else:
                    st.caption("Chạy công cụ để xem dữ liệu đầu ra.")
        if notes.open:
            with notes:
                st.write(methodology)
        st.caption(f"Execution Time · {seconds * 1000:,.1f} ms" if seconds is not None else "Execution Time · Chưa chạy")


FULLSCREEN = """
<button type="button" class="fullscreen" id="nova-fullscreen" aria-pressed="false">Toàn màn hình</button>
<span role="status" id="fullscreen-help"></span>
<script>
(() => {
  const button = document.getElementById('nova-fullscreen');
  const message = document.getElementById('fullscreen-help');
  button.addEventListener('click', async () => {
    message.textContent = '';
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
        button.setAttribute('aria-pressed', 'false');
      } else if (document.documentElement.requestFullscreen) {
        await document.documentElement.requestFullscreen();
        button.setAttribute('aria-pressed', 'true');
      } else if (document.documentElement.webkitRequestFullscreen) {
        document.documentElement.webkitRequestFullscreen();
      }
      else { throw new Error(); }
    } catch (_) { message.textContent = 'Mở toàn màn hình từ menu của trình duyệt.'; }
  });
})();
</script>
"""
