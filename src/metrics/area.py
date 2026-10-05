"""Area, utilization and cell-count metrics."""
from __future__ import annotations

import re
from pathlib import Path

from .common import metric, read_text, rnd, step_number, to_float

CHIP_AREA_RE = re.compile(r"Chip area for module\s+'?\\?\w+'?:\s*([\d.]+)")
CELL_LINE_RE = re.compile(r"^\s+(sky130_fd_sc_\w+?__\w+)\s+(\d+)\s*$", re.M)
DESIGN_AREA_RE = re.compile(r"Design area\s+([\d.]+)\s+u\^2\s+([\d.]+)%\s+utilization")
SEQUENTIAL_MARKERS = ("__df", "__dlx", "__dlr", "__dlc", "__dlt", "__sdf", "__edf", "__sdl")


def _box(path: Path) -> tuple[float, float, float, float] | None:
    """OpenLane writes floorplan boxes as 'x0 y0 x1 y1' in microns."""
    text = read_text(path)
    if not text:
        return None
    nums = [to_float(t) for t in text.split()]
    if len(nums) != 4 or None in nums:
        return None
    return tuple(nums)  # type: ignore[return-value]


def _placed_area(run_dir: Path) -> tuple[float, float] | None:
    """Last 'Design area' line, taken from the highest-numbered step log that has one."""
    logs = sorted((p for p in (run_dir / "logs").rglob("*.log")), key=step_number)
    for log in reversed(logs):
        text = read_text(log)
        hits = DESIGN_AREA_RE.findall(text) if text else []
        if hits:
            area, util = hits[-1]
            return float(area), float(util)
    return None


def extract_area(run_dir: Path | None, m: dict[str, str], target_util: float | None,
                 warnings: list[str]) -> dict:
    out = {
        "die_area_mm2": None, "die_width_um": None, "die_height_um": None,
        "core_area_um2": None, "synth_area_um2": None, "placed_cell_area_um2": None,
        "utilization_target_pct": target_util, "utilization_placed_pct": None,
        "synth_cells": None, "sequential_cells": None, "total_cells_with_physical": None,
    }
    if run_dir is None:
        warnings.append("area: no OpenLane run directory")
        return out

    die = _box(run_dir / "reports" / "floorplan" / "3-initial_fp_die_area.rpt")
    if die:
        out["die_width_um"], out["die_height_um"] = rnd(die[2] - die[0], 3), rnd(die[3] - die[1], 3)
        out["die_area_mm2"] = rnd((die[2] - die[0]) * (die[3] - die[1]) / 1e6, 6)
    die_csv = metric(m, "DIEAREA_mm^2")
    if die_csv and die_csv > 0:
        out["die_area_mm2"] = rnd(die_csv, 6)
    if out["die_area_mm2"] is None:
        warnings.append("area: die area unavailable (floorplan not reached?)")

    core_csv = metric(m, "CoreArea_um^2")
    core = _box(run_dir / "reports" / "floorplan" / "3-initial_fp_core_area.rpt")
    if core_csv and core_csv > 0:
        out["core_area_um2"] = rnd(core_csv, 2)
    elif core:
        out["core_area_um2"] = rnd((core[2] - core[0]) * (core[3] - core[1]), 2)

    stat = read_text(run_dir / "reports" / "synthesis" / "1-synthesis.AREA_0.stat.rpt")
    if stat is None:
        stats = sorted((run_dir / "reports" / "synthesis").glob("*.stat.rpt"))
        stat = read_text(stats[0]) if stats else None
    if stat:
        match = CHIP_AREA_RE.search(stat)
        if match:
            out["synth_area_um2"] = rnd(float(match.group(1)), 2)
        cells = {name: int(n) for name, n in CELL_LINE_RE.findall(stat)}
        if cells:
            out["sequential_cells"] = sum(n for name, n in cells.items()
                                          if any(k in name for k in SEQUENTIAL_MARKERS))
    else:
        warnings.append("area: synthesis stat report missing")

    cells_csv = metric(m, "synth_cell_count")
    if cells_csv is not None and cells_csv > 0:
        out["synth_cells"] = int(cells_csv)
    total = metric(m, "TotalCells")
    if total is not None and total > 0:
        out["total_cells_with_physical"] = int(total)

    placed = _placed_area(run_dir)
    if placed:
        out["placed_cell_area_um2"], out["utilization_placed_pct"] = placed
    util = metric(m, "OpenDP_Util")
    if util is not None and util > 0:
        out["utilization_placed_pct"] = util
    return out
