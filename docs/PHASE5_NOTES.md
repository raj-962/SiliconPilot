# Phase 5 - validation and submission

Goal: prove the chosen design is reproducible, then package everything for submission (due 31 Oct 2026).

## Runbook (on the machine that has Docker + OpenLane and the `openlane/runs` folder)
Keep at least 2 GB free (`df -h .`; `make slim` previews cleanup). Activate the venv first.

```bash
source .venv/bin/activate
make test                                   # expect all tests pass
make verify                                 # expect TB_RESULT: PASS
make repro-snapshot                         # 1. save the first run's numbers for the selected design
nohup python3 -u scripts/run_experiment.py --config config/docker.yaml \
      --only calculator_baseline_c10_u50_a1_b20999 --force > repro.log 2>&1 &
tail -f repro.log                           # 2. one run, about 10-15 minutes; Ctrl+C stops watching only
make extract                                # 3. refresh results.csv from the rerun
make repro-compare                          # 4. PASS/FAIL table -> results/validation/repro_report.md
make analyze                                # selection must be unchanged
make package                                # 5. dist/siliconpilot_submission.zip
```

`repro-compare` refuses to pass if the results row was not refreshed (it checks the run timestamp), so a
forgotten rerun cannot produce a false PASS.

## Tolerances
Exact: status, antenna violations, DRC/LVS flags, timing verdict. Slack +-0.01 ns, fmax +-0.5 MHz,
area +-0.1 %, power +-1 %, wire length +-0.5 %. OpenROAD is normally deterministic, so identical numbers are expected.

## Submission checklist
- [ ] `make test` and `make verify` pass
- [ ] `results/validation/repro_report.md` says PASS
- [ ] `make package` reports GDSII included and repro report included
- [ ] README and `docs/FINAL_REPORT.md` read through; fill in the reproducibility result and your name
- [ ] Zip opened once on another folder/machine and `make test` run there
