"""Physical-implementation and physical-verification metrics (routing, DRC, LVS, antenna)."""
from __future__ import annotations

import re
from pathlib import Path

from .common import metric, read_text

MAGIC_DRC_RE = re.compile(r"Total Magic DRC violations is\s+(\d+)")


def _count(value: float | None) -> int | None:
    return None if value is None else int(value)


def extract_physical(run_dir: Path | None, m: dict[str, str], warnings: list[str]) -> dict:
    out = {
        "flow_status": m.get("flow_status") or None,
        "routing_drc_violations": None, "magic_drc_violations": None, "klayout_drc_violations": None,
        "lvs_errors": None, "antenna_pin_violations": None, "antenna_net_violations": None,
        "antenna_violations": None, "wire_length_um": None, "vias": None,
        "drc_clean": None, "lvs_clean": None, "antenna_clean": None, "physically_clean": None,
    }
    if run_dir is None:
        warnings.append("physical: no OpenLane run directory")
        return out

    out["routing_drc_violations"] = _count(metric(m, "tritonRoute_violations"))
    out["magic_drc_violations"] = _count(metric(m, "Magic_violations"))
    out["klayout_drc_violations"] = _count(metric(m, "klayout_violations"))
    out["lvs_errors"] = _count(metric(m, "lvs_total_errors"))
    out["antenna_pin_violations"] = _count(metric(m, "pin_antenna_violations"))
    out["antenna_net_violations"] = _count(metric(m, "net_antenna_violations"))
    out["wire_length_um"] = _count(metric(m, "wire_length"))
    out["vias"] = _count(metric(m, "vias"))

    # fall back to the human-readable summary when metrics.csv lacks a value
    manuf = read_text(run_dir / "reports" / "manufacturability.rpt") or ""
    if out["magic_drc_violations"] is None:
        match = MAGIC_DRC_RE.search(manuf)
        if match:
            out["magic_drc_violations"] = int(match.group(1))
    if out["lvs_errors"] is None and "Design is LVS clean" in manuf:
        out["lvs_errors"] = 0

    pin, net = out["antenna_pin_violations"], out["antenna_net_violations"]
    if pin is not None and net is not None:
        out["antenna_violations"] = pin + net
        out["antenna_clean"] = (pin + net) == 0

    # clean flags are only True/False once the corresponding check actually ran
    drc_parts = [v for v in (out["routing_drc_violations"], out["magic_drc_violations"],
                             out["klayout_drc_violations"]) if v is not None]
    if out["magic_drc_violations"] is not None:
        out["drc_clean"] = all(v == 0 for v in drc_parts)
    if out["lvs_errors"] is not None:
        out["lvs_clean"] = out["lvs_errors"] == 0
    if out["drc_clean"] is not None and out["lvs_clean"] is not None:
        out["physically_clean"] = out["drc_clean"] and out["lvs_clean"]
    elif out["drc_clean"] is False or out["lvs_clean"] is False:
        out["physically_clean"] = False
    if out["physically_clean"] is None:
        warnings.append("physical: DRC/LVS signoff results unavailable (flow did not reach signoff?)")
    return out
