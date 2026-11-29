from streamlit.testing.v1 import AppTest

from nova_lab.data import ROOT


def open_module(module):
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
    app.query_params["module"] = module
    app.run()
    assert not app.exception
    return app


def test_home_and_whatif():
    home = open_module("home")
    assert any(button.label == "Bắt đầu trải nghiệm" for button in home.button)
    app = open_module("whatif")
    next(button for button in app.button if button.label == "Tính kịch bản").click().run()
    assert not app.exception
    assert any(metric.label == "Lợi nhuận hoạt động" for metric in app.metric)


def test_independent_sessions_and_simulation():
    first, second = open_module("cleaning"), open_module("cleaning")
    next(button for button in first.button if button.label == "Chạy bước tiếp theo").click().run()
    assert not first.exception
    assert first.session_state["clean_progress"] == 1
    assert "clean_progress" not in second.session_state
    assert first.session_state["session_id"] != second.session_state["session_id"]
    app = open_module("simulation")
    assert "mc_result" not in app.session_state
    next(button for button in app.button if button.label == "Run Simulation").click().run()
    assert not app.exception
    assert app.session_state["mc_result"][1:3] == (5_000, 42)


def test_presentation_cap_presets_and_reset():
    app = open_module("simulation")
    app.selectbox(key="mode").select("Presentation Mode").run()
    count = next(widget for widget in app.number_input if widget.label == "Số lượt mô phỏng")
    assert count.value == 50_000
    count.set_value(100_000)
    next(button for button in app.button if button.label == "Run Simulation").click().run()
    assert not app.exception
    assert app.session_state["mc_result"][1] == 100_000
    next(button for button in app.button if button.label == "Reset Presentation Workspace").click().run()
    assert not app.exception
    assert "mc_result" not in app.session_state
    assert app.session_state["mode"] == "Presentation Mode"
    assert app.session_state["empty_workspace"]
