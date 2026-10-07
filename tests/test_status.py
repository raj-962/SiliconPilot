import json
import shutil
import sys
from pathlib import Path

import pytest

from src.config.generator import generate_experiments
from src.config.loader import load_config
from src.metrics.extractor import extract_experiment, flatten
from src.runner import openlane_runner as r
from src.runner import status as st

ROOT = Path(__file__).resolve().parents[1]
FAKE = str(Path(__file__).with_name("fake_openlane.py"))
needs_sim = pytest.mark.skipif(not shutil.which("iverilog"), reason="iverilog not installed")

TIMING_LOG = ("[INFO]: Flow complete.\n[ERROR]: There are setup violations in the design at the typical "
              "corner. Please refer to '/x/31-rcx_sta.checks.rpt'.\n[ERROR]: Flow failed.\n")
STEP_LOG = "[ERROR]: Step 23 (routing) failed with error:\n-code 1 -level 0 {\n"


def make_run(tmp_path, log, *, status="failed_openlane", gds=True):
    d = tmp_path / "exp"
    (d / "logs").mkdir(parents=True)
    (d / "logs" / "openlane.log").write_text(log)
    (d / "status.json").write_text(json.dumps({"status": status, "reason": "old", "returncode": 255}))
    if gds:
        g = d / "runs" / "run" / "results" / "final" / "gds" / "top.gds"
        g.parent.mkdir(parents=True)
        g.write_bytes(b"x")
    return d


def test_timing_only_failure_is_reclassified(tmp_path):
    d = make_run(tmp_path, TIMING_LOG)
    assert st.refine_status(d) == st.TIMING_VIOLATED
    s = json.loads((d / "status.json").read_text())
    assert s["status"] == "timing_violated" and s["raw_status"] == "failed_openlane" and s["returncode"] == 255
    assert st.refine_status(d) == st.TIMING_VIOLATED                  # idempotent


@pytest.mark.parametrize("log,gds", [
    (TIMING_LOG, False),                       # no GDSII: the flow did not finish
    (TIMING_LOG + STEP_LOG, True),             # a step also crashed: a real failure
    (STEP_LOG, True),
    ("[ERROR]: something else\n", True),
])
def test_real_failures_stay_failures(tmp_path, log, gds):
    d = make_run(tmp_path, log, gds=gds)
    assert st.refine_status(d) == st.FAILED_OPENLANE
    assert json.loads((d / "status.json").read_text())["status"] == "failed_openlane"


def test_other_statuses_untouched_and_corrupt_is_unknown(tmp_path):
    d = make_run(tmp_path, TIMING_LOG, status="success")
    assert st.refine_status(d) == "success"
    (d / "status.json").write_text("")
    assert st.refine_status(d) == "unknown"
    assert st.refine_status(tmp_path / "missing") == "unknown"


def test_completed_sets():
    assert st.TIMING_VIOLATED in st.COMPLETED and st.FAILED_OPENLANE not in st.COMPLETED
    assert st.DRY_RUN in st.OK_FOR_BATCH and st.TIMING_VIOLATED in st.OK_FOR_BATCH


# ------------------------------------------------------------------ through the runner and the extractor
@pytest.fixture()
def repo(tmp_path):
    for sub in ("designs", "openlane/templates"):
        shutil.copytree(ROOT / sub, tmp_path / sub)
    (tmp_path / "openlane" / "runs").mkdir(parents=True, exist_ok=True)
    return tmp_path


def run_with(repo, monkeypatch, mode, clock=6):
    monkeypatch.setenv("FAKE_OPENLANE_MODE", mode)
    cfg = load_config("config/default.yaml")
    cfg["openlane"].update({"mode": "custom", "command": [sys.executable, FAKE, "{exp_dir}", "{tag}"]})
    exp = generate_experiments(cfg, clock=clock, utilization=40, aspect_ratio=1.0)[0]
    return r.run_one(exp, cfg, repo, log=lambda m: None)


@needs_sim
def test_runner_classifies_a_timing_miss(repo, monkeypatch):
    res = run_with(repo, monkeypatch, "timing")
    assert res.status == r.TIMING_VIOLATED and res.returncode == 255 and res.gds
    assert "timing is violated" in res.reason


@needs_sim
def test_runner_keeps_a_crashed_step_as_failure(repo, monkeypatch):
    res = run_with(repo, monkeypatch, "step")
    assert res.status == r.FAILED_OPENLANE and "Step 23 (routing) failed" in res.reason


@needs_sim
def test_extractor_flags_completed_runs(repo, monkeypatch):
    res = run_with(repo, monkeypatch, "timing")
    row = flatten(extract_experiment(Path(res.exp_dir)))
    assert row["status"] == "timing_violated" and row["completed"] is True
    res2 = run_with(repo, monkeypatch, "step", clock=7)             # different experiment, different ID
    assert flatten(extract_experiment(Path(res2.exp_dir)))["completed"] is False


@needs_sim
def test_old_failed_status_is_upgraded_by_extract(repo, monkeypatch):
    """The 8 ns runs recorded before this change were stored as failed_openlane."""
    res = run_with(repo, monkeypatch, "timing")
    sf = Path(res.exp_dir) / "status.json"
    old = json.loads(sf.read_text())
    old.update(status="failed_openlane", reason="OpenLane exited with code 255")
    sf.write_text(json.dumps(old))
    assert flatten(extract_experiment(Path(res.exp_dir)))["status"] == "timing_violated"


@needs_sim
def test_completed_timing_runs_are_not_rerun(repo, monkeypatch):
    res = run_with(repo, monkeypatch, "timing")
    assert res.status == r.TIMING_VIOLATED
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "fail")              # would fail if OpenLane were launched again
    cfg = load_config("config/default.yaml")
    cfg["openlane"].update({"mode": "custom", "command": [sys.executable, FAKE, "{exp_dir}", "{tag}"]})
    exp = generate_experiments(cfg, clock=6, utilization=40, aspect_ratio=1.0)[0]
    again = r.run_one(exp, cfg, repo, log=lambda m: None)
    assert again.status == r.CACHED and again.gds


@needs_sim
def test_old_failed_timing_run_is_cached_not_rerun(repo, monkeypatch):
    res = run_with(repo, monkeypatch, "timing")
    sf = Path(res.exp_dir) / "status.json"
    old = json.loads(sf.read_text())
    old.update(status="failed_openlane", reason="OpenLane exited with code 255")
    sf.write_text(json.dumps(old))
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "fail")
    cfg = load_config("config/default.yaml")
    cfg["openlane"].update({"mode": "custom", "command": [sys.executable, FAKE, "{exp_dir}", "{tag}"]})
    exp = generate_experiments(cfg, clock=6, utilization=40, aspect_ratio=1.0)[0]
    assert r.run_one(exp, cfg, repo, log=lambda m: None).status == r.CACHED
