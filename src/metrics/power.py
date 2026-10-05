"""Power metrics from OpenSTA's report_power.

These are vectorless estimates (default switching activity, no simulation waveform), so they are
good for comparing configurations against each other but are NOT sign-off power numbers.
(OpenLane's own metrics.csv labels these columns 'uW', but the values are in watts.)
"""
from __future__ import annotations

import re
from pathlib import Path

from .common import read_text, rnd

NUM = r"(-?[\d.]+(?:e[+-]?\d+)?)"
TOTAL_RE = re.compile(rf"^Total\s+{NUM}\s+{NUM}\s+{NUM}\s+{NUM}", re.M | re.I)

SOURCES = [("signoff", "signoff/31-rcx_sta.power.rpt"),
           ("cts", "cts/13-cts_sta.power.rpt"),
           ("placement", "placement/11-dpl_sta.power.rpt"),
           ("synthesis", "synthesis/2-syn_sta.power.rpt")]


def extract_power(run_dir: Path | None, warnings: list[str]) -> dict:
    out = {"power_total_mw": None, "power_dynamic_mw": None, "power_internal_mw": None,
           "power_switching_mw": None, "power_leakage_nw": None, "power_stage": None,
           "power_is_estimate": True}
    if run_dir is None:
        warnings.append("power: no OpenLane run directory")
        return out
    for stage, rel in SOURCES:
        text = read_text(run_dir / "reports" / rel)
        match = TOTAL_RE.search(text) if text else None
        if match:
            internal, switching, leakage, total = (float(g) for g in match.groups())
            out.update(power_internal_mw=rnd(internal * 1e3, 4), power_switching_mw=rnd(switching * 1e3, 4),
                       power_dynamic_mw=rnd((internal + switching) * 1e3, 4),
                       power_leakage_nw=rnd(leakage * 1e9, 3), power_total_mw=rnd(total * 1e3, 4),
                       power_stage=stage)
            if stage != "signoff":
                warnings.append(f"power: signoff report missing, using '{stage}' estimate")
            return out
    warnings.append("power: no power report found")
    return out
