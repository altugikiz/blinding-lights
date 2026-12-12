"""
make_v2_demand.py (branch v2-junction-only) — properly generated demand for the
junction-only network, replacing the clone-based cut files (which are kept as
"clone demand (legacy)" and untouched).

Why: rl/results/v2net_checks.md showed the legacy 2x/3x cut files are tight clone
pairs/triplets (+2.13 s), 1.5x/2.5x add a fixed non-uniform 422-vehicle subset shifted by
24–48 min, and every evaluation seed shares the same arrival times.

This generator instead:
- takes the per-MOVEMENT base counts and routes from the junction-only 1x cut file
  (`sumo/v2/v2.passenger.1x.rou.xml`), where a movement = (first edge, last edge) of the
  cut route (each maps to a unique route);
- for demand level k, each movement gets round(k * base) vehicles;
- gives every vehicle an INDEPENDENT departure time ~ Uniform[0, 3600) s, drawn from a
  numpy Generator seeded with the demand seed (stationary over the hour, matching the flat
  base profile); vehicles are sorted by departure;
- vType / departLane / departSpeed copied from the cut files:
  vType id="veh_passenger" vClass="passenger"; departLane="best"; departSpeed="max".

Same (level, seed) -> identical file (deterministic). Trams are unchanged (real timetable).

PROVISIONAL: the turning shares (per-movement base counts) come from the synthetic
osmWebWizard 1x base demand, NOT measured turning counts; the random (uniform) arrival
process is an ASSUMPTION, not a measurement.
"""
from __future__ import annotations
import argparse
import os
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
BASE_1X = REPO / "sumo" / "v2" / "v2.passenger.1x.rou.xml"
VTYPE = '  <vType id="veh_passenger" vClass="passenger"/>'


def movements():
    """Return list of (first, last, route_edges_str, base_count) from the 1x cut file."""
    root = ET.parse(BASE_1X).getroot()
    agg = {}
    for v in root.findall("vehicle"):
        es = v.find("route").get("edges").split()
        key = (es[0], es[-1])
        if key not in agg:
            agg[key] = [" ".join(es), 0]
        agg[key][1] += 1
    # deterministic order: by (first, last)
    out = []
    for key in sorted(agg):
        route, cnt = agg[key]
        out.append((key[0], key[1], route, cnt))
    return out


def counts_for_level(movs, k):
    return [(f, l, r, round(k * base)) for (f, l, r, base) in movs]


def generate(level: float, seed: int, out_file: str, commit: str = "") -> str:
    movs = counts_for_level(movements(), level)
    rng = np.random.default_rng(seed)
    veh = []  # (depart, movement_index, route)
    for mi, (f, l, r, n) in enumerate(movs):
        for _ in range(n):
            veh.append((float(rng.uniform(0.0, 3600.0)), mi, r))
    veh.sort(key=lambda x: x[0])
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f"<!-- Generated junction-only demand. level={level} seed={seed} "
        f"generator=rl/make_v2_demand.py commit={commit or 'uncommitted'}.",
        "     Per-movement count = round(level * base), base = per-movement vehicle count "
        "of sumo/v2/v2.passenger.1x.rou.xml.",
        "     Departures: independent Uniform[0,3600) s from numpy default_rng(seed); "
        "stationary over the hour.",
        "     PROVISIONAL: turning shares from the synthetic osmWebWizard 1x base (not "
        "measured); uniform random arrivals are an ASSUMPTION, not a measurement. -->",
        "<routes>",
        VTYPE,
    ]
    for i, (dep, mi, r) in enumerate(veh):
        lines.append(f'  <vehicle id="g{mi}_{i}" type="veh_passenger" depart="{dep:.2f}" '
                     f'departLane="best" departSpeed="max">')
        lines.append(f'    <route edges="{r}"/>')
        lines.append("  </vehicle>")
    lines.append("</routes>")
    Path(out_file).write_text("\n".join(lines) + "\n", newline="\n")   # LF on every OS (sha256 in manifests)
    return out_file


def _git_commit():
    try:
        return subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True).stdout.strip()
    except Exception:
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=float, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    generate(args.level, args.seed, args.out, commit=_git_commit())
    n = sum(1 for _ in ET.parse(args.out).getroot().findall("vehicle"))
    print(f"wrote {args.out}: {n} vehicles (level={args.level}, seed={args.seed})")


if __name__ == "__main__":
    main()
