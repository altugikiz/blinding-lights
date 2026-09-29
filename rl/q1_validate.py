"""
q1_validate.py — validate ONE stage-1 checkpoint (PROTOCOL.md validation).

Evaluates a checkpoint over densities 1x/2x/3x x seeds 101/102, window 08:00-09:00,
trams present. Writes results/q1/<variant>_s<seed>_ck<steps>.csv (6 rows).
V2 models use the tram-service mask (29-dim obs).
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

    ckpt = Path("models/stage1") / f"{args.variant}_s{args.seed}" / f"ck_{args.steps}_steps.zip"
    outdir = Path("results/q1"); outdir.mkdir(parents=True, exist_ok=True)
    outfile = outdir / f"{args.variant}_s{args.seed}_ck{args.steps}.csv"
    if outfile.exists():
        return  # already done

    is_v2 = (args.variant == "V2")
    model = MaskedDQN.load(str(ckpt))
    tram = ev.generate_tram_routes("08:00", "09:00")
    rows = []
    for dens in VAL_DENS:
        for vs in VAL_SEEDS:
            r = ev.run_episode("dqn", dens, vs, tram, model=model,
                               tram_service_mask=is_v2, tram_t_max=60.0)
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
