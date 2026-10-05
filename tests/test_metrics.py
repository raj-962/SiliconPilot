import csv
import json
import shutil
from pathlib import Path

import pytest

from src.metrics import timing
from src.metrics.extractor import RESULT_COLUMNS, build_results_csv, extract_experiment, flatten
from src.metrics.common import find_run_dir, load_openlane_metrics

FIXTURE = Path(__file__).parent / "fixtures" / "run_ok"          # trimmed copy of a real OpenLane 1.0.2 run


@pytest.fixture()
def ok_run(tmp_path):
    dest = tmp_path / "runs" / "calculator_baseline_c10_u40_a1_38e429"
    shutil.copytree(FIXTURE, dest)
    return dest


# ------------------------------------------------------------------ a real successful run
def test_values_match_the_real_reports(ok_run):
    rec = extract_experiment(ok_run)
    a, t, p, ph = rec["area"], rec["timing"], rec["power"], rec["physical"]
    assert rec["run"]["status"] == "success"
    assert rec["parse_warnings"] == []

    assert a["die_area_mm2"] == pytest.approx(0.068589, abs=1e-6)       # 256.59 x 267.31 um
    assert (a["die_width_um"], a["die_height_um"]) == (256.59, 267.31)
    assert a["core_area_um2"] == pytest.approx(60020.06, abs=0.01)
    assert a["synth_area_um2"] == pytest.approx(24118.13, abs=0.01)
    assert a["placed_cell_area_um2"] == 23061.0                         # highest-numbered 'Design area' log
    assert a["utilization_placed_pct"] == 41.36
    assert a["synth_cells"] == 2464 and a["sequential_cells"] == 123    # 103 dfxtp + 20 dfrtp

    assert t["timing_stage"] == "signoff"
    assert (t["setup_slack_ns"], t["hold_slack_ns"], t["wns_ns"], t["tns_ns"]) == (1.47, 0.32, 0.0, 0.0)
    assert t["fmax_mhz"] == pytest.approx(1000 / (10 - 1.47), abs=0.01)
    assert t["timing_met"] is True and t["hold_met"] is True
    assert t["worst_corner_setup_slack_ns"] == -6.89                    # slow corner, max parasitics
    assert t["worst_corner_tns_ns"] == -47.46
    assert t["fmax_worst_corner_mhz"] == pytest.approx(1000 / (10 + 6.89), abs=0.01)
    assert t["timing_met_all_corners"] is False

    assert p["power_total_mw"] == 9.21 and p["power_internal_mw"] == 4.16 and p["power_switching_mw"] == 5.05
    assert p["power_leakage_nw"] == pytest.approx(40.1) and p["power_is_estimate"] is True

    assert ph["routing_drc_violations"] == 0 and ph["magic_drc_violations"] == 0
    assert ph["klayout_drc_violations"] is None                         # -1 in metrics.csv = not run
    assert ph["lvs_errors"] == 0 and ph["lvs_clean"] is True
    assert ph["antenna_violations"] == 2 and ph["antenna_clean"] is False
    assert ph["physically_clean"] is True                               # antenna is reported separately
    assert (ph["wire_length_um"], ph["vias"]) == (82228, 19761)
    assert rec["run"]["flow_status"] == "flow completed"


def test_metrics_json_is_valid_and_complete(ok_run, tmp_path):
    rows = build_results_csv(ok_run.parent, tmp_path / "out" / "results.csv", tmp_path / "raw")
    assert len(rows) == 1
    saved = json.loads((ok_run / "metrics.json").read_text())
    assert saved["schema_version"] == 1 and saved["area"]["die_area_mm2"] == pytest.approx(0.068589)
    assert (tmp_path / "raw" / f"{ok_run.name}.json").read_text() == (ok_run / "metrics.json").read_text()


def test_results_csv_columns_and_values(ok_run, tmp_path):
    build_results_csv(ok_run.parent, tmp_path / "results.csv", tmp_path / "raw")
    with open(tmp_path / "results.csv", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert list(rows[0].keys()) == RESULT_COLUMNS
    row = rows[0]
    assert row["exp_id"] == ok_run.name and row["status"] == "success"
    assert row["fmax_mhz"] == "117.23" and row["timing_met"] == "True" and row["timing_met_all_corners"] == "False"
    assert row["lvs_errors"] == "0" and row["magic_drc_violations"] == "0" and row["physically_clean"] == "True"


# ------------------------------------------------------------------ failures are data, not crashes
def test_failed_early_run_gives_nulls_and_keeps_the_reason(ok_run):
    """Synthetic: a flow that died at the lint step (no reports at all) -- metrics.csv missing."""
    shutil.rmtree(ok_run / "runs")
    status = json.loads((ok_run / "status.json").read_text())
    status.update(status="failed_openlane", reason="OpenLane exited with code 255; first error: 7 errors found by linter")
    (ok_run / "status.json").write_text(json.dumps(status))
    rec = extract_experiment(ok_run)
    row = flatten(rec)
    assert row["status"] == "failed_openlane" and "linter" in row["reason"]
    assert row["die_area_mm2"] is None and row["fmax_mhz"] is None and row["power_total_mw"] is None
    assert row["timing_met"] is None and row["physically_clean"] is None
    assert any("no OpenLane run directory" in w for w in rec["parse_warnings"])


def test_minus_one_markers_become_none(ok_run):
    """OpenLane writes -1 for values it never computed (e.g. a flow that stopped before signoff)."""
    path = find_run_dir(ok_run) / "reports" / "metrics.csv"
    rows = list(csv.reader(open(path)))
    for key in ("Magic_violations", "lvs_total_errors", "tritonRoute_violations"):
        rows[1][rows[0].index(key)] = "-1"
    rows[1][rows[0].index("DIEAREA_mm^2")] = "0"
    csv.writer(open(path, "w", newline="")).writerows(rows)
    (find_run_dir(ok_run) / "reports" / "manufacturability.rpt").unlink()
    rec = extract_experiment(ok_run)
    ph = rec["physical"]
    assert ph["magic_drc_violations"] is None and ph["lvs_errors"] is None
    assert ph["drc_clean"] is None and ph["lvs_clean"] is None and ph["physically_clean"] is None
    assert rec["area"]["die_area_mm2"] == pytest.approx(0.068589, abs=1e-6)   # falls back to the floorplan report


def test_run_that_failed_after_cts_uses_estimated_timing(ok_run):
    reports = find_run_dir(ok_run) / "reports"
    shutil.rmtree(reports / "signoff")
    rec = extract_experiment(ok_run)
    t, p = rec["timing"], rec["power"]
    assert t["timing_stage"] == "cts" and t["setup_slack_ns"] == 1.67
    assert t["timing_met_all_corners"] is None and t["worst_corner_setup_slack_ns"] is None
    assert p["power_stage"] == "cts"
    assert any("estimated 'cts' timing" in w for w in rec["parse_warnings"])


def test_timing_violation_is_detected(ok_run):
    summary = find_run_dir(ok_run) / "reports" / "signoff" / "31-rcx_sta.summary.rpt"
    text = summary.read_text().replace("tns 0.00", "tns -3.20").replace("wns 0.00", "wns -0.80")
    text = text.replace("worst slack 1.47", "worst slack -0.80")
    summary.write_text(text)
    t = extract_experiment(ok_run)["timing"]
    assert t["timing_met"] is False and t["setup_slack_ns"] == -0.80
    assert t["fmax_mhz"] == pytest.approx(1000 / 10.8, abs=0.01)             # slower than the 10 ns target


def test_garbage_reports_do_not_crash(ok_run):
    reports = find_run_dir(ok_run) / "reports"
    for f in reports.rglob("*"):
        if f.is_file():
            f.write_text("not a report\n\x00\xff garbage")
    rec = extract_experiment(ok_run)                                          # must not raise
    assert rec["timing"]["setup_slack_ns"] is None and rec["area"]["synth_area_um2"] is None


# ------------------------------------------------------------------ unit tests
def test_parse_summary():
    text = "tns -1.5\nwns -0.25\nworst slack -0.25\nworst slack 0.1\n"
    assert timing.parse_summary(text) == {"tns": -1.5, "wns": -0.25, "setup_slack": -0.25, "hold_slack": 0.1}
    assert timing.parse_summary("tns 0.00\n") is None and timing.parse_summary(None) is None


def test_fmax():
    assert timing.fmax_mhz(10, 2.0) == 125.0
    assert timing.fmax_mhz(10, -5.0) == pytest.approx(66.67, abs=0.01)
    assert timing.fmax_mhz(10, 10.5) is None and timing.fmax_mhz(None, 1) is None


def test_load_openlane_metrics_handles_missing(tmp_path):
    assert load_openlane_metrics(None) == {} and load_openlane_metrics(tmp_path) == {}
