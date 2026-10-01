"""
q2_eval.py — final evaluation of ONE controller in ONE window (PROTOCOL.md Q2).

Evaluates over densities 1x/2x/3x x seeds 42-51 (10) for the given window
(08:00-09:00 or 17:00-18:00), trams present. Writes results/q2/<label>_<window>.csv.
"""
from __future__ import annotations
import argparse, os
from pathlib import Path
import pandas as pd

import evaluation as ev
from masked_dqn import MaskedDQN
from stable_baselines3 import DQN
from max_pressure import MaxPressureController

# label -> (evaluation controller key, model path or None, loader, tram_mask)
SEL = "models/final"  # B4: selected copies (sha256 match)
REGISTRY = {
    "V1_s0": ("dqn", f"{SEL}/V1_s0_ck_170000_steps.zip", "masked", False),
    "V1_s1": ("dqn", f"{SEL}/V1_s1_ck_110000_steps.zip", "masked", False),
    "V1_s2": ("dqn", f"{SEL}/V1_s2_ck_200000_steps.zip", "masked", False),
    "V2_s0": ("dqn", f"{SEL}/V2_s0_ck_40000_steps.zip",  "masked", True),
    "V2_s1": ("dqn", f"{SEL}/V2_s1_ck_50000_steps.zip",  "masked", True),
    "V2_s2": ("dqn", f"{SEL}/V2_s2_ck_150000_steps.zip", "masked", True),
    "V3_s0": ("dqn", f"{SEL}/V3_s0_ck_80000_steps.zip",  "masked", False),
    "V3_s1": ("dqn", f"{SEL}/V3_s1_ck_40000_steps.zip",  "masked", False),
    "dqn_domain_random_s1": ("dqn_dr_s1", "models/final/dqn_domain_random_s1.zip", "plain", False),
    "maxpressure":  ("maxpressure", None, None, False),
    "actuated_y3":  ("actuated_y3", None, None, False),
    "actuated_y3s": ("actuated_y3s", None, None, False),
}
WINDOWS = {"0809": ("08:00", "09:00"), "1700": ("17:00", "18:00")}
DENS = ["1x", "2x", "3x"]
SEEDS = list(range(42, 52))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--window", required=True, choices=list(WINDOWS))
    args = ap.parse_args()

    ctrl, mpath, loader, tmask = REGISTRY[args.label]
    outdir = Path("results/q2"); outdir.mkdir(parents=True, exist_ok=True)
    outfile = outdir / f"{args.label}_{args.window}.csv"
    if outfile.exists():
        return

    model = None
    mp_ctrl = None
    if loader == "masked":
        model = MaskedDQN.load(mpath)
    elif loader == "plain":
        model = DQN.load(mpath)
    if ctrl == "maxpressure":
        mp_ctrl = MaxPressureController(zone_m=200.0, min_green=10, max_green=60,
                                        delta_time=5, mode="headlink")

    ws, we = WINDOWS[args.window]
    tram = ev.generate_tram_routes(ws, we)
    rows = []
    for dens in DENS:
        for seed in SEEDS:
            r = ev.run_episode(ctrl, dens, seed, tram, model=model, mp_ctrl=mp_ctrl,
                               tram_service_mask=tmask, tram_t_max=60.0)
            rows.append({"label": args.label, "window": args.window,
                         "density": dens, "seed": seed,
                         "e3_mean": r["e3_mean"], "e3_median": r["e3_median"],
                         "e3_p95": r["e3_p95"], "total_delay_s": r["total_delay_s"],
                         "travel_mean": r["travel_mean"], "n_arrived": r["n_arrived"],
                         "n_in_net": r["n_in_net"], "backlog": r["backlog"],
                         "gridlock": r["gridlock"],
                         "tram_delay_mean": r["tram_delay_mean"],
                         "tram_delay_max": r["tram_delay_max"],
                         "tram_pct_stopped": r["tram_pct_stopped"],
                         "phase_0_share": r["phase_0_share"],
                         "phase_1_share": r["phase_1_share"],
                         "phase_2_share": r["phase_2_share"]})
    try: os.unlink(tram)
    except OSError: pass
    pd.DataFrame(rows).to_csv(outfile, index=False)


if __name__ == "__main__":
    main()
