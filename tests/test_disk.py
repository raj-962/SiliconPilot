"""Disk-space protection: slim tool, free-space guard, ENOSPC classification, first_error."""
import json
import shutil
import sys
from pathlib import Path

import pytest

from src.config.generator import generate_experiments
from src.runner import openlane_runner as r
from src.runner.slim import slim_runs
from tests.test_runner import make_cfg, needs_sim, one, repo  # noqa: F401  (repo is a fixture)


def make_exp_dir(root: Path, name: str, status: str, metrics: bool = True) -> Path:
    d = root / name
    (d / "logs").mkdir(parents=True)
    (d / "status.json").write_text(json.dumps({"status": status}))
    if metrics:
        (d / "metrics.json").write_text("{}")
    run = d / "runs" / "run"
    for sub in ("tmp", "results/routing", "results/synthesis", "results/final/gds", "reports"):
        (run / sub).mkdir(parents=True)
        (run / sub / "f.bin").write_bytes(b"x" * 1000)
    return d


def test_slim_preview_does_not_delete(tmp_path):
    d = make_exp_dir(tmp_path, "a", "success")
    rep = slim_runs(tmp_path)
    assert rep[0]["bytes"] == 3000 and not rep[0]["skipped_reason"]
    assert (d / "runs/run/tmp/f.bin").exists()


def test_slim_apply_removes_only_heavy_folders(tmp_path):
    d = make_exp_dir(tmp_path, "a", "timing_violated")
    slim_runs(tmp_path, apply=True)
    run = d / "runs/run"
    assert not (run / "tmp").exists() and not (run / "results/routing").exists()
    assert (run / "results/final/gds/f.bin").exists()      # the GDSII stays
    assert (run / "reports/f.bin").exists() and (d / "metrics.json").exists()


@pytest.mark.parametrize("status,metrics", [("failed_openlane", True), ("success", False), ("timeout", True)])
def test_slim_skips_failed_or_unmeasured(tmp_path, status, metrics):
    d = make_exp_dir(tmp_path, "a", status, metrics)
    rep = slim_runs(tmp_path, apply=True)
    assert rep[0]["skipped_reason"]
    assert (d / "runs/run/tmp/f.bin").exists()


def test_slim_tolerates_corrupt_status_and_missing_dir(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "status.json").write_text("")
    assert slim_runs(tmp_path)[0]["skipped_reason"]
    assert slim_runs(tmp_path / "nope") == []


@needs_sim
def test_batch_stops_when_disk_is_low(repo, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "ok")
    cfg = make_cfg(min_free_gb=10 ** 9)                      # impossible to satisfy
    msgs = []
    res = r.run_experiments(cfg, generate_experiments(cfg)[:2], repo, log=msgs.append)
    assert res == [] and any("STOPPING" in m for m in msgs)
    assert not any(p.is_dir() for p in (repo / "openlane" / "runs").iterdir())


@needs_sim
def test_guard_is_skipped_for_dry_run_and_when_zero(repo, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "ok")
    cfg = make_cfg(min_free_gb=10 ** 9)
    assert len(r.run_experiments(cfg, generate_experiments(cfg)[:1], repo, dry_run=True,
                                 log=lambda m: None)) == 1
    cfg = make_cfg(min_free_gb=0)
    assert len(r.run_experiments(cfg, generate_experiments(cfg)[:1], repo, log=lambda m: None)) == 1


@needs_sim
def test_enospc_is_reported_as_disk_full(repo, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FAKE_OPENLANE_MODE", "enospc")
    cfg = make_cfg()
    res = r.run_one(one(cfg), cfg, repo, log=lambda m: None)
    assert res.status == r.FAILED_OPENLANE and "disk full" in res.reason


def test_first_error_appends_next_line(tmp_path):
    log = tmp_path / "l.log"
    log.write_text("[INFO]: hi\n[ERROR]: Step 23 (routing) failed with error:\n-code 1 no such variable\n")
    assert r.first_error(log) == "[ERROR]: Step 23 (routing) failed with error: -code 1 no such variable"
    log.write_text("[ERROR]: plain message\nnext\n")
    assert r.first_error(log) == "[ERROR]: plain message"
    assert r.first_error(tmp_path / "missing") == ""
