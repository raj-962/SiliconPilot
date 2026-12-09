import csv
from pathlib import Path

from src.analysis.explore import (analyse, classify, clock_wall, dominates, load_results, pareto_front,
                                  rank, write_csvs)

ROOT = Path(__file__).resolve().parents[1]


def row(clk=10, area=0.06, power=9.0, fmax=117.0, slack=1.0, met=True, clean=True, completed=True, **kw):
    return {"exp_id": f"e{clk}_{area}_{power}", "clock_period_ns": clk, "target_mhz": 1000 / clk,
            "utilization_target_pct": 40, "aspect_ratio": 1.0, "die_area_mm2": area, "power_total_mw": power,
            "fmax_mhz": fmax, "setup_slack_ns": slack, "timing_met": met, "physically_clean": clean,
            "completed": completed, "antenna_violations": 0, "timing_met_all_corners": False,
            "fmax_worst_corner_mhz": 60.0, **kw}


def test_classify_reasons():
    assert classify(row(), 0.1, 100) == (True, [])
    ok, why = classify(row(met=False, slack=-0.4), 0.1, 100)
    assert not ok and "setup violated" in why[0]
    assert "fmax" in classify(row(), 0.1, 150)[1][0]
    assert "area" in classify(row(area=0.2), 0.1, 100)[1][0]
    assert "DRC" in classify(row(clean=False), 0.1, 100)[1][0]
    assert classify(row(completed=False, fmax=None, area=None), 0.1, 100)[1] == ["flow did not finish"]


def test_dominance_and_front():
    a, b, c = row(area=0.05, power=9, fmax=120), row(area=0.06, power=10, fmax=110), row(area=0.04, power=12, fmax=100)
    assert dominates(a, b) and not dominates(b, a) and not dominates(a, a)
    front = pareto_front([a, b, c])
    assert a in front and c in front and b not in front       # c is smaller, so it is not dominated


def test_rank_prefers_small_area_for_area_objective():
    small, fast = row(area=0.05, fmax=100), row(area=0.09, fmax=120)
    assert rank([small, fast], "area")[0] is small
    assert rank([small, fast], "timing")[0] is fast
    assert rank([]) == []


def test_clock_wall():
    w = clock_wall([row(10, fmax=117), row(8, fmax=120, met=False), row(6, fmax=122, met=False)])
    assert w["best_fmax_mhz"] == 122 and w["tightest_met_clock_ns"] == 10 and w["min_period_ns"] == 8.2


def test_real_phase2_results_end_to_end(tmp_path):
    results = ROOT / "results" / "processed" / "results.csv"
    if not results.is_file():
        return
    rows = load_results(results)
    res = analyse(rows, 0.10, 100)
    # Whatever the data (18 or 22 runs), every feasible run must satisfy the constraints and the
    # pareto/ranking sets must come from the feasible runs.
    assert res["feasible"]
    assert all(r["completed"] and r["physically_clean"] and r["timing_met"] and r["die_area_mm2"] <= 0.10
               and r["fmax_mhz"] >= 100 for r in res["feasible"])
    feas = {r["exp_id"] for r in res["feasible"]}
    assert {r["exp_id"] for r in res["pareto"]} <= feas and {r["exp_id"] for r in res["ranked"]} <= feas
    write_csvs(res, tmp_path)
    with open(tmp_path / "feasibility.csv") as fh:
        assert len(list(csv.DictReader(fh))) == len(rows)
