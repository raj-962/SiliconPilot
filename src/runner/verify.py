"""RTL verification gate: compile and simulate the testbench, parse a machine-readable verdict."""
from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

SUMMARY_RE = re.compile(r"TB_SUMMARY\s+tests=(\d+)\s+pass=(\d+)\s+fail=(\d+)")


@dataclass
class VerifyResult:
    passed: bool
    tests: int = 0
    failures: int = 0
    reason: str = ""
    log: str = ""
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"passed": self.passed, "tests": self.tests, "failures": self.failures,
                "reason": self.reason, **self.extra}


def run_verification(rtl_files: list[Path], testbench: Path, build_dir: Path,
                     pass_marker: str = "TB_RESULT: PASS", timeout_s: int = 300,
                     dump_vcd: bool = False) -> VerifyResult:
    """Compile with Icarus Verilog and run. The gate passes only if the testbench prints
    `pass_marker`, reports zero failures, and both tools exit cleanly."""
    iverilog, vvp = shutil.which("iverilog"), shutil.which("vvp")
    if not iverilog or not vvp:
        return VerifyResult(False, reason="iverilog/vvp not found on PATH")
    if not testbench.is_file():
        return VerifyResult(False, reason=f"testbench not found: {testbench}")
    missing = [str(f) for f in rtl_files if not f.is_file()]
    if missing or not rtl_files:
        return VerifyResult(False, reason=f"RTL files missing: {missing or 'none given'}")

    build_dir.mkdir(parents=True, exist_ok=True)
    out = build_dir / "sim.vvp"
    cmd = [iverilog, "-g2012", "-o", str(out)]
    if not dump_vcd:
        cmd.append("-DNO_VCD")
    cmd += [str(f) for f in rtl_files] + [str(testbench)]

    log = f"$ {' '.join(cmd)}\n"
    try:
        comp = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return VerifyResult(False, reason="compile timeout", log=log)
    log += comp.stdout + comp.stderr
    if comp.returncode != 0:
        return VerifyResult(False, reason="compile error", log=log)

    try:
        sim = subprocess.run([vvp, str(out)], capture_output=True, text=True,
                             timeout=timeout_s, cwd=build_dir)
    except subprocess.TimeoutExpired:
        return VerifyResult(False, reason="simulation timeout", log=log)
    log += f"$ vvp {out.name}\n{sim.stdout}{sim.stderr}"

    m = SUMMARY_RE.search(sim.stdout)
    tests = int(m.group(1)) if m else 0
    failures = int(m.group(3)) if m else 0
    if sim.returncode != 0:
        return VerifyResult(False, tests, failures, "simulator exited non-zero", log)
    if not m:
        return VerifyResult(False, reason="testbench printed no TB_SUMMARY line", log=log)
    if pass_marker not in sim.stdout:
        return VerifyResult(False, tests, failures, f"missing '{pass_marker}'", log)
    if failures != 0 or tests == 0:
        return VerifyResult(False, tests, failures, f"{failures} failing checks", log)
    return VerifyResult(True, tests, 0, "all checks passed", log)
