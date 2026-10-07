"""Experiment status values and failure classification.

OpenLane 1 exits with an error (code 255) when the finished design misses timing at the typical
corner, *after* completing the whole flow, GDSII included. For design-space exploration such a run
is not a crash: it is a valid data point (area, power, DRC/LVS and slack are all real). It is
therefore reported as `timing_violated` and counted as completed, while genuine flow failures
(a step that crashed) stay `failed_openlane`.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

SUCCESS = "success"
CACHED = "cached"
TIMING_VIOLATED = "timing_violated"
FAILED_VERIFICATION = "failed_verification"
FAILED_OPENLANE = "failed_openlane"
TIMEOUT = "timeout"
DRY_RUN = "dry_run"
ERROR = "error"

COMPLETED = {SUCCESS, CACHED, TIMING_VIOLATED}          # a layout was produced and measured
OK_FOR_BATCH = COMPLETED | {DRY_RUN}                    # statuses that do not make a batch "fail"

TIMING_REASON = ("layout completed (GDSII produced) but timing is violated at the typical corner; "
                 "OpenLane 1 exits with an error in that case")

TIMING_ERR_RE = re.compile(r"\[ERROR\]: There are (?:setup|hold) violations in the design")
STEP_FAIL_RE = re.compile(r"\[ERROR\]: Step \d+ \(.*?\) failed")


def has_gds(exp_dir: Path) -> bool:
    return any(exp_dir.glob("runs/*/results/final/gds/*.gds")) or any(exp_dir.glob("runs/*/final/gds/*.gds"))


def is_timing_only_failure(log_text: str, gds_exists: bool) -> bool:
    """True if the only thing wrong is a timing violation reported after a complete flow."""
    return (gds_exists and bool(TIMING_ERR_RE.search(log_text))
            and not STEP_FAIL_RE.search(log_text))


def refine_status(exp_dir: Path) -> str:
    """Reclassify an old `failed_openlane` status.json as `timing_violated` when it qualifies.

    Idempotent. Rewrites status.json atomically and keeps the original value as `raw_status`.
    Returns the (possibly updated) status."""
    exp_dir = Path(exp_dir)
    status_file = exp_dir / "status.json"
    try:
        status = json.loads(status_file.read_text())
    except (OSError, json.JSONDecodeError):
        return "unknown"
    if status.get("status") != FAILED_OPENLANE:
        return status.get("status", "unknown")
    try:
        log_text = (exp_dir / "logs" / "openlane.log").read_text(errors="replace")
    except OSError:
        return FAILED_OPENLANE
    if not is_timing_only_failure(log_text, has_gds(exp_dir)):
        return FAILED_OPENLANE
    status.update(status=TIMING_VIOLATED, reason=TIMING_REASON, raw_status=FAILED_OPENLANE)
    tmp = status_file.with_name("status.json.tmp")
    tmp.write_text(json.dumps(status, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, status_file)
    return TIMING_VIOLATED
