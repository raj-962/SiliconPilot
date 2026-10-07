# Phase 3 - feasibility, Pareto analysis, constraints

Run: `make analyze` (needs `pip install matplotlib` for the PNGs; everything else is standard library).
Outputs: `results/processed/feasibility.csv`, `ranking.csv`, `results/plots/*.png`.

## Findings from the 18-run baseline matrix
- 6 of 18 runs are feasible: every 10 ns run. All 18 are DRC/LVS clean.
- Typical-corner fmax is 116-122 MHz for every run, whatever the clock target: the wall is a period of ~8.2-8.6 ns.
  8 ns misses by 0.3-0.4 ns, 6 ns by ~2.3 ns. 150 MHz is out of reach, so the constraint is now 100 MHz.
- Worst corner (slow/hot/low-V): 0 of 18 meet timing; worst-corner fmax is only 59-62 MHz. Reported as a caveat;
  OpenLane's own sign-off verdict is the typical corner.
- Area follows utilization (0.090 / 0.068 / 0.056 mm2 at 30 / 40 / 50 %); aspect ratio barely matters.
- Best balanced candidate: 10 ns, 50 % utilization, aspect 1.0 (0.0557 mm2, 9.25 mW, 0 antenna violations).

## Next measurement: the clock round
`stretch_clock_periods: [9, 8.5]` probes the wall. Cheapest useful run (4 new experiments, about 1 hour):
`python3 scripts/run_experiment.py --config config/docker.yaml --stretch --utilization 50`
then `make extract && make analyze`.
