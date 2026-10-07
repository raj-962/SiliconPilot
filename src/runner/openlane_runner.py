"""Create isolated experiment directories, gate on RTL verification, invoke OpenLane, record status.

Every experiment gets its own directory under openlane/runs/<exp_id>/:

    src/              copy of the exact RTL that was verified and synthesized
    config.json       generated OpenLane configuration
    experiment.json   the experiment's parameters
    metadata.json     git commit, tool versions, PDK, timestamp
    verify.json       verification-gate verdict
    logs/             verify.log, openlane.log
    runs/<tag>/       OpenLane's own output (reports, results, final/gds/...)
    status.json       final outcome of this experiment
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import signal
import subprocess
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from src.config.generator import Experiment
from src.config.loader import REPO_ROOT, config_hash, rtl_dir, testbench_path
from src.runner.metadata import build_metadata, utc_now
from src.runner.verify import VerifyResult, run_verification

from src.runner.status import (CACHED, DRY_RUN, ERROR, FAILED_OPENLANE, FAILED_VERIFICATION,  # noqa: E402,F401
                               SUCCESS, TIMEOUT, TIMING_REASON, TIMING_VIOLATED, is_timing_only_failure,
                               refine_status)

# Best-effort mapping of OpenLane step/stage directory names to canonical flow stages.
STAGE_ORDER = ["synthesis", "floorplan", "placement", "cts", "routing", "drc", "lvs", "gds"]
STAGE_KEYWORDS = [
    ("drc", ("drc",)),
    ("lvs", ("lvs",)),
    ("gds", ("streamout", "gds")),
    ("synthesis", ("synth", "yosys")),
    ("floorplan", ("floorplan",)),
    ("cts", ("cts", "clock")),
    ("routing", ("routing", "route")),
    ("placement", ("place",)),
]


@dataclass
class RunResult:
    exp_id: str
    status: str
    exp_dir: str = ""
    runtime_s: float = 0.0
    reason: str = ""
    returncode: int | None = None
    stages: list[str] = field(default_factory=list)
    gds: str | None = None

    def to_dict(self) -> dict:
        return self.__dict__.copy()


# ------------------------------------------------------------------ OpenLane resolution
def resolve_openlane(cfg: dict) -> dict:
    """Decide how to invoke OpenLane. Returns {mode, command, cwd, available, note}.

    `command` is an argv template with {exp_dir} {config} {tag} {design} {pdk} {scl} placeholders.
    """
    o = cfg["openlane"]
    mode, tag = o["mode"], o["run_tag"]
    if mode == "custom":
        return {"mode": "custom", "command": list(o["command"]), "cwd": o.get("cwd"),
                "available": True, "note": "custom command from config"}

    root = os.environ.get("OPENLANE_ROOT")
    if mode in ("auto", "openlane2") and shutil.which("openlane"):
        return {"mode": "openlane2", "command": o["command"] or ["openlane", "--run-tag", tag, "{config}"],
                "cwd": o.get("cwd"), "available": True, "note": "found `openlane` on PATH"}
    if mode in ("auto", "openlane1") and root and (Path(root) / "flow.tcl").is_file():
        cmd = o["command"] or [str(Path(root) / "flow.tcl"), "-design", "{exp_dir}",
                               "-tag", tag, "-overwrite"]
        return {"mode": "openlane1", "command": cmd, "cwd": o.get("cwd") or root,
                "available": True, "note": f"found flow.tcl in OPENLANE_ROOT={root}"}
    wanted = "openlane2 (`openlane` on PATH)" if mode == "openlane2" else \
             "openlane1 ($OPENLANE_ROOT/flow.tcl)" if mode == "openlane1" else \
             "`openlane` on PATH or $OPENLANE_ROOT/flow.tcl"
    return {"mode": mode if mode != "auto" else "unavailable", "command": None, "cwd": None,
            "available": False, "note": f"OpenLane not found; looked for {wanted}. "
                                        "Set openlane.mode/command in the config, or export OPENLANE_ROOT."}


def _num(value: float) -> float | int:
    return int(value) if float(value).is_integer() else value


def build_openlane_config(exp: Experiment, cfg: dict, mode: str, repo_root: Path) -> dict:
    base_path = repo_root / "openlane" / "templates" / "base_config.json"
    conf = {}
    if base_path.is_file():
        conf = {k: v for k, v in json.loads(base_path.read_text()).items() if not k.startswith("_")}
    conf.update({
        "DESIGN_NAME": exp.top_module,
        "VERILOG_FILES": "dir::src/*.v",
        "CLOCK_PORT": exp.clock_port,
        "CLOCK_PERIOD": _num(exp.clock_period_ns),
        "FP_CORE_UTIL": _num(exp.utilization),
        "FP_ASPECT_RATIO": _num(exp.aspect_ratio),
    })
    if mode == "openlane2":
        conf["PDK"] = exp.pdk
        conf["STD_CELL_LIBRARY"] = exp.std_cell_library
    conf.update(cfg["openlane"].get("extra_config") or {})
    return conf


# ------------------------------------------------------------------ run-directory helpers
def _has_files(path: Path) -> bool:
    return any(f.is_file() for f in path.rglob("*"))


def first_error(log_path: Path) -> str:
    """First '[ERROR]' (or 'ERROR') line of an OpenLane log, to explain a failure.

    OpenLane often writes 'Step N (name) failed with error:' and puts the real message on the next
    line, so that line is appended too."""
    try:
        lines = log_path.read_text(errors="replace").splitlines()
    except OSError:
        return ""
    for i, line in enumerate(lines):
        if "[ERROR]" in line or line.startswith("ERROR"):
            text = line.strip()
            if text.endswith("error:"):
                nxt = next((l.strip() for l in lines[i + 1:i + 4] if l.strip()), "")
                text = f"{text} {nxt}"
            return text[:260]
    return ""


def free_gb(path: Path) -> float:
    probe = path
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return shutil.disk_usage(probe).free / 1e9


def detect_stages(run_dir: Path) -> list[str]:
    """Return the canonical flow stages that left a directory in an OpenLane run folder."""
    # OpenLane 1 creates every results/<stage> folder up front, so a folder only counts
    # as "reached" if something was actually written into it.
    names: list[str] = []
    if run_dir.is_dir():
        names += [p.name.lower() for p in run_dir.iterdir() if p.is_dir() and _has_files(p)]
        results = run_dir / "results"
        if results.is_dir():
            names += [p.name.lower() for p in results.iterdir() if p.is_dir() and _has_files(p)]
    found: set[str] = set()
    for name in names:
        for stage, keys in STAGE_KEYWORDS:
            if any(k in name for k in keys):
                found.add(stage)
                break
    return [s for s in STAGE_ORDER if s in found]


def find_gds(run_dir: Path) -> Path | None:
    hits = sorted(run_dir.glob("**/final/gds/*.gds")) if run_dir.is_dir() else []
    return hits[0] if hits else None


def _safe_wipe(path: Path, runs_root: Path) -> None:
    path, runs_root = path.resolve(), runs_root.resolve()
    if runs_root not in path.parents:
        raise RuntimeError(f"refusing to delete outside {runs_root}: {path}")
    shutil.rmtree(path, ignore_errors=True)


def _write_json(path: Path, data: dict) -> None:
    """Write atomically: a crash or power loss can never leave a half-written (empty) file."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def _read_json(path: Path) -> dict:
    """Read a JSON object, returning {} if the file is missing, empty or corrupt."""
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _copy_rtl(src_dir: Path, dest: Path) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in src_dir.iterdir() if p.suffix in (".v", ".sv", ".vh", ".svh"))
    copied = []
    for f in files:
        target = dest / f.name
        shutil.copy2(f, target)
        copied.append(target)
    return copied


def _run_process(cmd: list[str], cwd: Path, env: dict, log_path: Path, timeout_s: int) -> tuple[int | None, bool]:
    """Run a command, streaming output to log_path. Kills the whole process group on timeout."""
    with open(log_path, "w") as log:
        log.write(f"$ {' '.join(cmd)}\n(cwd: {cwd})\n\n")
        log.flush()
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT,
                                start_new_session=True)
        try:
            return proc.wait(timeout=timeout_s), False
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            log.write(f"\n[siliconpilot] killed after {timeout_s}s timeout\n")
            return None, True


# ------------------------------------------------------------------ single experiment
def run_one(exp: Experiment, cfg: dict, repo_root: Path, *, dry_run: bool = False,
            skip_verify: bool = False, force: bool = False, timeout_s: int | None = None,
            verify_cache: dict | None = None, log: Callable[[str], None] = print) -> RunResult:
    runs_root = repo_root / "openlane" / "runs"
    exp_dir = runs_root / exp.exp_id
    status_file = exp_dir / "status.json"

    if status_file.is_file() and not force:
        refine_status(exp_dir)              # old 'failed_openlane' timing-only runs count as completed
        prev = _read_json(status_file)      # corrupt/empty status.json -> treated as "not finished"
        if prev.get("status") in (SUCCESS, CACHED, TIMING_VIOLATED):
            return RunResult(exp.exp_id, CACHED, str(exp_dir), prev.get("runtime_s", 0.0),
                             "previous completed run reused (use --force to rerun)",
                             stages=prev.get("stages", []), gds=prev.get("gds"))
    if exp_dir.exists():
        _safe_wipe(exp_dir, runs_root)
    (exp_dir / "logs").mkdir(parents=True)
    started = time.time()
    verify_cache = verify_cache if verify_cache is not None else {}

    def finish(status: str, reason: str = "", returncode: int | None = None,
               stages: list[str] | None = None, gds: Path | None = None) -> RunResult:
        res = RunResult(exp.exp_id, status, str(exp_dir), round(time.time() - started, 2), reason,
                        returncode, stages or [], str(gds.relative_to(exp_dir)) if gds else None)
        _write_json(status_file, {**res.to_dict(), "finished_utc": utc_now(), "started_utc_epoch": started})
        return res

    try:
        # 1. isolate the exact RTL
        src_dir = rtl_dir(cfg, exp.variant, repo_root)
        if not src_dir.is_dir():
            return finish(ERROR, f"RTL directory not found for variant '{exp.variant}': {src_dir}")
        rtl_files = _copy_rtl(src_dir, exp_dir / "src")
        if not rtl_files:
            return finish(ERROR, f"no Verilog files in {src_dir}")

        # 2. record configuration and metadata
        ol = resolve_openlane(cfg)
        _write_json(exp_dir / "experiment.json", exp.to_dict())
        _write_json(exp_dir / "config.json", build_openlane_config(exp, cfg, ol["mode"], repo_root))
        _write_json(exp_dir / "metadata.json", build_metadata(
            exp.to_dict(), config_hash(cfg), repo_root, ol["mode"], os.environ.get("PDK_ROOT")))

        # 3. verification gate (simulated once per variant per invocation)
        v = cfg["verification"]
        if v["enabled"] and not skip_verify:
            digest = hashlib.sha256(b"".join(f.name.encode() + f.read_bytes() for f in rtl_files)).hexdigest()
            key = (exp.variant, digest)
            if key not in verify_cache:
                log(f"  verifying RTL variant '{exp.variant}' ...")
                verify_cache[key] = run_verification(
                    rtl_files, testbench_path(cfg, repo_root), exp_dir / "logs" / "sim_build",
                    v["pass_marker"], v["timeout_s"], v["dump_vcd"])
            vr: VerifyResult = verify_cache[key]
            (exp_dir / "logs" / "verify.log").write_text(vr.log)
            _write_json(exp_dir / "verify.json", vr.to_dict())
            if not vr.passed:
                return finish(FAILED_VERIFICATION, f"verification failed: {vr.reason}")
        else:
            _write_json(exp_dir / "verify.json", {"passed": None, "reason": "skipped"})

        # 4. dry run stops before OpenLane
        if dry_run:
            return finish(DRY_RUN, "dry run: OpenLane not invoked" + ("" if ol["available"] else f" ({ol['note']})"))
        if not ol["available"]:
            return finish(ERROR, ol["note"])

        # 5. run OpenLane
        tag = cfg["openlane"]["run_tag"]
        fmt = {"exp_dir": str(exp_dir), "config": str(exp_dir / "config.json"), "tag": tag,
               "design": exp.top_module, "pdk": exp.pdk, "scl": exp.std_cell_library}
        cmd = [part.format(**fmt) for part in ol["command"]]
        cwd = Path(ol["cwd"].format(**fmt)) if ol["cwd"] else exp_dir
        env = {**os.environ, "PDK": exp.pdk, "STD_CELL_LIBRARY": exp.std_cell_library}
        limit = timeout_s or cfg["openlane"]["timeout_s"]
        rc, timed_out = _run_process(cmd, cwd, env, exp_dir / "logs" / "openlane.log", limit)

        run_dir = exp_dir / "runs" / tag
        stages, gds = detect_stages(run_dir), find_gds(run_dir)
        if timed_out:
            return finish(TIMEOUT, f"OpenLane exceeded {limit}s", None, stages, gds)
        if rc == 0 and gds is not None:
            return finish(SUCCESS, "GDSII produced", rc, stages, gds)
        if rc == 0:
            return finish(FAILED_OPENLANE, "OpenLane exited 0 but no final GDSII was found", rc, stages)
        log_path = exp_dir / "logs" / "openlane.log"
        log_text = log_path.read_text(errors="replace") if log_path.is_file() else ""
        if is_timing_only_failure(log_text, gds is not None):
            return finish(TIMING_VIOLATED, TIMING_REASON, rc, stages, gds)
        if "no space left on device" in log_text or "ENOSPC" in log_text:
            return finish(FAILED_OPENLANE, "disk full (no space left on device): free some space "
                          "(`make slim`) and rerun; nothing in this run's metrics can be trusted",
                          rc, stages)
        last = stages[-1] if stages else "start"
        err = first_error(exp_dir / "logs" / "openlane.log")
        detail = f"; first error: {err}" if err else ""
        return finish(FAILED_OPENLANE,
                      f"OpenLane exited with code {rc} (last stage reached: {last}){detail}", rc, stages)
    except Exception as exc:  # keep one bad experiment from killing the whole batch
        (exp_dir / "logs" / "error.log").write_text(traceback.format_exc())
        return finish(ERROR, f"{type(exc).__name__}: {exc}")


# ------------------------------------------------------------------ batches and index
def run_experiments(cfg: dict, experiments: list[Experiment], repo_root: Path = REPO_ROOT, *,
                    log: Callable[[str], None] = print, **kwargs) -> list[RunResult]:
    cache: dict = {}
    results: list[RunResult] = []
    min_free = float(cfg["openlane"].get("min_free_gb", 0) or 0)
    for i, exp in enumerate(experiments, 1):
        if not kwargs.get("dry_run") and min_free and free_gb(repo_root / "openlane" / "runs") < min_free:
            log(f"STOPPING: only {free_gb(repo_root / 'openlane' / 'runs'):.2f} GB free on this disk "
                f"(need {min_free:g} GB). Free space (try `make slim`) and rerun; finished runs are kept.")
            break
        log(f"[{i}/{len(experiments)}] {exp.exp_id}  (clock {exp.clock_period_ns:g} ns, "
            f"util {exp.utilization:g}%, aspect {exp.aspect_ratio:g})")
        res = run_one(exp, cfg, repo_root, verify_cache=cache, log=log, **kwargs)
        log(f"      -> {res.status}  {res.reason}  [{res.runtime_s:.1f}s]")
        results.append(res)
    rebuild_index(repo_root)
    if not kwargs.get("dry_run"):
        try:  # metrics extraction must never turn a finished run into a failure
            from src.metrics.extractor import build_results_csv
            rows = build_results_csv(repo_root=repo_root)
            log(f"metrics: {len(rows)} experiment(s) in results/processed/results.csv")
        except Exception as exc:  # pragma: no cover - defensive
            log(f"metrics: extraction failed ({type(exc).__name__}: {exc}); run `make extract` to retry")
    return results


def rebuild_index(repo_root: Path = REPO_ROOT) -> Path:
    """Write results/processed/run_index.csv summarising every experiment directory."""
    runs_root = repo_root / "openlane" / "runs"
    out = repo_root / "results" / "processed" / "run_index.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for d in sorted(p for p in runs_root.iterdir() if p.is_dir()) if runs_root.is_dir() else []:
        sf, ef = d / "status.json", d / "experiment.json"
        if not (sf.is_file() and ef.is_file()):
            continue
        s, e = _read_json(sf), _read_json(ef)
        if not s or not e:
            continue                          # unreadable folder: skip it instead of crashing the batch
        rows.append({
            "exp_id": e["exp_id"], "design": e["design"], "variant": e["variant"],
            "clock_period_ns": e["clock_period_ns"], "target_mhz": e["target_mhz"],
            "utilization": e["utilization"], "aspect_ratio": e["aspect_ratio"],
            "status": s["status"], "stages_reached": "|".join(s.get("stages", [])),
            "runtime_s": s.get("runtime_s"), "gds": s.get("gds") or "", "reason": s.get("reason", ""),
        })
    cols = ["exp_id", "design", "variant", "clock_period_ns", "target_mhz", "utilization",
            "aspect_ratio", "status", "stages_reached", "runtime_s", "gds", "reason"]
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    return out
