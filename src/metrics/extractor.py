"""Collect per-experiment metrics into metrics.json and one combined results.csv.

Failed and partial runs are kept as data: every metric the run did not produce is null and the
reason is recorded, so a failed experiment still appears (with its status) in results.csv.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from src.config.loader import REPO_ROOT
from src.runner.status import COMPLETED, refine_status

from .area import extract_area
from .common import find_run_dir, load_openlane_metrics
from .physical import extract_physical
from .power import extract_power
from .timing import extract_timing

SCHEMA_VERSION = 1

RESULT_COLUMNS = [
    # identity
    "exp_id", "design", "variant", "clock_period_ns", "target_mhz", "utilization_target_pct",
    "aspect_ratio",
    # outcome
    "status", "completed", "reason", "flow_status", "runtime_s",
    # area
    "die_area_mm2", "core_area_um2", "synth_area_um2", "placed_cell_area_um2",
    "utilization_placed_pct", "synth_cells", "sequential_cells",
    # timing (typical corner = OpenLane's own verdict)
    "timing_stage", "setup_slack_ns", "hold_slack_ns", "wns_ns", "tns_ns", "fmax_mhz",
    "timing_met", "hold_met",
    # timing (worst of fast/slow/typical corners)
    "worst_corner_setup_slack_ns", "worst_corner_wns_ns", "worst_corner_tns_ns",
    "fmax_worst_corner_mhz", "timing_met_all_corners",
    # power (vectorless estimate)
    "power_total_mw", "power_dynamic_mw", "power_leakage_nw",
    # physical verification
    "routing_drc_violations", "magic_drc_violations", "lvs_errors", "antenna_violations",
    "drc_clean", "lvs_clean", "physically_clean", "wire_length_um", "vias",
    # reproducibility
    "git_commit", "created_utc", "n_parse_warnings",
]


def _load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def extract_experiment(exp_dir: Path) -> dict:
    """Build the full metrics record for one experiment directory."""
    exp_dir = Path(exp_dir)
    refine_status(exp_dir)        # e.g. old 'failed_openlane' timing-only runs -> 'timing_violated'
    exp = _load_json(exp_dir / "experiment.json")
    status = _load_json(exp_dir / "status.json")
    meta = _load_json(exp_dir / "metadata.json")
    run_dir = find_run_dir(exp_dir)
    m = load_openlane_metrics(run_dir)
    warnings: list[str] = []

    if not exp:
        warnings.append("experiment.json missing")
    if run_dir is None and status.get("status") == "success":
        warnings.append("status says success but no OpenLane run directory found")

    record = {
        "schema_version": SCHEMA_VERSION,
        "experiment": {
            "exp_id": exp.get("exp_id", exp_dir.name),
            "index": exp.get("index"),
            "design": exp.get("design"),
            "variant": exp.get("variant"),
            "clock_period_ns": exp.get("clock_period_ns"),
            "target_mhz": exp.get("target_mhz"),
            "utilization_target_pct": exp.get("utilization"),
            "aspect_ratio": exp.get("aspect_ratio"),
            "pdk": exp.get("pdk"),
            "std_cell_library": exp.get("std_cell_library"),
        },
        "run": {
            "status": status.get("status", "unknown"),
            "reason": status.get("reason", ""),
            "runtime_s": status.get("runtime_s"),
            "gds": status.get("gds"),
            "stages": status.get("stages", []),
            "git_commit": (meta.get("git") or {}).get("commit"),
            "git_dirty": (meta.get("git") or {}).get("dirty"),
            "config_hash": meta.get("config_hash"),
            "created_utc": meta.get("created_utc"),
            "tools": meta.get("tools"),
        },
        "area": extract_area(run_dir, m, exp.get("utilization"), warnings),
        "timing": extract_timing(run_dir, exp.get("clock_period_ns"), m, warnings),
        "power": extract_power(run_dir, warnings),
        "physical": extract_physical(run_dir, m, warnings),
    }
    record["run"]["flow_status"] = record["physical"].pop("flow_status")
    record["parse_warnings"] = warnings
    return record


def flatten(record: dict) -> dict:
    """One flat row (RESULT_COLUMNS) for results.csv."""
    e, r, a, t, p, ph = (record[k] for k in ("experiment", "run", "area", "timing", "power", "physical"))
    flat = {
        **{k: e.get(k) for k in ("exp_id", "design", "variant", "clock_period_ns", "target_mhz",
                                 "utilization_target_pct", "aspect_ratio")},
        "status": r["status"], "completed": r["status"] in COMPLETED, "reason": r["reason"], "flow_status": r.get("flow_status"),
        "runtime_s": r["runtime_s"],
        "git_commit": r["git_commit"], "created_utc": r["created_utc"],
        "n_parse_warnings": len(record["parse_warnings"]),
    }
    for section in (a, t, p, ph):
        flat.update({k: v for k, v in section.items() if k in RESULT_COLUMNS})
    return {col: flat.get(col) for col in RESULT_COLUMNS}


def write_metrics(exp_dir: Path, record: dict, raw_dir: Path | None = None) -> Path:
    """Write metrics.json into the experiment folder and, if given, a copy under results/raw/.

    openlane/runs/ is git-ignored, so the copy in results/raw/ is what gets committed.
    """
    text = json.dumps(record, indent=2, sort_keys=True) + "\n"
    path = Path(exp_dir) / "metrics.json"
    path.write_text(text)
    if raw_dir is not None:
        raw_dir.mkdir(parents=True, exist_ok=True)
        (raw_dir / f"{record['experiment']['exp_id']}.json").write_text(text)
    return path


def _cell(value) -> str:
    return "" if value is None else str(value)


def build_results_csv(runs_dir: Path | None = None, out_csv: Path | None = None,
                      raw_dir: Path | None = None, repo_root: Path = REPO_ROOT) -> list[dict]:
    """Extract every experiment under runs_dir, write metrics.json files and results.csv.

    Returns the flat rows in the same order as the CSV."""
    runs_dir = runs_dir or repo_root / "openlane" / "runs"
    out_csv = out_csv or repo_root / "results" / "processed" / "results.csv"
    raw_dir = raw_dir if raw_dir is not None else repo_root / "results" / "raw"

    records = []
    if runs_dir.is_dir():
        for d in sorted(p for p in runs_dir.iterdir() if p.is_dir()):
            if (d / "status.json").is_file() and (d / "experiment.json").is_file():
                record = extract_experiment(d)
                write_metrics(d, record, raw_dir)
                records.append(record)
    records.sort(key=lambda rec: (rec["experiment"].get("index") or 0, rec["experiment"]["exp_id"]))
    rows = [flatten(rec) for rec in records]

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with open(out_csv, "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(RESULT_COLUMNS)
        for row in rows:
            writer.writerow([_cell(row[c]) for c in RESULT_COLUMNS])
    return rows
