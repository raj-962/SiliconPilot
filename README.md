# SiliconPilot

Automated RTL-to-GDSII design-space exploration for a 16-bit calculator, using OpenLane 1 and Sky130A.
It runs a matrix of clock / utilization / aspect-ratio experiments, extracts timing, area, power and
physical-check metrics, finds the feasible and Pareto-optimal designs, recommends one, and shows it all
in a dashboard. Status: Phases 1-4 complete (Foundation, Metrics, Analysis, Dashboard); Phase 5 (validation and
submission) tooling is ready and waits for the reproducibility rerun. See `docs/FINAL_REPORT.md` for method and findings.

Phase 5 commands: `make repro-snapshot`, then rerun with `--force`, `make extract`, `make repro-compare`,
`make package` (details in `docs/PHASE5_NOTES.md`).

```
YAML config -> experiment matrix -> RTL verification gate -> OpenLane -> metrics.json -> results.csv
```

## Quick start

```bash
make install                 # PyYAML + pytest
make test                    # 33 unit tests (no OpenLane needed)
make verify                  # simulate the testbench: expect TB_RESULT: PASS
make list                    # print the 18-experiment matrix and which OpenLane was detected
make dry-run                 # create 2 experiment folders and run the gate, skip OpenLane

make run-one                 # ONE full RTL-to-GDSII run (clock 10 ns, util 40%, aspect 1.0)
make run-one CLOCK=8 UTIL=50 ASPECT=1.2
make run-all                 # the whole matrix (18 runs); metrics are extracted automatically
make extract                 # (re)build results/processed/results.csv from finished runs, any time
make run-stretch             # plus the stretch clock period (24 runs)
```

Requires Icarus Verilog (`iverilog`, `vvp`) for the verification gate and OpenLane for real runs.

### Pointing the runner at your OpenLane

`openlane.mode: auto` (in `config/default.yaml`) picks, in order:

1. **OpenLane 2** if an `openlane` command is on `PATH`.
2. **OpenLane 1** if `$OPENLANE_ROOT/flow.tcl` exists.

Anything else (Docker wrappers, wrapper scripts) works with `mode: custom` and an argv template:

```yaml
openlane:
  mode: custom
  command: ["docker", "run", "--rm", "-v", "{exp_dir}:{exp_dir}", "my-openlane-image",
            "openlane", "--run-tag", "{tag}", "{config}"]
```

Placeholders: `{exp_dir} {config} {tag} {design} {pdk} {scl}`. `make list` prints what was detected.

## What one experiment produces

Each experiment gets an isolated folder, `openlane/runs/<experiment_id>/`:

| File | Purpose |
|---|---|
| `src/` | copy of the exact RTL that was verified and synthesized |
| `config.json` | generated OpenLane config (`CLOCK_PERIOD`, `FP_CORE_UTIL`, `FP_ASPECT_RATIO`, ...) |
| `experiment.json` | the experiment's parameters |
| `metadata.json` | git commit, config hash, PDK, tool versions, UTC timestamp |
| `verify.json`, `logs/verify.log` | verification-gate verdict and simulator output |
| `logs/openlane.log` | full OpenLane output |
| `runs/<tag>/` | OpenLane's own reports and results, including `final/gds/*.gds` |
| `status.json` | outcome: `success`, `failed_verification`, `failed_openlane`, `timeout`, `error`, `dry_run` |

`results/processed/run_index.csv` summarises every experiment (status, stages reached, runtime).

## Metrics (Phase 2)

`make extract` (also run automatically after `make run-all`) parses each finished run's OpenLane
reports into `openlane/runs/<id>/metrics.json`, copies it to `results/raw/<id>.json`, and writes
`results/processed/results.csv`. Commit `results/`; `openlane/runs/` is git-ignored.

Failed and partial runs are kept as rows: whatever they did not produce is empty, and `status` and
`reason` say why. A few columns need care:

| Column(s) | Meaning |
|---|---|
| `setup_slack_ns`, `fmax_mhz`, `timing_met` | **Typical corner**, the same corner OpenLane uses for its own verdict. `fmax_mhz = 1000 / (clock - slack)` |
| `worst_corner_*`, `fmax_worst_corner_mhz`, `timing_met_all_corners` | Worst of the fast, slow and typical library corners. Much stricter: designs often pass typical and fail slow |
| `timing_stage` | `signoff`, or an earlier stage (`cts`, `placement`, `synthesis`) for runs that died before signoff; estimated, not final |
| `power_*` | Vectorless OpenSTA **estimates**: fine for comparing configurations, not sign-off power |
| `physically_clean` | Routing DRC + Magic DRC + LVS all zero. Antenna violations are counted separately in `antenna_violations` |
| `die_area_mm2` | Die area; `core_area_um2` core area; `synth_area_um2` cell area after synthesis; `placed_cell_area_um2` after global routing |
Experiment IDs look like `calculator_baseline_c10_u40_a1_13bf8d` and are deterministic: the same
parameters always give the same ID.

A run only counts as `success` if OpenLane exits 0 **and** a final GDSII exists. A failed
verification stops that experiment before OpenLane starts. Re-running skips experiments that already
succeeded (`--force` to redo).

## Configuration

`config/default.yaml` defines the project, PDK, constraints and exploration space.
`area.yaml`, `timing.yaml` and `balanced.yaml` use `extends: default.yaml` and override only what differs.
`constraints.max_area_mm2` is in mm^2 and is a placeholder: recalibrate it after the first real run.

## Layout

```
config/       YAML presets
designs/calculator/{rtl,tb,variants}
openlane/{templates,runs}
src/{config,runner,metrics,analysis,reporting}   analysis/reporting arrive in later phases
scripts/{run_experiment.py,extract_results.py}
tests/        unit tests, including a fake OpenLane to test the runner
results/      raw/ (metrics.json per run), processed/ (results.csv, run_index.csv), plots/ later
docs/{PHASE1_NOTES.md,PHASE2_NOTES.md}
```

See `docs/PHASE1_NOTES.md` for the RTL bug found and fixed during verification, and for what has and
has not been tested.
