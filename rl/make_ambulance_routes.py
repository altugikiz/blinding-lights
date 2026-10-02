"""
make_ambulance_routes.py — seeded ambulance route file for the ambulance-priority
evaluation.

PROVENANCE / PROVISIONAL
------------------------
- The ambulance vType is copied verbatim from `sumo/osm.ambulance_hard.rou.xml`
  (vClass=emergency, has.bluelight.device="false", length=5.5, width=2.1,
  speedFactor=1.4, maxSpeed=22.2). These are PROVISIONAL stress-test parameters, not
  measured ambulance characteristics. The bluelight device stays OFF.
- The two routes are the *supported* ambulance movements through the controlled
  junction found in Step 0 (a movement is "supported" iff some phase gives its signal
  link a protected 'G'):
    * WEST  = baha_north straight  (edge 336112873#4 -> out 91763916#7), protected 'G'
              in phases 1 and 2; route edges taken from the hand-timed
              osm.ambulance_hard.rou.xml WEST routes.
    * EAST  = meltem_east straight (edge 91763916#5  -> out 91763916#7), protected 'G'
              in phase 0; route edges taken from the EAST routes.
  The two unsupported hand-timed movements (NORTH = baha_south straight, SOUTH =
  meltem_west left; both permissive 'g' only) are deliberately NOT used here.
- 8 ambulances per hour is a STRESS LEVEL for the priority mechanism, NOT a measured
  ambulance frequency. Depart times are drawn uniformly at random in [120 s, 3300 s]
  from the episode seed (numpy default_rng(seed)). The same seed therefore reproduces
  the same departures, giving a paired OFF/ON design.
- Network and base demand are PROVISIONAL (see CLAUDE.md "Network provenance" /
  "Demand provenance").
"""
from __future__ import annotations
import argparse
from pathlib import Path

import numpy as np

# Supported movements (Step 0). label -> route edge string (ends on the junction exit).
SUPPORTED_ROUTES = {
    "west_baha_north": "336112873#1 336112873#3 336112873#4 91763916#7",
    "east_meltem_east": "91763916#2 91763916#3 91763916#5 91763916#7",
}

VTYPE = (
    '    <vType id="ambulance" vClass="emergency" color="1,1,1" speedFactor="1.4"\n'
    '           speedDeviation="0.0" emergencyDecel="9.0" has.bluelight.device="false"\n'
    '           length="5.5" width="2.1" maxSpeed="22.2"/>'
)


def generate(seed: int, out_file: str, n: int = 8,
             t_lo: float = 120.0, t_hi: float = 3300.0) -> str:
    rng = np.random.default_rng(seed)
    departs = sorted(float(rng.uniform(t_lo, t_hi)) for _ in range(n))
    labels = list(SUPPORTED_ROUTES.keys())
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<!-- Seeded ambulance scenario. seed={seed}, n={n}, depart~U[{t_lo:.0f},'
        f'{t_hi:.0f}] s. Supported movements only (see make_ambulance_routes.py header).',
        '     PROVISIONAL stress test, not a measured ambulance frequency; bluelight OFF.',
        '     Network + base demand PROVISIONAL (CLAUDE.md). -->',
        "<routes>",
        VTYPE,
        "",
    ]
    for i, dep in enumerate(departs):
        lbl = labels[i % len(labels)]
        edges = SUPPORTED_ROUTES[lbl]
        lines.append(
            f'    <vehicle id="amb_{i}_{lbl}" type="ambulance" depart="{dep:.1f}" '
            f'departLane="best" departSpeed="max">')
        lines.append(f'        <route edges="{edges}"/>')
        lines.append("    </vehicle>")
    lines.append("</routes>")
    Path(out_file).write_text("\n".join(lines) + "\n")
    return out_file


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out-file", required=True)
    ap.add_argument("--n", type=int, default=8)
    args = ap.parse_args()
    generate(args.seed, args.out_file, args.n)
    print(f"wrote {args.out_file} (seed={args.seed}, n={args.n})")


if __name__ == "__main__":
    main()
