"""Phase 5: reproducibility check.

Workflow: snapshot the chosen run's metrics, rerun the same experiment from scratch (--force),
re-extract, then compare. A flow that is deterministic gives identical numbers; small tolerances
are allowed so a different Docker host does not cause a false alarm.
"""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

# metric -> (kind, tolerance). "abs" = absolute difference, "rel" = fraction of the baseline, "eq" = must match.
CHECKS = {
    "status": ("eq", None),
    "die_area_mm2": ("rel", 0.001),
    "setup_slack_ns": ("abs", 0.01),
    "hold_slack_ns": ("abs", 0.01),
    "fmax_mhz": ("abs", 0.5),
    "power_total_mw": ("rel", 0.01),
    "wire_length_um": ("rel", 0.005),
    "antenna_violations": ("eq", None),
    "drc_clean": ("eq", None),
    "lvs_clean": ("eq", None),
    "timing_met": ("eq", None),
}


def read_row(results_csv: Path, exp_id: str) -> dict:
    with open(results_csv, newline="") as fh:
        for r in csv.DictReader(fh):
            if r["exp_id"] == exp_id:
                return r
    raise KeyError(f"{exp_id} not found in {results_csv}")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def compare_rows(before: dict, after: dict) -> list[dict]:
    out = []
    for key, (kind, tol) in CHECKS.items():
        b, a = before.get(key), after.get(key)
        if kind == "eq":
            ok, diff = str(b) == str(a), None
        else:
            nb, na = _num(b), _num(a)
            if nb is None or na is None:
                ok, diff = str(b) == str(a), None
            else:
                diff = abs(na - nb)
                ok = diff <= (tol if kind == "abs" else tol * abs(nb))
        out.append({"metric": key, "before": b, "after": a, "diff": diff, "tolerance": tol,
                    "mode": kind, "ok": bool(ok)})
    return out


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def snapshot(results_csv: Path, exp_id: str, out_dir: Path, gds: Path | None = None) -> Path:
    row = read_row(results_csv, exp_id)
    data = {"exp_id": exp_id, "taken_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "row": row, "gds_sha256": sha256(gds) if gds and gds.exists() else None,
            "gds_bytes": gds.stat().st_size if gds and gds.exists() else None}
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"baseline_{exp_id}.json"
    p.write_text(json.dumps(data, indent=2))
    return p


def compare(snapshot_path: Path, results_csv: Path, gds: Path | None = None) -> dict:
    snap = json.loads(Path(snapshot_path).read_text())
    exp_id = snap["exp_id"]
    after = read_row(results_csv, exp_id)
    rows = compare_rows(snap["row"], after)
    gds_after = sha256(gds) if gds and gds.exists() else None
    gds_same = (snap["gds_sha256"] == gds_after) if snap["gds_sha256"] and gds_after else None
    rerun = snap["row"].get("created_utc") != after.get("created_utc")
    return {"exp_id": exp_id, "checked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "was_rerun": rerun, "metrics": rows,
            "metrics_ok": all(r["ok"] for r in rows),
            "gds_identical": gds_same,
            "passed": rerun and all(r["ok"] for r in rows)}


def markdown(rep: dict) -> str:
    lines = [f"# Reproducibility check: {rep['exp_id']}", "",
             f"Checked {rep['checked_utc']}. Result: **{'PASS' if rep['passed'] else 'FAIL'}**", ""]
    if not rep["was_rerun"]:
        lines += ["> The results row is unchanged since the snapshot, so the run was not repeated yet.", ""]
    lines += ["| Metric | First run | Re-run | Difference | Allowed | OK |", "| --- | --- | --- | --- | --- | --- |"]
    for r in rep["metrics"]:
        d = "-" if r["diff"] is None else f"{r['diff']:.4g}"
        t = "exact" if r["mode"] == "eq" else (f"{r['tolerance']}" if r["mode"] == "abs" else f"{r['tolerance']*100:g}%")
        lines.append(f"| {r['metric']} | {r['before']} | {r['after']} | {d} | {t} | {'yes' if r['ok'] else 'NO'} |")
    g = {True: "identical", False: "different (GDS files can differ in timestamps; the metrics above decide)",
         None: "not compared"}[rep["gds_identical"]]
    lines += ["", f"GDSII file bytes: {g}.", ""]
    return "\n".join(lines)
