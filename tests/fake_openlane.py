"""Stand-in for OpenLane used by the runner tests.

usage: fake_openlane.py <exp_dir> <tag>     (behaviour chosen by FAKE_OPENLANE_MODE)
  ok       -> create step folders and final/gds/<design>.gds, exit 0
  fail     -> create synthesis + floorplan folders, exit 1
  nogds    -> create folders, exit 0 without a GDS
  timing   -> full flow + GDS, then exit 255 with OpenLane's setup-violation error
  step     -> full flow + GDS but a step crashes (exit 1)
  enospc   -> a step dies with 'no space left on device' (exit 1)
  hang     -> sleep for a long time
"""
import json
import os
import sys
import time
from pathlib import Path

exp_dir, tag = Path(sys.argv[1]), sys.argv[2]
mode = os.environ.get("FAKE_OPENLANE_MODE", "ok")
run = exp_dir / "runs" / tag
design = json.loads((exp_dir / "config.json").read_text())["DESIGN_NAME"]
print("fake openlane starting, mode =", mode, flush=True)

if mode == "hang":
    time.sleep(60)
def step_dir(name):
    (run / name).mkdir(parents=True, exist_ok=True)
    (run / name / "step.log").write_text("done")


for step in ("05-yosys-synthesis", "10-openroad-floorplan"):
    step_dir(step)
if mode == "fail":
    print("ERROR: floorplan failed", flush=True)
    sys.exit(1)
for step in ("20-openroad-globalplacement", "30-openroad-cts", "40-openroad-detailedrouting",
             "50-magic-drc", "51-netgen-lvs", "52-magic-streamout"):
    step_dir(step)
if mode != "nogds":
    gds = run / "final" / "gds" / f"{design}.gds"
    gds.parent.mkdir(parents=True, exist_ok=True)
    gds.write_bytes(b"GDS")
if mode == "timing":
    print("[ERROR]: There are setup violations in the design at the typical corner. Please refer to 'x.rpt'.", flush=True)
    sys.exit(255)
if mode == "enospc":
    print("[ERROR]: Step 28 (parasitics_sta) failed with error:", flush=True)
    print("-code 1 -level 0 -errorcode {POSIX ENOSPC {no space left on device}} -errorinfo {error copying x}", flush=True)
    sys.exit(1)
if mode == "step":
    print("[ERROR]: Step 23 (routing) failed with error:", flush=True)
    sys.exit(1)
sys.exit(0)
