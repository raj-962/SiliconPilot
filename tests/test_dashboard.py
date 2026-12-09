from pathlib import Path

import pytest

pytest.importorskip("pandas")
from src.dashboard import data  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results" / "processed" / "results.csv"
needs_results = pytest.mark.skipif(not RESULTS.is_file(), reason="no results.csv yet")


@needs_results
def test_kpis_and_recommendation():
    df = data.load(RESULTS)
    res = data.analysis(RESULTS, 0.10, 100.0)
    k = data.kpis(df, res)
    assert k["experiments"] == len(df) and k["completed"] <= k["experiments"]
    assert k["feasible"] == len(res["feasible"]) and k["clean"] <= k["completed"]
    rec = data.recommended(res)
    assert rec["clock_period_ns"] in set(df["clock_period_ns"])
    assert data.table(df).shape[0] == len(df)


def test_no_feasible_gives_no_recommendation():
    assert data.recommended({"ranked": []}) is None
    assert data.gds_for("nope", ROOT / "nonexistent") is None


@needs_results
def test_app_renders_default_page_without_error():
    at = pytest.importorskip("streamlit.testing.v1")
    app = at.AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=60)
    app.run()
    assert not app.exception, app.exception
    assert any("layouts meet timing" in m.value for m in app.markdown)


@needs_results
@pytest.mark.parametrize("mode", ["light", "dark"])
def test_finalists_verdict_and_charts(mode):
    from src.dashboard import charts, theme
    t = theme.tokens(mode)
    df = data.load(RESULTS)
    res = data.analysis(RESULTS, 0.10, 100.0)
    fin = data.finalists(res)
    assert fin[0]["label"] == "Recommended"
    if len(fin) > 1:
        assert fin[1]["clock_period_ns"] <= fin[0]["clock_period_ns"] and "mhz_gain" in fin[1]
    assert "layouts meet timing" in data.verdict(data.kpis(df, res), data.recommended(res))
    assert "No run satisfies" in data.verdict({"feasible": 0, "completed": 3}, None)
    feasible = {r["exp_id"] for r in res["feasible"]}
    pareto = {r["exp_id"] for r in res["pareto"]}
    for fig in (charts.feasibility_matrix(df, t), charts.pass_by_clock(df, t), charts.speed_wall(df, t),
                charts.power_by_clock(df, t), charts.area_by_utilization(df, t),
                charts.pareto(df, pareto, feasible, data.recommended(res)["exp_id"], t)):
        assert len(fig.data) >= 1


def test_theme_tokens_and_css_cover_both_modes():
    from src.dashboard import theme
    assert theme.tokens("dark")["mode"] == "dark" and theme.tokens("light")["mode"] == "light"
    assert theme.tokens("dark")["bg"] != theme.tokens("light")["bg"]
    assert theme.mode() in ("light", "dark")            # no Streamlit session: falls back to light
    assert theme.tokens("dark")["bg"] in theme.css(theme.tokens("dark"))


def contrast(a: str, b: str) -> float:
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_text_contrast_meets_wcag_aa(mode):
    from src.dashboard import theme
    t = theme.tokens(mode)
    for fg, bg in (("ink", "card"), ("muted", "card"), ("muted", "bg"), ("on_pass", "pass"), ("on_miss", "miss_cell"),
                   ("pass", "pass_soft"), ("gold", "gold_soft"), ("muted", "wash")):
        assert contrast(t[fg], t[bg]) >= 4.5, (mode, fg, bg, contrast(t[fg], t[bg]))


def test_ui_escapes_html_and_handles_empty():
    from src.dashboard import ui
    assert "<script>" not in ui.table([{"a": "<script>x</script>"}], [("H", "a", "l")])
    assert "Nothing matches" in ui.table([], [("H", "a", "l")])
    assert ui.fmt(None) == "-" and ui.fmt(float("nan")) == "-" and ui.fmt(1.5, ".1f") == "1.5"
    assert "&lt;" in ui.kpi("<b>", "1")
