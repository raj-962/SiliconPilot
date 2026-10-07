#!/usr/bin/env python3
"""SiliconPilot experiment manager.

Examples
--------
  python scripts/run_experiment.py --list                       # show the experiment matrix
  python scripts/run_experiment.py --dry-run --limit 2          # build dirs + run the verification gate only
  python scripts/run_experiment.py --clock 10 --utilization 40 --aspect-ratio 1.0   # ONE full run
  python scripts/run_experiment.py --config config/default.yaml # the whole matrix
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config.generator import generate_experiments          # noqa: E402
from src.config.loader import ConfigError, config_hash, load_config  # noqa: E402
from src.runner.openlane_runner import resolve_openlane, run_experiments  # noqa: E402
from src.runner.status import OK_FOR_BATCH  # noqa: E402


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default="config/default.yaml", help="YAML config (default: %(default)s)")
    p.add_argument("--list", action="store_true", help="print the experiment matrix and exit")
    p.add_argument("--dry-run", action="store_true",
                   help="create experiment folders and run the verification gate, but do not call OpenLane")
    p.add_argument("--skip-verify", action="store_true", help="skip the RTL verification gate (not recommended)")
    p.add_argument("--force", action="store_true", help="rerun experiments that already succeeded")
    p.add_argument("--stretch", action="store_true", help="also include exploration.stretch_clock_periods")
    p.add_argument("--only", nargs="+", metavar="ID_OR_INDEX", help="run only these experiment IDs or 1-based indices")
    p.add_argument("--limit", type=int, help="run only the first N experiments")
    p.add_argument("--variant", nargs="+", help="override exploration.variants")
    p.add_argument("--clock", type=float, help="pin clock period (ns) -> single-value axis")
    p.add_argument("--utilization", type=float, help="pin core utilization (%%)")
    p.add_argument("--aspect-ratio", type=float, help="pin aspect ratio")
    p.add_argument("--timeout", type=int, help="per-experiment OpenLane timeout in seconds")
    return p.parse_args(argv)


def select(experiments, only, limit):
    if only:
        wanted = set(only)
        experiments = [e for e in experiments if e.exp_id in wanted or str(e.index) in wanted]
        if not experiments:
            raise ConfigError(f"--only matched nothing: {sorted(wanted)}")
    if limit is not None:
        experiments = experiments[:limit]
    return experiments


def print_matrix(cfg, experiments) -> None:
    ol = resolve_openlane(cfg)
    print(f"config: {cfg['_source']}   objective: {cfg['optimization']['objective']}   "
          f"config hash: {config_hash(cfg)}")
    print(f"OpenLane: {ol['mode']} -- {ol['note']}\n")
    print(f"{'#':>3}  {'variant':<10} {'clock ns':>8} {'MHz':>7} {'util %':>6} {'aspect':>6}  experiment id")
    for e in experiments:
        print(f"{e.index:>3}  {e.variant:<10} {e.clock_period_ns:>8g} {e.target_mhz:>7g} "
              f"{e.utilization:>6g} {e.aspect_ratio:>6g}  {e.exp_id}")
    print(f"\n{len(experiments)} experiment(s)")


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        cfg = load_config(args.config)
        experiments = select(generate_experiments(
            cfg, include_stretch=args.stretch, clock=args.clock, utilization=args.utilization,
            aspect_ratio=args.aspect_ratio, variants=args.variant), args.only, args.limit)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.list:
        print_matrix(cfg, experiments)
        return 0

    print_matrix(cfg, experiments)
    print()
    results = run_experiments(cfg, experiments, ROOT, dry_run=args.dry_run,
                              skip_verify=args.skip_verify, force=args.force, timeout_s=args.timeout)

    counts: dict[str, int] = {}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
    print("\nsummary: " + ", ".join(f"{n} {s}" for s, n in sorted(counts.items())))
    print("index:   results/processed/run_index.csv")
    if len(results) < len(experiments):
        print(f"\nbatch stopped early: {len(results)} of {len(experiments)} experiments were attempted")
        return 3
    return 0 if all(r.status in OK_FOR_BATCH for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
