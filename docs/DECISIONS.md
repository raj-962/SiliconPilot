# Project decisions

| Date | Decision | Reason |
| --- | --- | --- |
| 2026-10-07 | Minimum frequency constraint is 100 MHz (was 150) | 150 MHz is out of reach: every layout tops out at 116-122 MHz (typical corner). |
| 2026-10-07 | Final design objective: balanced. Selected: 10 ns clock, 50% utilization, aspect 1.0 | Best balanced score: 0.0557 mm2, 9.25 mW, 0 antenna violations. The 9 ns option adds 11 MHz for about 11% more power. |
| 2026-10-07 | Worst-corner (slow/hot/low-V) timing is not a requirement | Decided by the project owner. It stays reported in results.csv as a caveat: no layout meets it (about 60 MHz). |
| 2026-10-07 | Timing verdict = OpenLane's typical corner | Matches OpenLane's own sign-off check. |
