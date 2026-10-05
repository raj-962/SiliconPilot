"""Reproducibility metadata: git commit, tool versions, timestamps."""
from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 15) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (r.stdout or r.stderr).strip()


def git_info(repo_root: Path) -> dict:
    if not shutil.which("git") or _run(["git", "rev-parse", "--is-inside-work-tree"], repo_root) != "true":
        return {"commit": "unknown", "dirty": None, "branch": "unknown"}
    status = _run(["git", "status", "--porcelain", "--untracked-files=no"], repo_root)
    return {
        "commit": _run(["git", "rev-parse", "HEAD"], repo_root) or "unknown",
        "branch": _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo_root) or "unknown",
        "dirty": bool(status),
    }


def tool_versions(openlane_mode: str | None = None) -> dict:
    """Best-effort tool versions. Missing tools are recorded as null, never an error."""
    def first_line(cmd: list[str]) -> str | None:
        out = _run(cmd)
        return out.splitlines()[0] if out else None

    versions = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "iverilog": first_line(["iverilog", "-V"]) if shutil.which("iverilog") else None,
        "yosys": first_line(["yosys", "-V"]) if shutil.which("yosys") else None,
        "openroad": first_line(["openroad", "-version"]) if shutil.which("openroad") else None,
        "openlane": first_line(["openlane", "--version"]) if shutil.which("openlane") else None,
    }
    if openlane_mode:
        versions["openlane_mode"] = openlane_mode
    return versions


def build_metadata(exp_dict: dict, cfg_hash: str, repo_root: Path, openlane_mode: str,
                   pdk_root: str | None) -> dict:
    return {
        "experiment_id": exp_dict["exp_id"],
        "created_utc": utc_now(),
        "git": git_info(repo_root),
        "config_hash": cfg_hash,
        "pdk": exp_dict["pdk"],
        "std_cell_library": exp_dict["std_cell_library"],
        "pdk_root": pdk_root,
        "tools": tool_versions(openlane_mode),
    }
