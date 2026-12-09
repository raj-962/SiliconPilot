"""SiliconPilot dashboard.  Run:  make dashboard   (or: streamlit run dashboard/app.py)"""
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from src.analysis.explore import WEIGHTS  # noqa: E402
from src.dashboard import charts, data, theme, ui  # noqa: E402

st.set_page_config(page_title="SiliconPilot", page_icon=":material/memory:", layout="wide",
                   initial_sidebar_state="expanded")
T = theme.tokens()
st.markdown(theme.css(T), unsafe_allow_html=True)

OBJECTIVES = {"balanced": "Balance of size, power and speed", "area": "Smallest chip", "timing": "Highest speed"}


@st.cache_data
def get(path: str, max_area: float, min_mhz: float, objective: str, mtime: float):
    return data.load(Path(path)), data.analysis(Path(path), max_area, min_mhz, objective)


def md(html: str) -> None:
    st.markdown(html, unsafe_allow_html=True)


def show(fig) -> None:
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def card(key: str):
    return st.container(key=f"card-{key}")


def mhz(clock_ns: float) -> float:
    return 1000.0 / clock_ns


def yes_no(v, yes="Clean", no="Not clean") -> str:
    if v is None or v != v:
        return "-"
    return yes if bool(v) else no


# ------------------------------------------------------------------ sidebar and data
results_default = str(data.RESULTS)
with st.sidebar:
    md(ui.brand())
    nav_slot = st.container()
    st.divider()
    with st.expander("Data and limits", icon=":material/tune:"):
        path = Path(st.text_input("Results file", results_default))
        max_area = st.number_input("Largest die allowed (mm²)", 0.01, 1.0, 0.10, 0.01)
        min_mhz = st.number_input("Slowest clock allowed (MHz)", 10.0, 300.0, 100.0, 5.0)
        objective = st.selectbox("Pick the best run for", list(OBJECTIVES), format_func=OBJECTIVES.get)

if not path.is_file():
    st.error(f"Results file not found: {path}. In the project folder, run `make extract`, then reload this page.",
             icon=":material/error:")
    st.stop()

df, res = get(str(path), max_area, min_mhz, objective, path.stat().st_mtime)
feasible_ids = {r["exp_id"] for r in res["feasible"]}
pareto_ids = {r["exp_id"] for r in res["pareto"]}
df["feasible"] = df["exp_id"].isin(feasible_ids)
df["pareto"] = df["exp_id"].isin(pareto_ids)
k = data.kpis(df, res)
rec = data.recommended(res)
fin = data.finalists(res)
done = df[df["completed"] == True]  # noqa: E712
updated = datetime.fromtimestamp(path.stat().st_mtime).strftime("%d %b %Y, %H:%M")


def rec_pairs(r: dict) -> list:
    return [("Clock", f"{r['clock_period_ns']:g} ns ({mhz(r['clock_period_ns']):.0f} MHz)"),
            ("Core utilization", f"{r['utilization_target_pct']:g}%"), ("Aspect ratio", f"{r['aspect_ratio']:g}"),
            ("Die area", f"{r['die_area_mm2']:.4f} mm²"), ("Power", f"{r['power_total_mw']:.2f} mW"),
            ("Timing margin", f"{r['setup_slack_ns']:+.2f} ns")]


# ------------------------------------------------------------------ pages
def page_overview():
    md(ui.page_header("Overview", "The whole project on one page: how many chip layouts we built, how many are "
                      "fast enough, and which one we recommend."))
    md(ui.hero(data.verdict(k, rec), "Every layout was produced automatically from the same calculator design, "
               "using different clock speeds and packing settings."))
    md(ui.grid([
        ui.kpi("Layouts built", str(k["completed"]), f"{k['clean']} of {k['completed']} pass the manufacturing checks"),
        ui.kpi("Meet timing", str(k["feasible"]), f"{k['pareto']} of them cannot be beaten on every measure"),
        ui.kpi("Fastest reached", ui.fmt(k["best_fmax"], ".0f"), "whatever clock speed we asked for", "MHz", "g"),
        ui.kpi("Smallest die", ui.fmt(k["min_area"], ".4f"), "at the tightest packing we tried", "mm²", "m"),
    ]))
    left, right = st.columns([3, 2], gap="medium")
    with left:
        with card("over-bar"):
            md(ui.heading("Pass or miss, by clock speed",
                          "Each bar is one clock period. Teal layouts met it; grey layouts are finished but too slow."))
            show(charts.pass_by_clock(df, T))
    with right:
        if rec:
            md(ui.kv_card("Recommended design", rec_pairs(rec)))
            md(f'<div class="sp-p" style="margin-top:12px">Open <b>Recommended design</b> in the menu for the '
               f'reasoning and the faster alternative.</div>')
    md(ui.note("<b class='k'>In plain words.</b> A clock tells the chip how fast to tick. We asked for several speeds. "
               "The tools then built the chip and measured whether it could keep up. Past about "
               f"<b>{ui.fmt(done['fmax_mhz'].median(), '.0f')} MHz</b>, asking for more speed only produced layouts "
               "that were too slow, so the best design sits just below that limit."))


def page_feasibility():
    md(ui.page_header("Feasibility map", "Every combination we tried, laid out as a grid, so you can see at a glance "
                      "which settings work."))
    md(ui.note("<b class='k'>How to read it.</b> Rows are the clock period we asked for (shorter = faster). Columns are "
               "core utilization and aspect ratio. The number in each cell is the <b>setup slack</b> in nanoseconds: "
               "spare time on the slowest path. Positive means the chip keeps up; negative means it does not."))
    with card("feas"):
        md(ui.legend([("Meets timing", T["pass"]), ("Misses timing", T["miss_cell"]),
                      ("Empty cell: that combination was not run", "")]))
        show(charts.feasibility_matrix(df, T))
    md(ui.heading("Why layouts fall short", "Runs that do not meet the limits in the sidebar, with the reason."))
    rows = [{"run": r["clock_period_ns"], "reason": "; ".join(r["why_not"])} for r in res["rows"] if not r["feasible"]]
    by = {}
    for r in res["rows"]:
        if not r["feasible"]:
            by.setdefault("; ".join(r["why_not"]), []).append(f"{r['clock_period_ns']:g} ns")
    if by:
        md(ui.table([{"reason": why, "n": len(v), "clocks": ", ".join(sorted(set(v)))} for why, v in by.items()],
                    [("Reason", "reason", "l"), ("Runs", "n", "r"), ("Clock periods affected", "clocks", "l")]))
    else:
        md(ui.note("Every run meets the limits in the sidebar."))


def page_runs():
    md(ui.page_header("All runs", "Every layout we built, in one table. Filter, sort and download."))
    sort_opts = {"Run order": "index", "Clock period": "clock_period_ns", "Speed reached": "fmax_mhz",
                 "Timing margin": "setup_slack_ns", "Die area": "die_area_mm2", "Power": "power_total_mw"}
    with card("filters"):
        c1, c2, c3, c4 = st.columns([2, 2, 2, 1.4])
        clocks = sorted(df["clock_period_ns"].unique())
        utils = sorted(df["utilization_target_pct"].unique())
        pick_c = c1.multiselect("Clock period (ns)", clocks, clocks, format_func=lambda v: f"{v:g}")
        pick_u = c2.multiselect("Core utilization (%)", utils, utils, format_func=lambda v: f"{v:g}")
        sort_by = c3.selectbox("Sort by", list(sort_opts))
        desc = c4.toggle("Largest first", value=False)
        only = st.toggle("Show only runs that meet the limits")
    view = df[df["clock_period_ns"].isin(pick_c) & df["utilization_target_pct"].isin(pick_u)].copy()
    if only:
        view = view[view["feasible"]]
    col = sort_opts[sort_by]
    if col == "index":
        view = view.reset_index(drop=True)
        view = view.iloc[::-1] if desc else view
    else:
        view = view.sort_values(col, ascending=not desc, na_position="last")
    rows = []
    for _, r in view.iterrows():
        rows.append({
            "run": r["run"], "ok": ui.pill("Yes", "ok") if r["feasible"] else ui.pill("No", "no"),
            "par": ui.pill("Pareto", "gold") if r["pareto"] else "",
            "st": ui.pill("Timing met", "ok") if r["status"] == "success" else
                  ui.pill("Too slow", "no") if r["status"] == "timing_violated" else ui.pill(str(r["status"]), "bad"),
            "f": ui.fmt(r["fmax_mhz"], ".1f"), "s": ui.fmt(r["setup_slack_ns"], "+.2f"),
            "a": ui.fmt(r["die_area_mm2"], ".4f"), "p": ui.fmt(r["power_total_mw"], ".2f"),
            "ant": ui.fmt(r["antenna_violations"], ".0f")})
    md(f'<div class="sp-p">{len(rows)} of {len(df)} runs shown. Each run is named clock period / core utilization / aspect ratio.</div>')
    md(ui.table(rows, [("Run", "run", "l"), ("Meets limits", "ok", "h"),
                       ("Pareto", "par", "h"), ("Result", "st", "h"), ("Speed (MHz)", "f", "r"),
                       ("Margin (ns)", "s", "r"), ("Die (mm²)", "a", "r"), ("Power (mW)", "p", "r"),
                       ("Antenna", "ant", "r")]))
    export = view[["run", "feasible", "pareto", "status", "fmax_mhz", "setup_slack_ns", "die_area_mm2",
                   "power_total_mw", "antenna_violations"]]
    st.download_button("Download this table (CSV)", export.to_csv(index=False), "siliconpilot_runs.csv", "text/csv",
                       icon=":material/download:")
    if len(view):
        md(ui.heading("Run details", "Pick a run to see every measurement, grouped by what it tells you."))
        pick = st.selectbox("Run", view["run"], label_visibility="collapsed")
        r = view[view["run"] == pick].iloc[0]
        md(ui.grid([
            ui.kv_card("Settings", [("Clock period", f"{r['clock_period_ns']:g} ns"), ("Target speed", f"{r['target_mhz']:.0f} MHz"),
                                    ("Core utilization", f"{r['utilization_target_pct']:g}%"),
                                    ("Aspect ratio", f"{r['aspect_ratio']:g}")]),
            ui.kv_card("Timing", [("Margin (setup slack)", ui.fmt(r["setup_slack_ns"], "+.2f") + " ns"),
                                  ("Hold margin", ui.fmt(r["hold_slack_ns"], "+.2f") + " ns"),
                                  ("Speed reached", ui.fmt(r["fmax_mhz"], ".1f") + " MHz")]),
            ui.kv_card("Size", [("Die area", ui.fmt(r["die_area_mm2"], ".4f") + " mm²"),
                                ("Cells after synthesis", ui.fmt(r["synth_cells"], ".0f")),
                                ("Memory cells (flip-flops)", ui.fmt(r["sequential_cells"], ".0f"))]),
            ui.kv_card("Power (estimate)", [("Total", ui.fmt(r["power_total_mw"], ".2f") + " mW"),
                                            ("Switching", ui.fmt(r["power_dynamic_mw"], ".2f") + " mW"),
                                            ("Leakage", ui.fmt(r["power_leakage_nw"], ".1f") + " nW")]),
            ui.kv_card("Manufacturing checks", [("Design rules (DRC)", yes_no(r["drc_clean"])),
                                                ("Layout vs schematic (LVS)", yes_no(r["lvs_clean"])),
                                                ("Antenna violations", ui.fmt(r["antenna_violations"], ".0f")),
                                                ("Wire length", ui.fmt(r["wire_length_um"], ",.0f") + " µm")]),
            ui.kv_card("Run", [("Result", str(r["status"]).replace("_", " ")), ("Build time", ui.fmt(r["runtime_s"], ".0f") + " s"),
                               ("Experiment", str(r["exp_id"]))]),
        ]))


def _span(series: pd.Series) -> tuple:
    return float(series.min()), float(series.max())


def page_tradeoffs():
    md(ui.page_header("Trade-offs", "Speed, power and size pull against each other. Each tab shows one of those "
                      "tensions, with a plain-language takeaway."))
    t1, t2, t3, t4 = st.tabs(["Speed", "Power", "Size", "Size vs power"])
    lo, hi = _span(done["fmax_mhz"])
    with t1:
        md(ui.note("<b class='k'>What it shows.</b> Each dot is one layout. Sideways is the speed we asked for; "
                   "height is the speed it actually reached. A dot on the dotted line reached what we asked."))
        with card("speed"):
            show(charts.speed_wall(df, T))
        md(ui.hero(f"Speed tops out between {lo:.0f} and {hi:.0f} MHz",
                   "However tight the clock, no layout got faster than that. "
                   "Asking for more only makes the layout miss its target."))
    with t2:
        md(ui.note("<b class='k'>What it shows.</b> Power used at each clock period. Grey dots are single layouts; "
                   "the teal line is the average. Power is a software estimate, not a measurement."))
        with card("power"):
            show(charts.power_by_clock(df, T))
        g = done.groupby("clock_period_ns")["power_total_mw"].mean()
        slow, fast = g.loc[g.index.max()], g.loc[g.index.min()]
        md(ui.hero(f"The fastest clock uses {(fast / slow - 1) * 100:.0f}% more power",
                   f"Average power rises from {slow:.1f} mW at {g.index.max():g} ns to {fast:.1f} mW at "
                   f"{g.index.min():g} ns, but speed barely improves."))
    with t3:
        md(ui.note("<b class='k'>What it shows.</b> How big the chip is for each packing setting. "
                   "Core utilization is how full the chip's core area is with cells: fuller means smaller."))
        with card("size"):
            show(charts.area_by_utilization(df, T))
        a = done.groupby("utilization_target_pct")["die_area_mm2"].mean()
        md(ui.hero(f"Tighter packing makes the chip {(1 - a.iloc[-1] / a.iloc[0]) * 100:.0f}% smaller",
                   f"Average die area falls from {a.iloc[0]:.3f} mm² at {a.index[0]:g}% utilization to "
                   f"{a.iloc[-1]:.3f} mm² at {a.index[-1]:g}%. The shape of the die (aspect ratio) barely matters."))
    with t4:
        md(ui.note("<b class='k'>What it shows.</b> Size on one axis, power on the other: the bottom-left corner is "
                   "best. <b>Pareto-optimal</b> layouts cannot be beaten on size, power and speed all at once."))
        with card("pareto"):
            show(charts.pareto(df, pareto_ids, feasible_ids, rec["exp_id"] if rec else None, T))
        md(ui.hero(f"{k['pareto']} of {k['feasible']} feasible layouts are Pareto-optimal",
                   "These are the only ones worth choosing between. The star marks the recommended design."))


def page_recommended():
    md(ui.page_header("Recommended design", "The layout we suggest building, why it wins, and what the faster "
                      "alternative would cost."))
    if not rec:
        md(ui.note("No run meets the limits in the sidebar. Loosen them and the recommendation appears here."))
        return
    md(ui.hero(f"{rec['clock_period_ns']:g} ns clock, {rec['utilization_target_pct']:g}% utilization, "
               f"aspect ratio {rec['aspect_ratio']:g}",
               f"Best run for: {OBJECTIVES[objective].lower()}. Experiment <code>{rec['exp_id']}</code>", gold=True,
               text_html=True))
    md(ui.grid([
        ui.kpi("Clock speed", f"{mhz(rec['clock_period_ns']):.0f}", f"{rec['clock_period_ns']:g} ns period", "MHz"),
        ui.kpi("Die area", f"{rec['die_area_mm2']:.4f}", "smaller is cheaper to make", "mm²", "m"),
        ui.kpi("Power", f"{rec['power_total_mw']:.2f}", "software estimate", "mW", "g"),
        ui.kpi("Timing margin", f"{rec['setup_slack_ns']:+.2f}", f"reaches {rec['fmax_mhz']:.0f} MHz", "ns"),
        ui.kpi("Antenna violations", f"{rec['antenna_violations']:g}", "fewer is better", "", "m"),
    ], min_px=172))
    wa, wp, wf = WEIGHTS[objective]
    why = (f"Every layout that meets the limits gets a score from 0 (best) to 1. Size counts for {wa * 100:.0f}%, "
           f"power for {wp * 100:.0f}% and speed for {wf * 100:.0f}%. This run scored {rec['score']:.2f}, the lowest.")
    left, right = st.columns(2, gap="medium")
    with left:
        md(f'<div class="sp-card"><div class="sp-kvh">Why this one</div><div class="sp-p" style="margin:0">{why}</div></div>')
    with right:
        if len(fin) > 1:
            f = fin[1]
            txt = (f"The fastest layout that still meets timing uses a {f['clock_period_ns']:g} ns clock. It adds "
                   f"{f['mhz_gain']:.0f} MHz, costs {f['power_cost_pct']:.0f}% more power, has "
                   f"{f['antenna_violations']:g} antenna violations and only {f['setup_slack_ns']:+.2f} ns of margin.")
        else:
            txt = "The recommended layout is also the fastest one that meets timing."
        md(f'<div class="sp-card"><div class="sp-kvh">The faster alternative</div><div class="sp-p" style="margin:0">{txt}</div></div>')
    md(ui.heading("Side by side"))
    md(ui.table([{"o": ui.pill(r["label"], "gold" if r["label"] == "Recommended" else "no"), "c": f"{r['clock_period_ns']:g}",
                  "m": f"{mhz(r['clock_period_ns']):.0f}", "a": f"{r['die_area_mm2']:.4f}",
                  "p": f"{r['power_total_mw']:.2f}", "s": f"{r['setup_slack_ns']:+.2f}",
                  "n": f"{r['antenna_violations']:g}"} for r in fin],
                [("Option", "o", "h"), ("Clock (ns)", "c", "r"), ("Speed (MHz)", "m", "r"), ("Die (mm²)", "a", "r"),
                 ("Power (mW)", "p", "r"), ("Margin (ns)", "s", "r"), ("Antenna", "n", "r")]))
    if len(res["ranked"]) > 1:
        md(ui.heading("Next best candidates", "Close runners-up if you want to compare."))
        md(ui.table([{"r": r["exp_id"], "sc": f"{r['score']:.2f}", "a": f"{r['die_area_mm2']:.4f}",
                      "p": f"{r['power_total_mw']:.2f}", "f": f"{r['fmax_mhz']:.1f}"} for r in res["ranked"][1:6]],
                    [("Run", "r", "l"), ("Score (0 is best)", "sc", "r"), ("Die (mm²)", "a", "r"),
                     ("Power (mW)", "p", "r"), ("Speed (MHz)", "f", "r")]))
    md(ui.heading("Layout file"))
    gds = data.gds_for(rec["exp_id"])
    if gds:
        md(f'<div class="sp-p">The finished GDSII file for this run is on this computer: <code>{gds}</code></div>')
        st.download_button("Download GDSII", gds.read_bytes(), gds.name, "application/octet-stream",
                           icon=":material/download:")
    else:
        md('<div class="sp-p">The GDSII file is not on this computer, or the run was trimmed with <code>make slim</code>. '
           'It is normally in <code>openlane/runs/&lt;experiment&gt;/runs/run/results/final/gds/</code>.</div>')


STEPS = [
    ("Write the design", "The calculator is described in Verilog, a language that says what the circuit does."),
    ("Plan the experiments", "A settings file lists the clock speeds and packing options to try. Each combination gets its own folder."),
    ("Check it works", "A self-checking test runs 426 calculations. If any answer is wrong, the run stops before any layout is made."),
    ("Build the layout", "OpenLane turns the design into a physical drawing: it chooses the cells, places them, wires them up and checks the result."),
    ("Measure everything", "Scripts read the reports and record size, speed, power and the manufacturing checks in one table."),
    ("Compare and choose", "We rule out runs that miss the limits, find the best trade-offs and pick one."),
]
TERMS = [
    ("Clock period and MHz", "How long one tick of the chip's clock lasts. A shorter period means a faster chip.", "10 ns = 100 MHz"),
    ("Setup slack (margin)", "Spare time on the slowest path inside the chip. Positive means it keeps up; negative means it does not.", "+1.5 ns is comfortable"),
    ("Core utilization", "How full the chip's core area is with cells. Fuller means a smaller chip but harder wiring.", "50% is half full"),
    ("Aspect ratio", "The shape of the chip: height divided by width.", "1.0 is square"),
    ("Die area", "The size of the finished chip, in square millimetres. Smaller chips cost less.", "0.0557 mm²"),
    ("Speed reached (fmax)", "The fastest clock the finished layout could really run.", "about 117 MHz here"),
    ("GDSII", "The final layout file: the shapes a factory uses to make the chip.", ""),
    ("DRC", "Design rule check. Confirms the drawing follows the factory's manufacturing rules.", ""),
    ("LVS", "Layout versus schematic. Confirms the drawing matches the circuit we intended.", ""),
    ("Antenna violation", "A long wire that could collect charge during manufacturing and harm a transistor. The tools check for it; fewer is better.", ""),
    ("Pareto-optimal", "A run that no other run beats on size, power and speed all at once.", ""),
    ("Typical corner", "The normal manufacturing, voltage and temperature conditions OpenLane uses to judge timing.", ""),
]
PHASES = [
    ("Phase 1: Foundation", "Experiment runner, correctness test and the first real layout.", "Done", "ok"),
    ("Phase 2: Metrics", "Read the reports and build one results table.", "Done", "ok"),
    ("Phase 3: Analysis", "Check limits, find the best trade-offs, draw charts.", "Done", "ok"),
    ("Phase 4: Dashboard", "This app.", "Done", "ok"),
    ("Phase 5: Validation and submission", "Re-run the chosen design to prove it repeats, then write up and package.", "Next", "gold"),
    ("Optional: adder variants", "Try a faster adder design to see if the speed limit moves.", "Optional", "no"),
]


def page_how():
    md(ui.page_header("How it works", "What this project does, the words it uses, and where it stands."))
    p1, p2, p3 = st.tabs(["The pipeline", "Plain-English glossary", "Project phases"])
    with p1:
        md(ui.note("Each experiment passes through the same six steps. A layout is only built if the design passes the "
                   "correctness test first."))
        md('<div style="height:14px"></div>' + ui.grid([ui.step(i, t, d) for i, (t, d) in enumerate(STEPS, 1)], wide=True))
    with p2:
        md(ui.note("Chip design has its own vocabulary. These are the terms used across the dashboard."))
        md(ui.grid([ui.term(n, d, e) for n, d, e in TERMS], wide=True))
    with p3:
        md(ui.note("Five phases, due on <b>31 October 2026</b>."))
        md(ui.grid([f'<div class="sp-card sp-term"><div class="t">{t} {ui.pill(s, kind)}</div><div class="d">{d}</div></div>'
                    for t, d, s, kind in PHASES], wide=True))


pages = {
    "overview": st.Page(page_overview, title="Overview", icon=":material/space_dashboard:", url_path="overview", default=True),
    "feasibility": st.Page(page_feasibility, title="Feasibility map", icon=":material/grid_view:", url_path="feasibility"),
    "runs": st.Page(page_runs, title="All runs", icon=":material/table_rows:", url_path="runs"),
    "tradeoffs": st.Page(page_tradeoffs, title="Trade-offs", icon=":material/insights:", url_path="tradeoffs"),
    "recommended": st.Page(page_recommended, title="Recommended design", icon=":material/verified:", url_path="recommended"),
    "how": st.Page(page_how, title="How it works", icon=":material/menu_book:", url_path="how-it-works"),
}
current = st.navigation(list(pages.values()), position="hidden")
with nav_slot:
    for p in pages.values():
        st.page_link(p)
with st.sidebar:
    st.caption(f"Results updated {updated}")
    st.caption("Light or dark: menu at the top right, Settings, Theme.")
current.run()
