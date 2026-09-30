"""
t1_eval.py — max_green experiment (evaluation only). ONE (controller,max_green) task
over densities 1x/3x x seeds 42-51, window 08:00-09:00. Writes results/t1/<tag>.csv.

Controllers: maxpressure(headlink), V2_s0/s1/s2 (mask), actuated_y3/actuated_y3s (ref).
dqn_domain_random_s1 is SKIPPED: it runs the plain-predict path with obs_zone_m=0 and
enforce_max_green=False, so it has NO max_green mask to change.
"""
from __future__ import annotations
import argparse, os
from pathlib import Path
import pandas as pd

import evaluation as ev
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController

CKPT = {"V2_s0": "models/stage1/V2_s0/ck_40000_steps.zip",
        "V2_s1": "models/stage1/V2_s1/ck_50000_steps.zip",
        "V2_s2": "models/stage1/V2_s2/ck_150000_steps.zip"}
DENS = ["1x", "3x"]
SEEDS = list(range(42, 52))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--controller", required=True)   # maxpressure|V2_s0|..|actuated_y3|actuated_y3s
    ap.add_argument("--max-green", type=int, required=True)
    args = ap.parse_args()
    mg = args.max_green
    lab = args.controller
    out = Path("results/t1"); out.mkdir(parents=True, exist_ok=True)
    of = out / f"{lab}_mg{mg}.csv"
    if of.exists():
        return

    is_v2 = lab.startswith("V2")
    is_mp = lab == "maxpressure"
    is_act = lab.startswith("actuated")
    model = MaskedDQN.load(CKPT[lab]) if is_v2 else None
    ctrl = ("maxpressure" if is_mp else lab if is_act else "dqn")
    tram = ev.generate_tram_routes("08:00", "09:00")
    rows = []
    for dens in DENS:
        for seed in SEEDS:
            mp_ctrl = (MaxPressureController(zone_m=200.0, min_green=10, max_green=mg,
                                            delta_time=5, mode="headlink") if is_mp else None)
            r = ev.run_episode(ctrl, dens, seed, tram, model=model, mp_ctrl=mp_ctrl,
                               tram_service_mask=is_v2, tram_t_max=60.0, max_green=mg)
            rows.append({"controller": lab, "max_green": mg, "density": dens, "seed": seed,
                         "e3_mean": r["e3_mean"], "total_delay_s": r["total_delay_s"],
                         "n_departed": r["n_departed"], "n_arrived": r["n_arrived"],
                         "n_in_net": r["n_in_net"], "backlog": r["backlog"],
                         "gridlock": r["gridlock"],
                         "a_zone": r["delay_zone_completed"],
                         "b_else": r["delay_elsewhere_completed"],
                         "c_unfin": r["delay_unfinished"], "d_bklg": r["delay_backlog"],
                         "tram_delay_mean": r["tram_delay_mean"],
                         "tram_delay_max": r["tram_delay_max"],
                         "mw_l1_blocked_frac": r["mw_l1_blocked_frac"],
                         "ph0": r["phase_0_share"], "ph1": r["phase_1_share"],
                         "ph2": r["phase_2_share"]})
    try: os.unlink(tram)
    except OSError: pass
    pd.DataFrame(rows).to_csv(of, index=False)


if __name__ == "__main__":
    main()
