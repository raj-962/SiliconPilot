#!/usr/bin/env python3
"""Phase 3: feasibility check, Pareto front, ranking and plots from results/processed/results.csv."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analysis.explore import WEIGHTS, analyse, plots, write_csvs  # noqa: E402
from src.config.loader import load_config  # noqa: E402
from src.analysis.explore import load_results  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", default="config/default.yaml")
    p.add_argument("--results", type=Path, default=ROOT / "results" / "processed" / "results.csv")
    p.add_argument("--objective", choices=sorted(WEIGHTS))
    p.add_argument("--max-area", type=float, help="override constraints.max_area_mm2")
    p.add_argument("--min-mhz", type=float, help="override constraints.min_frequency_mhz")
    p.add_argument("--no-plots", action="store_true")
    a = p.parse_args(argv)

    cfg = load_config(a.config)
    max_area = a.max_area if a.max_area is not None else cfg["constraints"]["max_area_mm2"]
    min_mhz = a.min_mhz if a.min_mhz is not None else cfg["constraints"]["min_frequency_mhz"]
    objective = a.objective or cfg["optimization"]["objective"]
    rows = load_results(a.results)
    res = analyse(rows, max_area, min_mhz, objective)

    print(f"constraints: die area <= {max_area:g} mm2, fmax >= {min_mhz:g} MHz, objective = {objective}\n")
    print(f"{len(rows)} experiments, {sum(r['completed'] is True for r in rows)} completed, "
          f"{len(res['feasible'])} feasible, {len(res['pareto'])} Pareto-optimal\n")
    for r in rows:
        mark = "FEASIBLE" if r["feasible"] else "no      "
        why = "" if r["feasible"] else "  <- " + "; ".join(r["why_not"])
        print(f" {r['clock_period_ns']:>4g} ns u{r['utilization_target_pct']:>2g} a{r['aspect_ratio']:<3g} {mark}{why}")
    w, ac = res["wall"], res["all_corner"]
    if w:
        print(f"\nspeed wall: best typical-corner fmax {w['best_fmax_mhz']} MHz (period {w['min_period_ns']} ns); "
              f"all runs fall in {w['fmax_range_mhz'][0]:.0f}-{w['fmax_range_mhz'][1]:.0f} MHz; "
              f"tightest clock that met timing: {w['tightest_met_clock_ns']} ns")
    if ac:
        print(f"worst corner: {ac['runs_meeting_all_corners']}/{ac['of']} runs meet timing; "
              f"worst-corner fmax {ac['worst_corner_fmax_mhz'][0]:.0f}-{ac['worst_corner_fmax_mhz'][1]:.0f} MHz")
    if res["ranked"]:
        print("\ntop candidates (score 0 = best):")
        for i, r in enumerate(res["ranked"][:5], 1):
            print(f" {i}. {r['exp_id']}  score {r['score']}  die {r['die_area_mm2']:.4f} mm2  "
                  f"{r['power_total_mw']:.2f} mW  fmax {r['fmax_mhz']:.1f} MHz  antenna {r['antenna_violations']:g}")
    out = ROOT / "results" / "processed"
    write_csvs(res, out)
    print(f"\nwrote {out / 'feasibility.csv'} and {out / 'ranking.csv'}")
    if not a.no_plots:
        made = plots(res, ROOT / "results" / "plots")
        print("plots: " + (", ".join(str(m.relative_to(ROOT)) for m in made) if made
                           else "skipped (pip install matplotlib)"))
    return 0 if res["feasible"] else 2


if __name__ == "__main__":
    sys.exit(main())
