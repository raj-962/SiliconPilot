# Phase 2 notes: metrics extraction

## What was built

`src/metrics/` parses OpenLane 1.0.2 output into one record per experiment:

| Module | Reads | Produces |
|---|---|---|
| `area.py` | floorplan die/core reports, synthesis `stat.rpt`, step logs, `metrics.csv` | die/core/cell area, utilization, cell counts |
| `timing.py` | STA `*summary.rpt` files (signoff, multi-corner, cts, placement, synthesis) | slack, WNS, TNS, fmax, timing-met flags |
| `power.py` | STA `*power.rpt` | internal / switching / leakage / total power |
| `physical.py` | `metrics.csv`, `manufacturability.rpt` | DRC, LVS, antenna, wire length, vias |
| `extractor.py` | all of the above | `metrics.json`, `results/raw/<id>.json`, `results/processed/results.csv` |

The parsers were written against a real run of this design (10 ns clock, 40% utilization, 1.0 aspect
ratio) and the tests use a trimmed copy of that run's reports (`tests/fixtures/run_ok`).

## Findings from the first real run

| Metric | Value |
|---|---|
| Die area | 0.0686 mm^2 (256.6 x 267.3 um) |
| Synthesized cell area | 24,118 um^2, 2,464 cells, 123 flip-flops |
| Placed utilization | 41.4% (target 40%) |
| Typical-corner setup slack | +1.47 ns, so fmax is about 117 MHz |
| **Worst-corner setup slack** | **-6.89 ns** (slow corner), so fmax is about 59 MHz |
| Hold slack | +0.32 ns typical, +0.12 ns worst corner |
| Power | about 9.2 mW (estimate) |
| DRC / LVS | 0 violations / clean |
| Antenna | 1 pin + 1 net violation (reported, not fatal) |
| Runtime | 8 min 20 s |

Things worth knowing:

1. **The design does not reach the 150 MHz target.** `constraints.min_frequency_mhz` is 150, but at a
   10 ns clock the typical-corner fmax is only about 117 MHz. Tighter clocks make the resizer work harder, so
   the 8 ns and 6 ns runs may do better, but expect few or no runs to meet 150 MHz. Decide after the
   matrix finishes whether to lower the target or report it as "no configuration is feasible"
   (that is a legitimate finding).
2. **Two definitions of "timing met".** OpenLane declares success from the typical corner alone, so
   `timing_met` follows it. The fast/slow/typical multi-corner analysis is much harsher (-6.89 ns here).
   Both are in `results.csv`; the dashboard should show both.
3. **Power values in OpenLane's `metrics.csv` are labelled uW but are watts.** The parser reads the
   OpenSTA power report directly and converts to mW. They are vectorless estimates.
4. **`git_commit` in `metadata.json` was OpenLane's commit, not SiliconPilot's**, because the project
   folder sits inside the OpenLane git checkout and has no repository of its own. Run
   `git init` inside `SiliconPilot` (or move the folder out) and commit, so later runs record the right
   commit. Runs already finished keep the old value.
5. **Failed runs still produce a `metrics.csv`** (mostly `-1` markers). `-1` is converted to empty,
   never to a number.

## Limitations

- The failure-path tests use *synthetic* damage to a real success folder (missing reports, `-1`
  markers, garbage text). Send a real failed run folder when one appears and a fixture of it will be added.
- Only OpenLane 1.0.2 report layouts are parsed. OpenLane 2 uses different folder names.
- Per-corner results are reduced to "typical" and "worst of all corners"; individual fast/slow/typical
  numbers are not broken out.
- Feasibility checks (area and frequency limits) and Pareto analysis are Phase 3.
