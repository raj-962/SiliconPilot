import csv
import json
import zipfile

from src.validation import repro
from src.validation.package import build

EXP = "calculator_baseline_c10_u50_a1_x"
BASE = {"exp_id": EXP, "status": "success", "die_area_mm2": "0.0557", "setup_slack_ns": "1.40",
        "hold_slack_ns": "0.30", "fmax_mhz": "116.3", "power_total_mw": "9.25", "wire_length_um": "90000",
        "antenna_violations": "0", "drc_clean": "True", "lvs_clean": "True", "timing_met": "True",
        "created_utc": "2026-10-05T10:00:00Z"}


def write_csv(path, row):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(row))
        w.writeheader()
        w.writerow(row)


def test_identical_rows_pass_and_changes_fail():
    assert all(r["ok"] for r in repro.compare_rows(BASE, dict(BASE)))
    bad = dict(BASE, antenna_violations="3", fmax_mhz="110.0")
    failed = {r["metric"] for r in repro.compare_rows(BASE, bad) if not r["ok"]}
    assert failed == {"antenna_violations", "fmax_mhz"}
    near = dict(BASE, power_total_mw="9.30")           # 0.5% is inside the 1% tolerance
    assert all(r["ok"] for r in repro.compare_rows(BASE, near))


def test_snapshot_compare_roundtrip(tmp_path):
    csv_path = tmp_path / "results.csv"
    write_csv(csv_path, BASE)
    gds = tmp_path / "a.gds"
    gds.write_bytes(b"gds")
    snap = repro.snapshot(csv_path, EXP, tmp_path / "val", gds)
    rep = repro.compare(snap, csv_path, gds)
    assert not rep["was_rerun"] and not rep["passed"]          # nothing was rerun yet: must not pass
    write_csv(csv_path, dict(BASE, created_utc="2026-10-08T10:00:00Z"))
    rep = repro.compare(snap, csv_path, gds)
    assert rep["passed"] and rep["gds_identical"] is True
    assert "PASS" in repro.markdown(rep)


def test_package_contents(tmp_path):
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("x=1")
    (root / "src" / "junk.pyc").write_bytes(b"0")
    (root / "README.md").write_text("hi")
    (root / "results" / "validation").mkdir(parents=True)
    (root / "results" / "validation" / "repro_report.json").write_text("{}")
    fin = root / "openlane" / "runs" / EXP / "runs" / "run" / "results" / "final" / "gds"
    fin.mkdir(parents=True)
    (fin / "calculator_top.gds").write_bytes(b"gds")
    (root / "openlane" / "runs" / EXP / "runs" / "run" / "tmp.v").write_text("no")
    m = build(root, root / "openlane" / "runs", EXP, tmp_path / "o.zip")
    names = zipfile.ZipFile(tmp_path / "o.zip").namelist()
    assert "siliconpilot/MANIFEST.json" in names and "siliconpilot/src/a.py" in names
    assert not any(n.endswith(".pyc") for n in names)
    assert f"siliconpilot/layout/{EXP}/gds/calculator_top.gds" in names
    assert m["has_gds"] and m["has_repro_report"]
    assert json.loads(zipfile.ZipFile(tmp_path / "o.zip").read("siliconpilot/MANIFEST.json"))["selected_experiment"] == EXP
