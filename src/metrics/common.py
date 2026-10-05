"""Shared helpers for the report parsers."""
from __future__ import annotations

import csv
import re
from pathlib import Path


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(errors="replace")
    except OSError:
        return None


def to_float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def na(value: float | None) -> float | None:
    """OpenLane writes -1 into metrics.csv for 'not available'. Convert that to None."""
    return None if value is None or value == -1 else value


def rnd(value: float | None, digits: int = 4) -> float | None:
    return None if value is None else round(value, digits)


def find_run_dir(exp_dir: Path) -> Path | None:
    """Return exp_dir/runs/<tag>, the folder OpenLane wrote into (newest if several)."""
    runs = exp_dir / "runs"
    if not runs.is_dir():
        return None
    candidates = [p for p in runs.iterdir() if p.is_dir()]
    return max(candidates, key=lambda p: p.stat().st_mtime) if candidates else None


def load_openlane_metrics(run_dir: Path | None) -> dict[str, str]:
    """reports/metrics.csv as {column: value}. OpenLane writes it even for failed flows."""
    if run_dir is None:
        return {}
    path = run_dir / "reports" / "metrics.csv"
    try:
        with open(path, newline="") as fh:
            rows = list(csv.reader(fh))
    except OSError:
        return {}
    if len(rows) < 2:
        return {}
    return dict(zip(rows[0], rows[1]))


def metric(m: dict[str, str], key: str) -> float | None:
    """A numeric metrics.csv column with the -1 'not available' marker removed."""
    return na(to_float(m.get(key)))


def step_number(path: Path) -> int:
    """OpenLane 1 prefixes step logs with their order, e.g. '21-grt_sta.log' -> 21."""
    match = re.match(r"(\d+)", path.name)
    return int(match.group(1)) if match else -1
