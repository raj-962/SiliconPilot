"""Reclaim disk space from finished experiments.

An OpenLane run keeps hundreds of MB of intermediate results (DEF/ODB/netlists/SDF per stage and
a tmp folder). Once an experiment has been measured (metrics.json exists) and produced a layout,
none of that is needed by SiliconPilot: the parsers only read reports/, logs/ and metrics.csv,
and the final GDSII lives in results/final. Failed runs are never touched, so they stay debuggable.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from .status import COMPLETED

# stage folders under runs/<tag>/results that are safe to delete (results/final is always kept)
INTERMEDIATE_RESULTS = ("synthesis", "floorplan", "placement", "cts", "routing", "signoff")


def dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file() and not f.is_symlink())


def eligible(exp_dir: Path) -> bool:
    """Only runs that finished with a layout AND have been measured are slimmed."""
    try:
        status = json.loads((exp_dir / "status.json").read_text()).get("status")
    except (OSError, json.JSONDecodeError):
        return False
    return status in COMPLETED and (exp_dir / "metrics.json").is_file()


def heavy_paths(exp_dir: Path) -> list[Path]:
    out: list[Path] = []
    for run_dir in sorted((exp_dir / "runs").glob("*")) if (exp_dir / "runs").is_dir() else []:
        if not run_dir.is_dir():
            continue
        out.append(run_dir / "tmp")
        out += [run_dir / "results" / name for name in INTERMEDIATE_RESULTS]
    return [p for p in out if p.is_dir()]


def slim_runs(runs_dir: Path, apply: bool = False) -> list[dict]:
    """Return [{exp_id, bytes, paths, skipped_reason}]; delete the paths only if apply=True."""
    report = []
    for exp_dir in sorted(p for p in Path(runs_dir).iterdir() if p.is_dir()) if Path(runs_dir).is_dir() else []:
        if not (exp_dir / "status.json").is_file():
            continue
        if not eligible(exp_dir):
            report.append({"exp_id": exp_dir.name, "bytes": 0, "paths": [],
                           "skipped_reason": "not completed or not yet extracted (run `make extract`)"})
            continue
        paths = heavy_paths(exp_dir)
        size = sum(dir_size(p) for p in paths)
        if apply:
            for p in paths:
                shutil.rmtree(p, ignore_errors=True)
        report.append({"exp_id": exp_dir.name, "bytes": size, "paths": [str(p) for p in paths],
                       "skipped_reason": ""})
    return report
