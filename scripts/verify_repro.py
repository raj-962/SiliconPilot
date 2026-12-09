#!/usr/bin/env python3
"""Phase 5 reproducibility check for the selected design.

  python scripts/verify_repro.py snapshot            # 1. save the first run's numbers (do this BEFORE the rerun)
  python scripts/run_experiment.py --config config/docker.yaml --only <exp_id> --force   # 2. rerun from scratch
  python scripts/extract_results.py                  # 3. refresh results.csv
  python scripts/verify_repro.py compare             # 4. compare and write results/validation/repro_report.*

The experiment defaults to the top-ranked design for the balanced objective; override with --exp-id.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.analysis.explore import analyse, load_results  # noqa: E402
from src.validation import repro  # noqa: E402

CSV = ROOT / "results" / "processed" / "results.csv"
OUT = ROOT / "results" / "validation"


def gds_for(exp_id):
    hits = sorted((ROOT / "openlane" / "runs" / exp_id).glob("runs/*/results/final/gds/*.gds"))
    return hits[0] if hits else None


def pick(exp_id):
    if exp_id:
        return exp_id
    res = analyse(load_results(CSV), 0.10, 100.0, "balanced")
    if not res["ranked"]:
        sys.exit("no feasible design to check")
    return res["ranked"][0]["exp_id"]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["snapshot", "compare"])
    p.add_argument("--exp-id")
    a = p.parse_args(argv)
    exp_id = pick(a.exp_id)
    if a.action == "snapshot":
        path = repro.snapshot(CSV, exp_id, OUT, gds_for(exp_id))
        print(f"saved first-run numbers for {exp_id}\n  -> {path}\nnow rerun it:\n"
              f"  python3 -u scripts/run_experiment.py --config config/docker.yaml --only {exp_id} --force")
        return 0
    snap = OUT / f"baseline_{exp_id}.json"
    if not snap.exists():
        print(f"no snapshot at {snap}; run 'snapshot' before the rerun", file=sys.stderr)
        return 2
    rep = repro.compare(snap, CSV, gds_for(exp_id))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "repro_report.json").write_text(json.dumps(rep, indent=2))
    (OUT / "repro_report.md").write_text(repro.markdown(rep))
    print(repro.markdown(rep))
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
