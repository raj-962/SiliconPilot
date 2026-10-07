import json
import shutil
import sys
from pathlib import Path

import pytest

from src.config.generator import generate_experiments
from src.config.loader import load_config
from src.runner import openlane_runner as r

ROOT = Path(__file__).resolve().parents[1]
FAKE = str(Path(__file__).with_name("fake_openlane.py"))
needs_sim = pytest.mark.skipif(not shutil.which("iverilog"), reason="iverilog not installed")


@pytest.fixture()
def repo(tmp_path):
    """A scratch copy of the repo pieces the runner touches, so tests never write into the real tree."""
    for sub in ("designs", "openlane/templates"):
        shutil.copytree(ROOT / sub, tmp_path / sub)
    (tmp_path / "openlane" / "runs").mkdir(parents=True, exist_ok=True)
    return tmp_path


def make_cfg(**openlane):
    cfg = load_config("config/default.yaml")
    cfg["openlane"].update({"mode": "custom", "command": [sys.executable, FAKE, "{exp_dir}", "{tag}"],
                            **openlane})
    return cfg


def one(cfg):
    return generate_experiments(cfg, clock=10, utilization=40, aspect_ratio=1.0)[0]


def test_detect_stages_and_gds(tmp_path):
    for d in ("05-yosys-synthesis", "10-openroad-floorplan", "40-openroad-detailedrouting"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "out.txt").write_text("x")
    (tmp_path / "results" / "cts").mkdir(parents=True)
    (tmp_path / "results" / "cts" / "x.def").write_text("x")
    (tmp_path / "results" / "placement").mkdir()                 # empty: OpenLane 1 pre-creates these
    assert r.detect_stages(tmp_path) == ["synthesis", "floorplan", "cts", "routing"]
    assert r.find_gds(tmp_path) is None
    gds = tmp_path / "results" / "final" / "gds" / "x.gds"      # OpenLane 1 layout
    gds.parent.mkdir(parents=True)
    gds.write_text("g")
    assert r.find_gds(tmp_path) == gds


def test_generated_openlane_config(repo):
    cfg = make_cfg()
    exp = generate_experiments(cfg, clock=8, utilization=50, aspect_ratio=1.2)[0]
    conf = r.build_openlane_config(exp, cfg, "openlane2", repo)
    assert conf["CLOCK_PERIOD"] == 8 and conf["FP_CORE_UTIL"] == 50 and conf["FP_ASPECT_RATIO"] == 1.2
    assert conf["DESIGN_NAME"] == "calculator_top" and conf["PDK"] == "sky130A"
    assert "PDK" not in r.build_openlane_config(exp, cfg, "openlane1", repo)


def test_resolve_openlane_unavailable(monkeypatch):
    monkeypatch.delenv("OPENLANE_ROOT", raising=False)
    monkeypatch.setattr(r.shutil, "which", lambda name: None)
    cfg = load_config("config/default.yaml")
    res = r.resolve_openlane(cfg)
    assert not res["available"] and "not found" in res["note"]


def test_resolve_openlane1_from_root(monkeypatch, tmp_path):
    (tmp_path / "flow.tcl").write_text("")
    monkeypatch.setenv("OPENLANE_ROOT", str(tmp_path))
    monkeypatch.setattr(r.shutil, "which", lambda name: None)
    res = r.resolve_openlane(load_config("config/default.yaml"))
    assert res["mode"] == "openlane1" and res["available"] and "-design" in res["command"]


@needs_sim
def test_successful_run(repo, monkeypatch):
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "ok")
    cfg = make_cfg()
    res = r.run_one(one(cfg), cfg, repo, log=lambda m: None)
    assert res.status == r.SUCCESS and res.gds.endswith("calculator_top.gds")
    assert res.stages == ["synthesis", "floorplan", "placement", "cts", "routing", "drc", "lvs", "gds"]
    d = Path(res.exp_dir)
    for name in ("config.json", "experiment.json", "metadata.json", "verify.json", "status.json",
                 "logs/openlane.log", "logs/verify.log", "src/calculator_top.v"):
        assert (d / name).exists(), name
    meta = json.loads((d / "metadata.json").read_text())
    assert meta["pdk"] == "sky130A" and "commit" in meta["git"] and meta["created_utc"]
    assert json.loads((d / "verify.json").read_text())["passed"] is True


@needs_sim
def test_success_is_cached_and_force_reruns(repo, monkeypatch):
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "ok")
    cfg = make_cfg()
    exp = one(cfg)
    assert r.run_one(exp, cfg, repo, log=lambda m: None).status == r.SUCCESS
    assert r.run_one(exp, cfg, repo, log=lambda m: None).status == r.CACHED
    assert r.run_one(exp, cfg, repo, force=True, log=lambda m: None).status == r.SUCCESS
    assert r.run_one(exp, cfg, repo, dry_run=True, log=lambda m: None).status == r.CACHED  # never wipes a success


@needs_sim
def test_openlane_failure_is_recorded(repo, monkeypatch):
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "fail")
    cfg = make_cfg()
    res = r.run_one(one(cfg), cfg, repo, log=lambda m: None)
    assert res.status == r.FAILED_OPENLANE and res.returncode == 1
    assert res.stages == ["synthesis", "floorplan"] and "floorplan" in res.reason
    assert "first error: ERROR: floorplan failed" in res.reason


@needs_sim
def test_exit_zero_without_gds_is_a_failure(repo, monkeypatch):
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "nogds")
    cfg = make_cfg()
    res = r.run_one(one(cfg), cfg, repo, log=lambda m: None)
    assert res.status == r.FAILED_OPENLANE and "no final GDSII" in res.reason


@needs_sim
def test_timeout_kills_run(repo, monkeypatch):
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "hang")
    cfg = make_cfg()
    res = r.run_one(one(cfg), cfg, repo, timeout_s=2, log=lambda m: None)
    assert res.status == r.TIMEOUT and res.runtime_s < 30


@needs_sim
def test_failed_verification_blocks_openlane(repo, monkeypatch):
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "ok")
    adder = repo / "designs" / "calculator" / "rtl" / "adder_sub_16.v"
    adder.write_text(adder.read_text().replace("a + b_mod + sub_en", "a + b_mod"))
    cfg = make_cfg()
    res = r.run_one(one(cfg), cfg, repo, log=lambda m: None)
    assert res.status == r.FAILED_VERIFICATION
    assert not (Path(res.exp_dir) / "logs" / "openlane.log").exists()      # OpenLane never started


@needs_sim
def test_skip_verify_bypasses_gate(repo, monkeypatch):
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "ok")
    adder = repo / "designs" / "calculator" / "rtl" / "adder_sub_16.v"
    adder.write_text(adder.read_text().replace("a + b_mod + sub_en", "a + b_mod"))
    cfg = make_cfg()
    assert r.run_one(one(cfg), cfg, repo, skip_verify=True, log=lambda m: None).status == r.SUCCESS


def test_missing_variant_is_an_error_not_a_crash(repo):
    cfg = make_cfg()
    exp = generate_experiments(cfg, variants=["nonexistent"], clock=10, utilization=40, aspect_ratio=1.0)[0]
    res = r.run_one(exp, cfg, repo, log=lambda m: None)
    assert res.status == r.ERROR and "not found" in res.reason


@needs_sim
def test_batch_shares_one_verification_and_builds_index(repo, monkeypatch):
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "ok")
    cfg = make_cfg()
    exps = generate_experiments(cfg)[:3]
    msgs = []
    results = r.run_experiments(cfg, exps, repo, log=msgs.append)
    assert [x.status for x in results] == [r.SUCCESS] * 3
    assert sum("verifying RTL variant" in m for m in msgs) == 1
    idx = (repo / "results" / "processed" / "run_index.csv").read_text().splitlines()
    assert len(idx) == 4 and idx[0].startswith("exp_id,")


@needs_sim
def test_corrupt_status_json_does_not_crash_and_is_rerun(repo, monkeypatch):
    """An empty status.json (e.g. power loss mid-write) must not break the batch; the run is redone."""
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "ok")
    cfg = make_cfg()
    exp = one(cfg)
    assert r.run_one(exp, cfg, repo, log=lambda m: None).status == r.SUCCESS
    status = repo / "openlane" / "runs" / exp.exp_id / "status.json"
    status.write_text("")                                         # simulate the truncated file
    # also plant an unreadable sibling folder; the index builder must skip it
    bad = repo / "openlane" / "runs" / "broken_run"
    bad.mkdir()
    (bad / "status.json").write_text("")
    (bad / "experiment.json").write_text("{not json")
    assert r.run_one(exp, cfg, repo, log=lambda m: None).status == r.SUCCESS      # rerun, not CACHED, no crash
    r.rebuild_index(repo)
    rows = (repo / "results" / "processed" / "run_index.csv").read_text().splitlines()
    assert len(rows) == 2                                                          # header + the one good run


def test_write_json_is_atomic(tmp_path):
    target = tmp_path / "status.json"
    r._write_json(target, {"a": 1})
    assert json.loads(target.read_text()) == {"a": 1}
    assert not list(tmp_path.glob("*.tmp"))                                       # no temp file left behind
    assert r._read_json(tmp_path / "missing.json") == {}
