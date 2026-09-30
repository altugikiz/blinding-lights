"""
s3_eval.py — delay decomposition for ONE controller (S3).
Runs 1x/2x/3x x seeds 42-44, window 08:00, capturing the 4 delay components.
"""
from __future__ import annotations
import argparse, os
from pathlib import Path
import pandas as pd

import evaluation as ev
from masked_dqn import MaskedDQN
from stable_baselines3 import DQN
from max_pressure import MaxPressureController
from q2_eval import REGISTRY

SEEDS = [42, 43, 44]
DENS = ["1x", "2x", "3x"]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--label", required=True)
    args = ap.parse_args()
    ctrl, mpath, loader, tmask = REGISTRY[args.label]
    out = Path("results/s3"); out.mkdir(parents=True, exist_ok=True)
    of = out / f"{args.label}.csv"
    if of.exists():
        return
    model = None; mp_ctrl = None
    if loader == "masked": model = MaskedDQN.load(mpath)
    elif loader == "plain": model = DQN.load(mpath)
    if ctrl == "maxpressure":
        mp_ctrl = MaxPressureController(zone_m=200.0, min_green=10, max_green=60,
                                        delta_time=5, mode="headlink")
    tram = ev.generate_tram_routes("08:00", "09:00")
    rows = []
    for dens in DENS:
        for seed in SEEDS:
            r = ev.run_episode(ctrl, dens, seed, tram, model=model, mp_ctrl=mp_ctrl,
                               tram_service_mask=tmask, tram_t_max=60.0)
            rows.append({"label": args.label, "density": dens, "seed": seed,
                         "n_departed": r["n_departed"], "total_delay_s": r["total_delay_s"],
                         "a_zone_completed": r["delay_zone_completed"],
                         "b_elsewhere_completed": r["delay_elsewhere_completed"],
                         "c_unfinished": r["delay_unfinished"],
                         "d_backlog": r["delay_backlog"],
                         "n_in_net": r["n_in_net"], "backlog": r["backlog"],
                         "gridlock": r["gridlock"]})
    try: os.unlink(tram)
    except OSError: pass
    pd.DataFrame(rows).to_csv(of, index=False)


if __name__ == "__main__":
    main()
