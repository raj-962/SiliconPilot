# SiliconPilot - final report

## 1. Problem
Choosing clock period, core utilization and aspect ratio by hand is slow and unrepeatable. SiliconPilot
automates the RTL-to-GDSII flow for a 16-bit calculator (adder/subtractor, sequential divider, operand and
result registers, controller FSM) and explores the design space with measurements instead of guesses.

## 2. Method
1. **Foundation** - YAML config -> deterministic experiment IDs -> one isolated folder per run -> RTL
   verification gate (testbench must pass) -> OpenLane 1.0.2 (Docker, Sky130A).
2. **Metrics** - per run: die area, setup/hold slack, fmax = 1000 / (clock - setup slack), vectorless OpenSTA
   power, DRC/LVS, antenna violations, wire length; combined into `results/processed/results.csv`.
3. **Analysis** - a run is *feasible* if it finished, is DRC/LVS clean, meets typical-corner timing, has die area
   <= 0.10 mm2 and fmax >= 100 MHz. Pareto front over (area, power, fmax) among feasible runs; ranking by a
   weighted min-max score (balanced 0.4 area / 0.3 power / 0.3 fmax).
4. **Dashboard** - Streamlit app (light/dark) with overview, feasibility map, all runs, trade-offs,
   recommended design and an explainer.
5. **Validation** - rerun the selected design from scratch and compare metrics; package the deliverables.

## 3. Results
- 22 experiments completed; 9 feasible; 5 Pareto-optimal. All layouts are DRC/LVS clean.
- Every layout tops out at about 116-122 MHz (typical corner), whatever the clock target; the speed wall is a
  period of about 8.5 ns. 150 MHz is out of reach, so the minimum was set to 100 MHz.
- Area follows utilization (about 0.090 / 0.068 / 0.056 mm2 at 30 / 40 / 50 %); aspect ratio barely matters.
- **Selected design (balanced):** 10 ns clock, 50 % utilization, aspect 1.0, experiment
  `calculator_baseline_c10_u50_a1_b20999`: 0.0557 mm2, 9.25 mW, fmax 117.8 MHz, setup slack 1.51 ns,
  0 antenna violations. A 9 ns option adds about 11 MHz for about 11 % more power.

## 4. Reproducibility
The selected design was rerun from scratch (`--force`) and compared with the first run
(`results/validation/repro_report.md`). **Result: PASS.** All 11 compared metrics matched with zero
difference: status success, die area 0.055679 mm2, setup slack 1.51 ns, hold slack 0.32 ns, fmax 117.79 MHz,
power 9.25 mW, wire length 77,527 um, 0 antenna violations, DRC clean, LVS clean, timing met.
The GDSII files are not byte-identical; the cause was not investigated (GDS files can carry timestamps),
and since every measured metric is identical the layouts are treated as equivalent.

## 5. Limitations
- Worst-corner (slow/hot/low-V) timing is not met by any layout (about 60 MHz). By project decision the
  typical corner is the verdict, as in OpenLane's own sign-off check; this is a caveat, not a pass.
- Power is a vectorless estimate, not measured from simulation activity.
- One RTL implementation was explored; the adder-variant experiment (`designs/calculator/variants`) is optional
  and not part of these results.

## 6. Repository map
`src/` library, `scripts/` command-line tools, `config/` experiment definitions, `designs/` RTL and testbench,
`tests/` unit tests, `dashboard/` app, `docs/` notes and decisions, `results/` data, plots and validation.
