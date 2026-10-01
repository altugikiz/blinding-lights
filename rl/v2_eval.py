"""
v2_eval.py — stage-2 final evaluation of ONE controller-config in ONE window.
Grid: 1x/2x/3x x seeds 42-51. Writes results/v2s2/<label>_<window>.csv.
"""
from __future__ import annotations
import argparse, os
from pathlib import Path
import pandas as pd

import evaluation as ev
from masked_dqn import MaskedDQN
from stable_baselines3 import DQN
from max_pressure import MaxPressureController

# B4: selected checkpoints repointed to the tracked rl/models/final/ copies
# (byte-identical; sha256 verified against rl/models/final/README.md). The flat
# final/ filenames are <variant>_s<seed>_ck_<steps>_steps.zip.
S2 = "models/final"
S1 = "models/final"
# label -> (ctrl, model_path, loader, tram_service_mask, tram_force, max_green)
REG = {
    # stage-2 selected, WITH mask
    "V2mg40_s0_mask": ("dqn", f"{S2}/V2mg40_s0_ck_190000_steps.zip", "masked", True, True, 40),
    "V2mg40_s1_mask": ("dqn", f"{S2}/V2mg40_s1_ck_190000_steps.zip", "masked", True, True, 40),
    "V2mg40_s2_mask": ("dqn", f"{S2}/V2mg40_s2_ck_10000_steps.zip",  "masked", True, True, 40),
    "V4a_s0_mask":    ("dqn", f"{S2}/V4a_s0_ck_90000_steps.zip",     "masked", True, True, 40),
    "V4a_s1_mask":    ("dqn", f"{S2}/V4a_s1_ck_130000_steps.zip",    "masked", True, True, 40),
    "V4a_s2_mask":    ("dqn", f"{S2}/V4a_s2_ck_30000_steps.zip",     "masked", True, True, 40),
    "V4b_s0_mask":    ("dqn", f"{S2}/V4b_s0_ck_20000_steps.zip",     "masked", True, True, 40),
    "V4b_s1_mask":    ("dqn", f"{S2}/V4b_s1_ck_20000_steps.zip",     "masked", True, True, 40),
    "V4b_s2_mask":    ("dqn", f"{S2}/V4b_s2_ck_30000_steps.zip",     "masked", True, True, 40),
    # stage-2 selected, WITHOUT mask (29-dim obs kept, phase 1 not forced)
    "V2mg40_s0_nomask": ("dqn", f"{S2}/V2mg40_s0_ck_190000_steps.zip", "masked", True, False, 40),
    "V2mg40_s1_nomask": ("dqn", f"{S2}/V2mg40_s1_ck_190000_steps.zip", "masked", True, False, 40),
    "V2mg40_s2_nomask": ("dqn", f"{S2}/V2mg40_s2_ck_10000_steps.zip",  "masked", True, False, 40),
    "V4a_s0_nomask":    ("dqn", f"{S2}/V4a_s0_ck_90000_steps.zip",     "masked", True, False, 40),
    "V4a_s1_nomask":    ("dqn", f"{S2}/V4a_s1_ck_130000_steps.zip",    "masked", True, False, 40),
    "V4a_s2_nomask":    ("dqn", f"{S2}/V4a_s2_ck_30000_steps.zip",     "masked", True, False, 40),
    "V4b_s0_nomask":    ("dqn", f"{S2}/V4b_s0_ck_20000_steps.zip",     "masked", True, False, 40),
    "V4b_s1_nomask":    ("dqn", f"{S2}/V4b_s1_ck_20000_steps.zip",     "masked", True, False, 40),
    "V4b_s2_nomask":    ("dqn", f"{S2}/V4b_s2_ck_30000_steps.zip",     "masked", True, False, 40),
    # stage-1 V2 reference (mask, max_green=60 as trained)
    "V2s1_s0": ("dqn", f"{S1}/V2_s0_ck_40000_steps.zip",  "masked", True, True, 60),
    "V2s1_s1": ("dqn", f"{S1}/V2_s1_ck_50000_steps.zip",  "masked", True, True, 60),
    "V2s1_s2": ("dqn", f"{S1}/V2_s2_ck_150000_steps.zip", "masked", True, True, 60),
    # baselines
    "maxpressure_mg40": ("maxpressure", None, None, False, True, 40),
    "maxpressure_mg60": ("maxpressure", None, None, False, True, 60),
    "actuated_y3":      ("actuated_y3", None, None, False, True, 60),
    "actuated_y3s":     ("actuated_y3s", None, None, False, True, 60),
    "dqn_domain_random_s1": ("dqn_dr_s1", "models/final/dqn_domain_random_s1.zip", "plain", False, True, 60),
}
WINDOWS = {"0809": ("08:00", "09:00"), "1700": ("17:00", "18:00")}
DENS = ["1x", "2x", "3x"]
SEEDS = list(range(42, 52))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--window", required=True, choices=list(WINDOWS))
    args = ap.parse_args()
    ctrl, mpath, loader, tsm, tforce, mg = REG[args.label]
    outdir = Path("results/v2s2"); outdir.mkdir(parents=True, exist_ok=True)
    of = outdir / f"{args.label}_{args.window}.csv"
    if of.exists():
        return
    model = None; mp_ctrl = None
    if loader == "masked": model = MaskedDQN.load(mpath)
    elif loader == "plain": model = DQN.load(mpath)
    if ctrl == "maxpressure":
        mp_ctrl = MaxPressureController(zone_m=200.0, min_green=10, max_green=mg, delta_time=5, mode="headlink")
    ws, we = WINDOWS[args.window]
    tram = ev.generate_tram_routes(ws, we)
    rows = []
    for dens in DENS:
        for seed in SEEDS:
            r = ev.run_episode(ctrl, dens, seed, tram, model=model, mp_ctrl=mp_ctrl,
                               tram_service_mask=tsm, tram_t_max=60.0, max_green=mg,
                               tram_force=tforce)
            rows.append({"label": args.label, "window": args.window, "density": dens, "seed": seed,
                         "e3_mean": r["e3_mean"], "e3_median": r["e3_median"], "e3_p95": r["e3_p95"],
                         "total_delay_s": r["total_delay_s"], "travel_mean": r["travel_mean"],
                         "n_arrived": r["n_arrived"], "n_arrived_trams": r["n_arrived_trams"],
                         "n_in_net": r["n_in_net"], "backlog": r["backlog"], "gridlock": r["gridlock"],
                         "a_zone": r["delay_zone_completed"], "b_else": r["delay_elsewhere_completed"],
                         "c_unfin": r["delay_unfinished"], "d_bklg": r["delay_backlog"],
                         "tram_n": r["tram_n"], "tram_delay_mean": r["tram_delay_mean"],
                         "tram_delay_median": r["tram_delay_median"], "tram_delay_max": r["tram_delay_max"],
                         "tram_pct_stopped": r["tram_pct_stopped"],
                         "ph0": r["phase_0_share"], "ph1": r["phase_1_share"], "ph2": r["phase_2_share"],
                         "mw_l1_blocked_frac": r["mw_l1_blocked_frac"]})
    try: os.unlink(tram)
    except OSError: pass
    pd.DataFrame(rows).to_csv(of, index=False)


if __name__ == "__main__":
    main()
