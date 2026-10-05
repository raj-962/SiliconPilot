# Phase 1 notes

## 1. RTL bug found and fixed in `divider_16_seq.v`

A self-checking testbench (426 checks: directed corner cases plus 200 seeded random operations
against an integer reference model) found that the calculator returned wrong results after any
divide. The original single-pass testbench never exposed it because it printed each result
immediately and never re-checked the result register.

**Cause 1: `done` never cleared.** After a divide, `done` stayed high until the next accepted
`start`. The next divide therefore finished instantly with the previous quotient.

**Cause 2: a redundant second divide.** The FSM keeps `div_en` (the divider's `start` input) asserted for one extra
cycle after the divider finishes, so the idle divider launched a second divide. About 16
cycles later that divide finished and overwrote the result register, corrupting whatever operation
had run in between.

**Fix (two lines, in `divider_16_seq.v`):**

```verilog
done <= 1'b0;                              // done is a one-cycle pulse
if (start && !busy && !done) begin         // ignore start while done is high
```

Verified by ablation: with only the start-gate, 151 of 426 checks fail; with only the pulse, 417 fail;
with both, all 426 pass. The original testbench stimulus gives identical output on the fixed RTL.

**Lint errors fixed in the same file.** OpenLane's Verilator lint step rejected the original divider
with six `BLKANDNBLK` errors, because `R`, `Q` and `bit_cnt` were assigned with both blocking (`=`)
and non-blocking (`<=`) assignments. The divider's step logic is now computed with `wire`s and every
register uses `<=` only. Cycle-for-cycle behaviour is unchanged: all 426 checks still pass and your
original testbench prints identical output. `operand_reg.v` and `result_reg.v` also gained the
missing final newline. Run `make lint` (needs `verilator`) to see the remaining warnings, which
OpenLane does not treat as fatal.

**Impact on your existing GDSII:** the RTL changed, so the physical result of the original
`calculator_rtl_gds2` run is for the buggy design. The fix is tiny (one gating term), so expect
area/timing to be nearly identical, but regenerate any numbers you plan to quote.

## 2. Verification gate

`designs/calculator/tb/tb_calculator_top.v` prints a machine-readable verdict:

```
TB_SUMMARY tests=426 pass=426 fail=0
TB_RESULT: PASS
```

`src/runner/verify.py` requires the pass marker, zero failures, a non-zero test count and clean
simulator exits. Compile errors, timeouts and missing testbenches all fail the gate.

## 3. What has been tested and what has not

**Tested here (33 unit tests, all passing):** config loading, `extends`, validation, experiment
generation and IDs, the verification gate on good and deliberately broken RTL, and the whole runner
using a **fake OpenLane process** (success, failure, exit-0-without-GDS, timeout, gate blocking,
caching, batch index).

**Not tested: a real OpenLane run.** The build environment had no OpenLane, Yosys or OpenROAD.
Verify these on your machine before relying on them:

1. `make list` shows the OpenLane you expect (`openlane2` or `openlane1`).
2. `make run-one` produces `openlane/runs/<id>/runs/run/final/gds/calculator_top.gds`.
3. The config keys `CLOCK_PERIOD`, `FP_CORE_UTIL`, `FP_ASPECT_RATIO`, `FP_SIZING` and
   `VERILOG_FILES: dir::src/*.v` are accepted by your version. If your version rejects one, add
   or override keys under `openlane.extra_config` in the YAML, or edit
   `openlane/templates/base_config.json`.
4. Stage detection (`stages_reached`) is best-effort from OpenLane's folder names and is only
   informational. Success is decided by exit code plus the presence of a GDSII file.

## 4. Known limitations (planned for later phases)

- Experiments run sequentially; batching/parallelism comes with the experiment campaign (Phase 3).
- No metrics extraction yet (area, WNS/TNS, DRC/LVS): Phase 2.
- Verilator still reports non-fatal warnings (unused `carry_out`, incomplete `case` default in the FSM,
  `reset` used both synchronously and asynchronously, a 1-bit operand in the adder). They do not stop
  the flow; clean them up only if time allows.

## 5. Running OpenLane 1 through Docker (what worked on the dev machine)

A natively built OpenLane 1.0.2 refuses to start (container-manifest and PDK-version checks) and needs
OpenROAD on the host. `config/docker.yaml` runs the flow inside the OpenLane Docker image instead:

```bash
make run-one CONFIG=config/docker.yaml
```

It uses `mode: custom` with a `docker run ...` argv, mounts `/openlane`, `$HOME` and the PDK root,
and passes `-ignore_mismatches` so a locally built PDK is accepted. Adjust the image tag and paths
to your machine. Every experiment uses the same PDK build, so results stay comparable with each other.
