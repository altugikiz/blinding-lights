"""
select_stage4.py (branch v2-junction-only) — stage-4 checkpoint selection.
See rl/configs/PROTOCOL_STAGE3.md "Checkpoint selection".

For one training run, validate every ck_*_steps.zip on the corrected env (sumo/v2s/,
generated demand, cut T3 trams, E3 override) over levels 1x/2x/3x × validation seeds
101,102, window 08:00-09:00, MASK ACTIVE (matches training). Among the checkpoints with
ZERO gridlocked validation episodes, pick the lowest mean car E3. Writes a per-run
validation CSV; prints the selected checkpoint.

Usage: python select_stage4.py --run models/stage3/V3mg60_s0 --max-green 60
"""
from __future__ import annotations
import os, sys, csv, re, argparse
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import numpy as np
import evaluation as ev
from masked_dqn import MaskedDQN
import make_v2_demand
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[1]
VAL_SEEDS = [101, 102]
VAL_LEVELS = ["1x", "2x", "3x"]
LEVELNUM = {"1x": 1.0, "2x": 2.0, "3x": 3.0}
WINDOW = "0809"
VAL_DIR = REPO / "rl" / "results" / "stage3" / "val_demand"


def val_demand(level, seed):
    VAL_DIR.mkdir(parents=True, exist_ok=True)
    out = VAL_DIR / f"val_{level}_{seed}.rou.xml"
    if not out.exists():
        make_v2_demand.generate(LEVELNUM[level], seed, str(out))
    n = sum(1 for _ in ET.parse(out).getroot().findall("vehicle"))
    return str(out), n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="models/stage3/<variant>_s<seed>")
    ap.add_argument("--max-green", type=int, required=True)
    a = ap.parse_args()
    run_dir = Path(a.run)
    variant_seed = run_dir.name
    cks = sorted(run_dir.glob("ck_*_steps.zip"),
                 key=lambda p: int(re.search(r"ck_(\d+)_steps", p.name).group(1)))
    out_csv = REPO / "rl" / "results" / f"stage4_val_{variant_seed}.csv"
    rows = []
    for ck in cks:
        steps = int(re.search(r"ck_(\d+)_steps", ck.name).group(1))
        model = MaskedDQN.load(str(ck))
        e3s, gridlocks = [], 0
        for level in VAL_LEVELS:
            for seed in VAL_SEEDS:
                route, sched = val_demand(level, seed)
                r = ev.run_episode("dqn", level, seed, E2.TRAM[WINDOW], model=model,
                                   tram_service_mask=True, tram_t_max=60.0,
                                   max_green=a.max_green, tram_force=True,
                                   net_file_override=V2SNET, route_file_override=route,
                                   jcd_free_spd=JCD_FREE_SPD, obs_outgoing=True)
                grid = int(r["n_arrived_cars"] < 0.9 * sched)
                gridlocks += grid
                e3s.append(r["e3_mean"])
                rows.append({"ckpt": steps, "level": level, "seed": seed,
                             "car_e3": r["e3_mean"], "tram_delay": r["tram_delay_mean"],
                             "n_arrived_cars": r["n_arrived_cars"], "n_scheduled": sched,
                             "gridlock": grid})
        mean_e3 = float(np.mean(e3s))
        print(f"[{variant_seed}] ck_{steps}: mean_car_e3={mean_e3:.3f} "
              f"gridlocks={gridlocks}/6", flush=True)
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader()
        w.writerows(rows)

    # selection: among zero-gridlock checkpoints, lowest mean car E3
    import pandas as pd
    df = pd.DataFrame(rows)
    agg = df.groupby("ckpt").agg(mean_e3=("car_e3", "mean"),
                                 gridlocks=("gridlock", "sum")).reset_index()
    zero = agg[agg.gridlocks == 0]
    if len(zero):
        sel = zero.sort_values("mean_e3").iloc[0]
        print(f"SELECTED {variant_seed}: ck_{int(sel.ckpt)} "
              f"mean_car_e3={sel.mean_e3:.3f} (zero-gridlock)", flush=True)
    else:
        print(f"SELECTED {variant_seed}: NONE (no zero-gridlock checkpoint)", flush=True)
    print(f"  wrote {out_csv}", flush=True)


if __name__ == "__main__":
    main()
