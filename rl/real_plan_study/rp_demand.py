"""
rp_demand.py — demand files for the real-plan study (PREREGISTRATION §5).

main:  rl/make_v2_demand.generate(level, seed)  (unchanged generator)
sens:  the main file with every vehicle whose route crosses the junction via a U-turn link
       removed (deterministic; derived from the main file). Each removal is recorded in a
       ledger CSV (rl/results/real_plan_study/demand/uturn_removed.csv).
"""
from __future__ import annotations

import csv
import os
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from rp_config import RES, UTURN_PAIRS, LEVELNUM

DEMAND_DIR = RES / "demand"
LEDGER = DEMAND_DIR / "uturn_removed.csv"


def _atomic_write(path: Path, text: str):
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    with os.fdopen(fd, "w", newline="\n") as f:      # LF on every OS (demand sha256 in manifests)
        f.write(text)
    os.replace(tmp, path)


def main_file(level: float, seed: int, out_dir: Path | None = None) -> str:
    import make_v2_demand
    d = out_dir or DEMAND_DIR
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"gen_{level}_{seed}.rou.xml"
    if not out.exists():
        tmp = d / f".gen_{level}_{seed}.{os.getpid()}.tmp"
        make_v2_demand.generate(level, seed, str(tmp))
        os.replace(tmp, out)
    return str(out)


def uses_uturn(edges: list[str]) -> bool:
    return any((a, b) in UTURN_PAIRS for a, b in zip(edges, edges[1:]))


def sens_file(level: float, seed: int, out_dir: Path | None = None) -> str:
    """Main file minus U-turn trips. Text-level filter keeps every other byte identical."""
    d = out_dir or DEMAND_DIR
    src = Path(main_file(level, seed, d))
    out = d / f"gen_{level}_{seed}_noUturn.rou.xml"
    if out.exists():
        return str(out)
    lines = src.read_text().split("\n")
    kept, removed, i = [], [], 0
    while i < len(lines):
        ln = lines[i]
        if ln.lstrip().startswith("<vehicle ") and i + 2 < len(lines) and "<route edges=" in lines[i + 1]:
            edges = lines[i + 1].split('edges="')[1].split('"')[0].split()
            vid = ln.split('id="')[1].split('"')[0]
            if uses_uturn(edges):
                removed.append((vid, edges))
                i += 3          # <vehicle>, <route/>, </vehicle>
                continue
        kept.append(ln)
        i += 1
    kept.insert(kept.index("<routes>") + 1,
                f"  <!-- SENSITIVITY demand: {src.name} minus {len(removed)} U-turn trips "
                f"(rl/real_plan_study/rp_demand.py). -->")
    _atomic_write(out, "\n".join(kept))
    # ledger (append; one row per removed vehicle)
    new = not LEDGER.exists()
    with open(LEDGER, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["level", "seed", "vehicle_id", "uturn_pair"])
        for vid, edges in removed:
            pair = [f"{a}->{b}" for a, b in zip(edges, edges[1:]) if (a, b) in UTURN_PAIRS][0]
            w.writerow([level, seed, vid, pair])
    return str(out)


def demand_file(scenario: str, density: str, seed: int) -> str:
    lv = LEVELNUM[density]
    return sens_file(lv, seed) if scenario == "sens" else main_file(lv, seed)


def prepare(scenarios, densities, seeds):
    """Generate every needed file sequentially BEFORE a parallel batch (no write races)."""
    out = []
    for sc in scenarios:
        for d in densities:
            for s in seeds:
                out.append(demand_file(sc, d, s))
    return out


def n_scheduled(path: str) -> int:
    """Definition A: count of <vehicle> elements in the demand file."""
    return sum(1 for _ in ET.parse(path).getroot().findall("vehicle"))
