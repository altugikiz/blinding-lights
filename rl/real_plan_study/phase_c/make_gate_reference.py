"""
make_gate_reference.py — DRY RUN ONLY. Reproduces the 4 gate episodes of jobs.json["gate"] on this
machine with the ORIGINAL study functions (rp_health.rl_episode / rp_health.baseline_episode,
design v2) and writes them in the health_episodes.csv format, for
`phase_c_kaggle.py --dry-run --gate-reference <csv>`. Because the gate itself runs the Phase C
episode code (pc_episode), a PASS against this file also shows pc_episode == rp_health.

Validation seed 101 only (rp_health refuses evaluation seeds). Demand files go to --work.

Usage: python make_gate_reference.py --kaggle-health <health_episodes.csv @831acc1>
           --models <dir holding phase_b_v2/<run>/final.zip> --work <dir> --out <csv>
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "cloud"))
import platform_check as PC          # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kaggle-health", required=True)
    ap.add_argument("--models", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sumo-home", default=None)
    a = ap.parse_args()
    PC.setup_sumo(a.sumo_home)
    import pc_episode as PE
    PE.redirect_demand(a.work)
    import torch as th
    th.set_num_threads(1)
    import rp_health as H
    from rp_masked_dqn import RPMaskedDQN
    header = next(csv.reader(open(a.kaggle_health)))
    jobs = json.load(open(PE.JOBS_JSON))
    rows = []
    for e in jobs["gate"]["episodes"]:
        PE.check_seed(e["seed"], dry_run=True)
        if e["kind"] == "rl":
            model = RPMaskedDQN.load(str(Path(a.models) / "phase_b_v2" / e["name"] / "final.zip"), device="cpu")
            r = H.rl_episode(model, e["density"], e["seed"], e["window"], design="v2")
            tag = f"{e['name']}_{e['density']}_{e['seed']}"
        else:
            r = H.baseline_episode(e["name"], e["density"], e["seed"], e["window"], design="v2")
            tag = f"{e['name'].replace(':', '-')}_{e['density']}_{e['seed']}"
        res = {"tag": tag, "kind": e["kind"], "name": e["name"], "density": e["density"],
               "seed": e["seed"], "window": e["window"], **r}
        rows.append(json.loads(json.dumps(res, default=str)))
        print(f"{tag}: car {r['car_e3']} tram {r['tram_delay']} gridlock {r['gridlock']}", flush=True)
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
