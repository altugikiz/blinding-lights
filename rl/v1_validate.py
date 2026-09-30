"""
v1_validate.py — validate ONE stage-2 checkpoint (PROTOCOL_STAGE2.md).
Validation WITH the mask (matches training), max_green=40; densities 1x/2x/3x x
seeds 101/102, window 08:00-09:00. Writes results/v1/<variant>_s<seed>_ck<steps>.csv.
"""
from __future__ import annotations
import argparse, os
from pathlib import Path
import pandas as pd

import evaluation as ev
from masked_dqn import MaskedDQN

VAL_SEEDS = [101, 102]
VAL_DENS = ["1x", "2x", "3x"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--steps", type=int, required=True)
    args = ap.parse_args()
    ckpt = Path("models/stage2") / f"{args.variant}_s{args.seed}" / f"ck_{args.steps}_steps.zip"
    outdir = Path("results/v1"); outdir.mkdir(parents=True, exist_ok=True)
    outfile = outdir / f"{args.variant}_s{args.seed}_ck{args.steps}.csv"
    if outfile.exists():
        return
    model = MaskedDQN.load(str(ckpt))
    tram = ev.generate_tram_routes("08:00", "09:00")
    rows = []
    for dens in VAL_DENS:
        for vs in VAL_SEEDS:
            r = ev.run_episode("dqn", dens, vs, tram, model=model,
                               tram_service_mask=True, tram_t_max=60.0, max_green=40)
            rows.append({"variant": args.variant, "run_seed": args.seed,
                         "steps": args.steps, "density": dens, "val_seed": vs,
                         "e3_mean": r["e3_mean"], "n_arrived": r["n_arrived"],
                         "n_in_net": r["n_in_net"], "gridlock": r["gridlock"],
                         "tram_delay_mean": r["tram_delay_mean"],
                         "tram_delay_max": r["tram_delay_max"],
                         "tram_pct_stopped": r["tram_pct_stopped"],
                         "phase_1_share": r["phase_1_share"]})
    try: os.unlink(tram)
    except OSError: pass
    pd.DataFrame(rows).to_csv(outfile, index=False)


if __name__ == "__main__":
    main()
