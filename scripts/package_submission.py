#!/usr/bin/env python3
"""Build dist/siliconpilot_submission.zip: code, config, RTL, results, plots, validation report,
the chosen design's GDSII/DEF/LEF/netlist, and a SHA-256 manifest.

  python scripts/package_submission.py            # selected design = top balanced ranking
  python scripts/package_submission.py --exp-id calculator_baseline_c10_u50_a1_b20999
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.verify_repro import CSV, pick  # noqa: E402
from src.validation.package import build  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--exp-id")
    p.add_argument("--runs-dir", type=Path, default=ROOT / "openlane" / "runs")
    p.add_argument("--out", type=Path, default=ROOT / "dist" / "siliconpilot_submission.zip")
    a = p.parse_args(argv)
    exp_id = pick(a.exp_id)
    m = build(ROOT, a.runs_dir, exp_id, a.out)
    print(f"selected design : {exp_id}")
    print(f"files packed    : {len(m['files'])}   zip size: {m['zip_bytes'] / 1e6:.2f} MB")
    print(f"GDSII included  : {'yes' if m['has_gds'] else 'NO - run from the machine that has openlane/runs'}")
    print(f"repro report    : {'yes' if m['has_repro_report'] else 'NO - run scripts/verify_repro.py compare first'}")
    print(f"written to      : {a.out}")
    return 0 if m["has_gds"] and m["has_repro_report"] else 1


if __name__ == "__main__":
    sys.exit(main())
