#!/usr/bin/env python3
"""Extract metrics from finished OpenLane runs.

Writes openlane/runs/<id>/metrics.json, a copy in results/raw/<id>.json, and the combined
results/processed/results.csv. Safe to rerun any time, including while a batch is still running.

  python scripts/extract_results.py
  python scripts/extract_results.py --runs-dir openlane/runs --out results/processed/results.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.metrics.extractor import build_results_csv  # noqa: E402


def fmt(value, spec: str = "") -> str:
    return "-" if value is None else format(value, spec)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--runs-dir", type=Path, default=ROOT / "openlane" / "runs")
    p.add_argument("--out", type=Path, default=ROOT / "results" / "processed" / "results.csv")
    p.add_argument("--raw-dir", type=Path, default=ROOT / "results" / "raw")
    args = p.parse_args(argv)

    rows = build_results_csv(args.runs_dir, args.out, args.raw_dir, ROOT)
    if not rows:
        print(f"no finished experiments found in {args.runs_dir}")
        return 1

    print(f"{'#':>2} {'clk ns':>6} {'util':>4} {'asp':>4}  {'status':<19} {'die mm2':>8} {'slack':>6} "
          f"{'fmax':>6} {'met':>5} {'all-corner':>10} {'mW':>6} {'clean':>5}")
    for i, r in enumerate(rows, 1):
        print(f"{i:>2} {fmt(r['clock_period_ns'], 'g'):>6} {fmt(r['utilization_target_pct'], 'g'):>4} "
              f"{fmt(r['aspect_ratio'], 'g'):>4}  {r['status']:<19} {fmt(r['die_area_mm2'], '.4f'):>8} "
              f"{fmt(r['setup_slack_ns'], '.2f'):>6} {fmt(r['fmax_mhz'], '.1f'):>6} "
              f"{fmt(r['timing_met']):>5} {fmt(r['timing_met_all_corners']):>10} "
              f"{fmt(r['power_total_mw'], '.2f'):>6} {fmt(r['physically_clean']):>5}")
    ok = sum(r["status"] == "success" for r in rows)
    tv = sum(r["status"] == "timing_violated" for r in rows)
    bad = len(rows) - ok - tv
    print(f"\n{len(rows)} experiment(s): {ok} success, {tv} completed but timing violated, "
          f"{bad} failed/incomplete  ->  {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
