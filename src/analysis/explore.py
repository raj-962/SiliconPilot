"""Phase 3: feasibility, Pareto front and recommendation from results/processed/results.csv.

Pure standard library (csv), so it runs anywhere; plots are optional (matplotlib).

Terms
  completed   the flow produced a layout (GDSII) and was measured
  timing_ok   OpenLane's own verdict: setup met at the typical corner (timing_met)
  clean       DRC and LVS clean
  feasible    completed AND clean AND timing_ok AND die area <= constraints.max_area_mm2
              AND achieved frequency >= constraints.min_frequency_mhz
  achieved    fmax_mhz = 1000 / (clock - setup slack), the speed the layout really reaches
Pareto objectives (all among feasible runs): minimise die area, minimise power, maximise fmax.
"""
from __future__ import annotations

import csv
from pathlib import Path

NUMERIC = ("clock_period_ns", "target_mhz", "utilization_target_pct", "aspect_ratio", "die_area_mm2",
           "setup_slack_ns", "fmax_mhz", "worst_corner_setup_slack_ns", "fmax_worst_corner_mhz",
           "power_total_mw", "antenna_violations", "runtime_s", "wire_length_um")
BOOLS = ("completed", "timing_met", "timing_met_all_corners", "physically_clean", "drc_clean", "lvs_clean")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _bool(v):
    return {"True": True, "False": False}.get(v)


def load_results(path: Path) -> list[dict]:
    rows = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            for k in NUMERIC:
                r[k] = _num(r.get(k))
            for k in BOOLS:
                r[k] = _bool(r.get(k))
            rows.append(r)
    return rows


def classify(row: dict, max_area_mm2: float, min_mhz: float) -> tuple[bool, list[str]]:
    """Return (feasible, reasons it is not)."""
    why = []
    if not row["completed"]:
        why.append("flow did not finish")
    else:
        if row["physically_clean"] is not True:
            why.append("DRC/LVS not clean")
        if row["timing_met"] is not True:
            why.append(f"setup violated at typical corner ({row['setup_slack_ns']:+.2f} ns)")
        if row["die_area_mm2"] is not None and row["die_area_mm2"] > max_area_mm2:
            why.append(f"die area {row['die_area_mm2']:.4f} mm2 > {max_area_mm2:g}")
        if row["fmax_mhz"] is not None and row["fmax_mhz"] < min_mhz:
            why.append(f"fmax {row['fmax_mhz']:.0f} MHz < required {min_mhz:g}")
    return not why, why


def dominates(a: dict, b: dict) -> bool:
    """a dominates b: no worse on area, power and fmax, and strictly better on at least one."""
    ka = (a["die_area_mm2"], a["power_total_mw"], -a["fmax_mhz"])
    kb = (b["die_area_mm2"], b["power_total_mw"], -b["fmax_mhz"])
    return all(x <= y for x, y in zip(ka, kb)) and any(x < y for x, y in zip(ka, kb))


def pareto_front(rows: list[dict]) -> list[dict]:
    usable = [r for r in rows if None not in (r["die_area_mm2"], r["power_total_mw"], r["fmax_mhz"])]
    return [r for r in usable if not any(dominates(o, r) for o in usable if o is not r)]


WEIGHTS = {"area": (0.7, 0.2, 0.1), "timing": (0.1, 0.2, 0.7), "balanced": (0.4, 0.3, 0.3)}


def rank(rows: list[dict], objective: str = "balanced") -> list[dict]:
    """Rank rows by a weighted min-max score (0 = best) over (area, power, -fmax)."""
    if not rows:
        return []
    wa, wp, wf = WEIGHTS[objective]
    def span(key):
        vals = [r[key] for r in rows]
        lo, hi = min(vals), max(vals)
        return lo, (hi - lo) or 1.0
    (alo, asp), (plo, psp), (flo, fsp) = span("die_area_mm2"), span("power_total_mw"), span("fmax_mhz")
    for r in rows:
        r["score"] = round(wa * (r["die_area_mm2"] - alo) / asp + wp * (r["power_total_mw"] - plo) / psp
                           + wf * (flo + fsp - r["fmax_mhz"]) / fsp, 4)
    return sorted(rows, key=lambda r: r["score"])


def clock_wall(rows: list[dict]) -> dict:
    """Where does the design stop getting faster? Uses the typical-corner fmax of every finished run."""
    done = [r for r in rows if r["fmax_mhz"]]
    if not done:
        return {}
    best = max(done, key=lambda r: r["fmax_mhz"])
    ok = [r for r in done if r["timing_met"]]
    return {"best_fmax_mhz": best["fmax_mhz"], "min_period_ns": round(1000 / best["fmax_mhz"], 2),
            "fmax_range_mhz": (min(r["fmax_mhz"] for r in done), max(r["fmax_mhz"] for r in done)),
            "tightest_met_clock_ns": min((r["clock_period_ns"] for r in ok), default=None)}


def all_corner_summary(rows: list[dict]) -> dict:
    done = [r for r in rows if r["fmax_worst_corner_mhz"]]
    if not done:
        return {}
    return {"runs_meeting_all_corners": sum(1 for r in done if r["timing_met_all_corners"]),
            "of": len(done),
            "worst_corner_fmax_mhz": (min(r["fmax_worst_corner_mhz"] for r in done),
                                      max(r["fmax_worst_corner_mhz"] for r in done))}


def analyse(rows: list[dict], max_area_mm2: float, min_mhz: float, objective: str = "balanced") -> dict:
    for r in rows:
        r["feasible"], r["why_not"] = classify(r, max_area_mm2, min_mhz)
    feasible = [r for r in rows if r["feasible"]]
    front = pareto_front(feasible)
    ranked = rank([dict(r) for r in feasible], objective)
    return {"rows": rows, "feasible": feasible, "pareto": front, "ranked": ranked,
            "wall": clock_wall(rows), "all_corner": all_corner_summary(rows)}


def write_csvs(res: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    pareto_ids = {r["exp_id"] for r in res["pareto"]}
    with open(out_dir / "feasibility.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["exp_id", "clock_ns", "util_pct", "aspect", "feasible", "pareto", "why_not"])
        for r in res["rows"]:
            w.writerow([r["exp_id"], r["clock_period_ns"], r["utilization_target_pct"], r["aspect_ratio"],
                        r["feasible"], r["exp_id"] in pareto_ids, "; ".join(r["why_not"])])
    with open(out_dir / "ranking.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["rank", "score", "exp_id", "clock_ns", "util_pct", "aspect", "die_mm2", "power_mw",
                    "fmax_mhz", "slack_ns", "antenna"])
        for i, r in enumerate(res["ranked"], 1):
            w.writerow([i, r["score"], r["exp_id"], r["clock_period_ns"], r["utilization_target_pct"],
                        r["aspect_ratio"], r["die_area_mm2"], r["power_total_mw"], r["fmax_mhz"],
                        r["setup_slack_ns"], r["antenna_violations"]])


def plots(res: dict, out_dir: Path) -> list[Path]:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return []
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = [r for r in res["rows"] if r["completed"] and r["fmax_mhz"]]
    pareto_ids = {r["exp_id"] for r in res["pareto"]}
    colors = {10.0: "#2a9d8f", 8.0: "#e9c46a", 6.0: "#e76f51"}
    made = []

    fig, ax = plt.subplots(figsize=(7, 4.5))
    for clk in sorted({r["clock_period_ns"] for r in rows}, reverse=True):
        pts = [r for r in rows if r["clock_period_ns"] == clk]
        ax.scatter([r["die_area_mm2"] * 1000 for r in pts], [r["power_total_mw"] for r in pts],
                   s=[140 if r["exp_id"] in pareto_ids else 60 for r in pts], c=colors.get(clk, "#555"),
                   edgecolor=["black" if r["exp_id"] in pareto_ids else "none" for r in pts],
                   label=f"{clk:g} ns clock ({1000 / clk:.0f} MHz)")
    ax.set_xlabel("die area (mm² × 1000)"); ax.set_ylabel("power (mW)")
    ax.set_title("Area vs power  (black ring = Pareto-optimal and feasible)")
    ax.legend(); ax.grid(alpha=.3); fig.tight_layout()
    p = out_dir / "area_vs_power.png"; fig.savefig(p, dpi=150); plt.close(fig); made.append(p)

    fig, ax = plt.subplots(figsize=(7, 4.5))
    xs = sorted({r["clock_period_ns"] for r in rows})
    ax.plot([1000 / x for x in xs], [1000 / x for x in xs], "--", c="grey", label="ideal: reaches the target")
    ax.scatter([r["target_mhz"] for r in rows], [r["fmax_mhz"] for r in rows], c="#264653", s=50,
               label="typical corner (OpenLane verdict)")
    wc = [r for r in rows if r["fmax_worst_corner_mhz"]]
    ax.scatter([r["target_mhz"] for r in wc], [r["fmax_worst_corner_mhz"] for r in wc], c="#e76f51", marker="s",
               s=40, label="worst corner (slow, hot, low voltage)")
    ax.set_xlabel("target frequency (MHz)"); ax.set_ylabel("achieved fmax (MHz)")
    ax.set_title("The speed wall: asking for more MHz does not give more MHz")
    ax.legend(); ax.grid(alpha=.3); fig.tight_layout()
    p = out_dir / "speed_wall.png"; fig.savefig(p, dpi=150); plt.close(fig); made.append(p)

    fig, ax = plt.subplots(figsize=(7, 4.5))
    for clk in sorted({r["clock_period_ns"] for r in rows}, reverse=True):
        pts = sorted([r for r in rows if r["clock_period_ns"] == clk and r["aspect_ratio"] == 1.0],
                     key=lambda r: r["utilization_target_pct"])
        ax.plot([r["utilization_target_pct"] for r in pts], [r["die_area_mm2"] * 1000 for r in pts], "o-",
                c=colors.get(clk, "#555"), label=f"{clk:g} ns")
    ax.set_xlabel("core utilization (%)"); ax.set_ylabel("die area (mm² × 1000)")
    ax.set_title("Higher utilization = smaller chip (aspect ratio 1.0)")
    ax.legend(); ax.grid(alpha=.3); fig.tight_layout()
    p = out_dir / "area_vs_utilization.png"; fig.savefig(p, dpi=150); plt.close(fig); made.append(p)
    return made
