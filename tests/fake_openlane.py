"""Stand-in for OpenLane used by the runner tests.

usage: fake_openlane.py <exp_dir> <tag>     (behaviour chosen by FAKE_OPENLANE_MODE)
  ok       -> create step folders and final/gds/<design>.gds, exit 0
  fail     -> create synthesis + floorplan folders, exit 1
  nogds    -> create folders, exit 0 without a GDS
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
sys.exit(0)
