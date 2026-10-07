#!/usr/bin/env python3
"""Free disk space by deleting intermediate files of finished, already-measured experiments.

Shows what would be freed by default; add --yes to actually delete. Keeps logs/, reports/,
metrics, status, config and results/final (the GDSII). Failed runs are never touched.

  python scripts/slim_runs.py          # preview
  python scripts/slim_runs.py --yes    # delete
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.runner.slim import slim_runs  # noqa: E402


def gb(n: float) -> str:
    return f"{n / 1e9:.2f} GB" if n >= 1e8 else f"{n / 1e6:.0f} MB"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--runs-dir", type=Path, default=ROOT / "openlane" / "runs")
    p.add_argument("--yes", action="store_true", help="really delete (default is a preview)")
    args = p.parse_args(argv)

    report = slim_runs(args.runs_dir, apply=args.yes)
    total = 0
    for r in report:
        if r["skipped_reason"]:
            print(f"  skip   {r['exp_id']}: {r['skipped_reason']}")
        else:
            total += r["bytes"]
            print(f"  {'freed' if args.yes else 'would free':<10} {gb(r['bytes']):>9}  {r['exp_id']}")
    free = shutil.disk_usage(args.runs_dir).free if args.runs_dir.exists() else 0
    verb = "freed" if args.yes else "would be freed"
    print(f"\n{gb(total)} {verb}. Free disk space now: {gb(free)}.")
    if not args.yes and total:
        print("Run again with --yes to delete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
