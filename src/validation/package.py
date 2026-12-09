"""Phase 5: build the submission bundle (a zip with a SHA-256 manifest)."""
from __future__ import annotations

import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from src.validation.repro import sha256

INCLUDE_DIRS = ["src", "scripts", "config", "designs", "tests", "docs", "dashboard", ".streamlit",
                "results/processed", "results/plots", "results/validation"]
INCLUDE_FILES = ["README.md", "Makefile", "requirements.txt", "LICENSE"]
SKIP_PARTS = {"__pycache__", ".venv", ".pytest_cache", "build", ".git", "runs"}
SKIP_SUFFIX = {".pyc"}
# Files copied from the chosen run's final results (small, and the deliverables of the flow).
FINAL_KINDS = {"gds": "*.gds", "def": "*.def", "lef": "*.lef", "verilog/gl": "*.v", "sdc": "*.sdc"}


def final_files(runs_dir: Path, exp_id: str) -> list[tuple[Path, str]]:
    out = []
    for run in sorted((runs_dir / exp_id).glob("runs/*")):
        for kind, pat in FINAL_KINDS.items():
            for f in sorted((run / "results" / "final" / kind).glob(pat)):
                out.append((f, f"layout/{exp_id}/{kind.split('/')[0]}/{f.name}"))
        metrics = runs_dir / exp_id / "metrics.json"
        if metrics.exists():
            out.append((metrics, f"layout/{exp_id}/metrics.json"))
        break
    return out


def collect(root: Path, runs_dir: Path, exp_id: str) -> list[tuple[Path, str]]:
    items: list[tuple[Path, str]] = []
    for d in INCLUDE_DIRS:
        base = root / d
        if base.is_dir():
            for f in sorted(base.rglob("*")):
                rel = f.relative_to(root)
                if f.is_file() and not (set(rel.parts) & SKIP_PARTS) and f.suffix not in SKIP_SUFFIX:
                    items.append((f, str(rel)))
    for name in INCLUDE_FILES:
        if (root / name).is_file():
            items.append((root / name, name))
    items += final_files(runs_dir, exp_id)
    return items


def build(root: Path, runs_dir: Path, exp_id: str, out_zip: Path) -> dict:
    items = collect(root, runs_dir, exp_id)
    manifest = {"project": "SiliconPilot", "selected_experiment": exp_id,
                "built_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "has_gds": any(a.endswith(".gds") for _, a in items),
                "has_repro_report": any(a.endswith("repro_report.json") for _, a in items),
                "files": [{"path": a, "bytes": f.stat().st_size, "sha256": sha256(f)} for f, a in items]}
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for f, a in items:
            z.write(f, f"siliconpilot/{a}")
        z.writestr("siliconpilot/MANIFEST.json", json.dumps(manifest, indent=2))
    manifest["zip_bytes"] = out_zip.stat().st_size
    return manifest
