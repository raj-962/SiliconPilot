"""Data layer for the dashboard: pure functions over results.csv (no Streamlit import, so it is testable)."""
from __future__ import annotations

import os
import os
from pathlib import Path

import pandas as pd

from src.analysis.explore import analyse, load_results

ROOT = Path(__file__).resolve().parents[2]
RESULTS = Path(os.environ.get("SILICONPILOT_RESULTS", ROOT / "results" / "processed" / "results.csv"))

PUBLIC_COLUMNS = {
    "clock_period_ns": "Clock (ns)", "target_mhz": "Target (MHz)", "utilization_target_pct": "Utilization (%)",
    "aspect_ratio": "Aspect", "status": "Status", "die_area_mm2": "Die area (mm2)",
    "setup_slack_ns": "Setup slack (ns)", "fmax_mhz": "fmax (MHz)", "power_total_mw": "Power (mW)",
    "antenna_violations": "Antenna viol.", "wire_length_um": "Wire length (um)", "runtime_s": "Runtime (s)",
}


def load(path: Path = RESULTS) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["run"] = (df["clock_period_ns"].map("{:g}".format) + " ns / " + df["utilization_target_pct"].map("{:g}".format)
                 + "% / " + df["aspect_ratio"].map("{:g}".format))
    return df


def analysis(path: Path = RESULTS, max_area: float = 0.10, min_mhz: float = 100.0, objective: str = "balanced") -> dict:
    return analyse(load_results(path), max_area, min_mhz, objective)


def kpis(df: pd.DataFrame, res: dict) -> dict:
    done = df[df["completed"] == True]  # noqa: E712
    return {
        "experiments": len(df), "completed": len(done), "feasible": len(res["feasible"]),
        "pareto": len(res["pareto"]),
        "clean": int((done["physically_clean"] == True).sum()),  # noqa: E712
        "best_fmax": float(done["fmax_mhz"].max()) if len(done) else None,
        "min_area": float(done["die_area_mm2"].min()) if len(done) else None,
    }


def recommended(res: dict) -> dict | None:
    return res["ranked"][0] if res["ranked"] else None


def table(df: pd.DataFrame) -> pd.DataFrame:
    return df[["run", *PUBLIC_COLUMNS]].rename(columns=PUBLIC_COLUMNS)


def gds_for(exp_id: str, runs_dir: Path = ROOT / "openlane" / "runs") -> Path | None:
    hits = sorted((runs_dir / exp_id).glob("runs/*/results/final/gds/*.gds"))
    return hits[0] if hits else None


def options(res: dict) -> dict:
    """Three candidates to compare: the ranked pick, the fastest feasible run, the smallest feasible die."""
    feas = res["feasible"]
    out = {"pick": recommended(res), "fastest": None, "smallest": None}
    if feas:
        out["fastest"] = min(feas, key=lambda r: (r["clock_period_ns"], r["power_total_mw"]))
        out["smallest"] = min(feas, key=lambda r: (r["die_area_mm2"], r["power_total_mw"]))
    return out


def finalists(res: dict) -> list[dict]:
    """The recommended run plus the fastest feasible alternative (if different), with trade-off deltas."""
    ranked = res["ranked"]
    if not ranked:
        return []
    best = dict(ranked[0], label="Recommended")
    out = [best]
    fastest = min(ranked, key=lambda r: (r["clock_period_ns"], r["score"]))
    if fastest["exp_id"] != best["exp_id"]:
        f = dict(fastest, label="Fastest feasible")
        f["mhz_gain"] = 1000 / f["clock_period_ns"] - 1000 / best["clock_period_ns"]
        f["power_cost_pct"] = (f["power_total_mw"] / best["power_total_mw"] - 1) * 100
        out.append(f)
    return out


def verdict(k: dict, rec: dict | None) -> str:
    base = f"{k['feasible']} of {k['completed']} layouts meet timing."
    if not rec:
        return base + " No run satisfies the current constraints."
    return (f"{base} The best balanced pick runs at {1000 / rec['clock_period_ns']:.0f} MHz "
            f"in {rec['die_area_mm2']:.4f} mm² using {rec['power_total_mw']:.2f} mW.")
