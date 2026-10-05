"""Timing metrics: WNS, TNS, slack and derived maximum frequency.

OpenLane 1 reports timing at several points in the flow:

* `signoff/31-rcx_sta.summary.rpt`      typical corner, nominal parasitics. This is the
                                        corner OpenLane itself uses for its pass/fail verdict.
* `signoff/{26,28,30}-mca/*summary.rpt` every library corner (fast/slow/typical) for the
                                        min/max/nominal parasitic extractions. These summaries
                                        report the worst value across corners.
* `cts`, `placement`, `synthesis` summaries: earlier, estimated timing (used as a fallback
                                        for runs that failed before signoff).
"""
from __future__ import annotations

import re
from pathlib import Path

from .common import read_text, rnd, to_float

TNS_RE = re.compile(r"^tns\s+(-?[\d.]+)", re.M)
WNS_RE = re.compile(r"^wns\s+(-?[\d.]+)", re.M)
SLACK_RE = re.compile(r"^worst slack\s+(-?[\d.]+)", re.M)

# preferred typical-corner sources, most trustworthy first
TYPICAL_SOURCES = [
    ("signoff", "signoff/31-rcx_sta.summary.rpt"),
    ("cts", "cts/13-cts_sta.summary.rpt"),
    ("placement", "placement/11-dpl_sta.summary.rpt"),
    ("synthesis", "synthesis/2-syn_sta.summary.rpt"),
]
CORNER_SUMMARIES = ["signoff/26-mca/rcx_min_sta.summary.rpt",
                    "signoff/28-mca/rcx_max_sta.summary.rpt",
                    "signoff/30-mca/rcx_nom_sta.summary.rpt"]


def parse_summary(text: str | None) -> dict | None:
    """Parse an OpenSTA summary report. Slack lines come as setup first, hold second."""
    if not text:
        return None
    tns, wns, slacks = TNS_RE.search(text), WNS_RE.search(text), SLACK_RE.findall(text)
    if tns is None or wns is None or len(slacks) < 2:
        return None
    return {"tns": float(tns.group(1)), "wns": float(wns.group(1)),
            "setup_slack": float(slacks[0]), "hold_slack": float(slacks[1])}


def fmax_mhz(clock_ns: float | None, setup_slack_ns: float | None) -> float | None:
    """Highest clock this implementation could meet: 1 / (period - setup slack)."""
    if clock_ns is None or setup_slack_ns is None:
        return None
    achievable = clock_ns - setup_slack_ns
    return rnd(1000.0 / achievable, 2) if achievable > 0 else None


def extract_timing(run_dir: Path | None, clock_ns: float | None, m: dict[str, str],
                   warnings: list[str]) -> dict:
    out = {
        "timing_stage": None, "clock_period_ns": clock_ns,
        "setup_slack_ns": None, "hold_slack_ns": None, "wns_ns": None, "tns_ns": None,
        "fmax_mhz": None, "timing_met": None, "hold_met": None,
        "worst_corner_setup_slack_ns": None, "worst_corner_hold_slack_ns": None,
        "worst_corner_wns_ns": None, "worst_corner_tns_ns": None,
        "fmax_worst_corner_mhz": None, "timing_met_all_corners": None,
        "critical_path_ns": None,
    }
    if run_dir is None:
        warnings.append("timing: no OpenLane run directory")
        return out
    reports = run_dir / "reports"

    typical = None
    for stage, rel in TYPICAL_SOURCES:
        typical = parse_summary(read_text(reports / rel))
        if typical:
            out["timing_stage"] = stage
            break
    if typical:
        out.update(setup_slack_ns=typical["setup_slack"], hold_slack_ns=typical["hold_slack"],
                   wns_ns=typical["wns"], tns_ns=typical["tns"])
        out["fmax_mhz"] = fmax_mhz(clock_ns, typical["setup_slack"])
        out["timing_met"] = typical["setup_slack"] >= 0 and typical["wns"] >= 0 and typical["tns"] >= 0
        out["hold_met"] = typical["hold_slack"] >= 0
        if out["timing_stage"] != "signoff":
            warnings.append(f"timing: signoff STA missing, using estimated '{out['timing_stage']}' timing")
    else:
        warnings.append("timing: no STA summary found")

    corners = [c for c in (parse_summary(read_text(reports / rel)) for rel in CORNER_SUMMARIES) if c]
    if corners:
        worst_setup = min(c["setup_slack"] for c in corners)
        out.update(worst_corner_setup_slack_ns=worst_setup,
                   worst_corner_hold_slack_ns=min(c["hold_slack"] for c in corners),
                   worst_corner_wns_ns=min(c["wns"] for c in corners),
                   worst_corner_tns_ns=min(c["tns"] for c in corners))
        out["fmax_worst_corner_mhz"] = fmax_mhz(clock_ns, worst_setup)
        out["timing_met_all_corners"] = all(
            c["setup_slack"] >= 0 and c["hold_slack"] >= 0 and c["wns"] >= 0 and c["tns"] >= 0
            for c in corners)

    crit = to_float(m.get("critical_path_ns"))
    out["critical_path_ns"] = None if crit in (None, -1) else crit
    return out
