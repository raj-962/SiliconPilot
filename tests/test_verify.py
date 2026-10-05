import shutil
from pathlib import Path

import pytest

from src.config.loader import load_config, rtl_dir, testbench_path as tb_path
from src.runner.verify import run_verification

pytestmark = pytest.mark.skipif(not shutil.which("iverilog"), reason="iverilog not installed")
ROOT = Path(__file__).resolve().parents[1]


def _baseline():
    cfg = load_config("config/default.yaml")
    return sorted(rtl_dir(cfg, "baseline", ROOT).glob("*.v")), tb_path(cfg, ROOT)


def test_baseline_rtl_passes_gate(tmp_path):
    rtl, tb = _baseline()
    res = run_verification(rtl, tb, tmp_path)
    assert res.passed, res.log[-2000:]
    assert res.tests > 400 and res.failures == 0


def test_broken_rtl_fails_gate(tmp_path):
    rtl, tb = _baseline()
    broken = tmp_path / "src"
    broken.mkdir()
    files = []
    for f in rtl:
        text = f.read_text()
        if f.name == "adder_sub_16.v":
            text = text.replace("a + b_mod + sub_en", "a + b_mod")        # subtraction loses its +1
        (broken / f.name).write_text(text)
        files.append(broken / f.name)
    res = run_verification(files, tb, tmp_path / "build")
    assert not res.passed and res.failures > 0


def test_compile_error_is_reported(tmp_path):
    bad = tmp_path / "bad.v"
    bad.write_text("module oops(;\nendmodule\n")
    _, tb = _baseline()
    res = run_verification([bad], tb, tmp_path / "build")
    assert not res.passed and res.reason == "compile error"


def test_missing_testbench(tmp_path):
    rtl, _ = _baseline()
    res = run_verification(rtl, tmp_path / "none.v", tmp_path)
    assert not res.passed and "not found" in res.reason
