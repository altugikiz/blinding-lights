"""
n1_compare.py — common comparison via rl/evaluation.py (N1).

Trams present, 08:00-09:00, densities 1x/2x/3x, seeds 42-51 (10 seeds).
Controllers: dqn_domain_random_s1 (old 22-dim env, plain predict, yellow 3 s),
             Max-Pressure (headlink), actuated(y3), actuated(y3+skip), pilot DQN.
Paired difference (95% CI + p, paired t) for:
    dqn_domain_random_s1 vs Max-Pressure
    dqn_domain_random_s1 vs actuated(y3+skip)
on car E3 mean and total delay, per density.
"""
from __future__ import annotations
import os, sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

import evaluation as ev
from evaluation import run_episode, generate_tram_routes, golden_check
from stable_baselines3 import DQN
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController

RESULTS_DIR = Path(__file__).parent / "results"
PILOT_BEST  = Path(__file__).parent / "models" / "v1_pilot_s42_checkpoints" / "v1_pilot_s42_4000_steps.zip"
DR_S1       = Path(__file__).parent / "models" / "dqn_domain_random_s1.zip"

DENSITIES = ["1x", "2x", "3x"]
SEEDS = list(range(42, 52))
CONTROLLERS = ["dqn_dr_s1", "maxpressure", "actuated_y3", "actuated_y3s", "dqn"]


def main():
    golden_check(verbose=True)
    dr = DQN.load(str(DR_S1))               # plain predict (22-dim, no mask)
    pilot = MaskedDQN.load(str(PILOT_BEST)) # masked predict (28-dim)
    mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=60, delta_time=5, mode="headlink")
    tram = generate_tram_routes("08:00", "09:00")

    rows = []
    print("\nN1 COMMON COMPARISON — trams, 08:00-09:00, 1x/2x/3x, seeds 42-51")
    for dens in DENSITIES:
        for ctrl in CONTROLLERS:
            for seed in SEEDS:
                kw = {}
                if ctrl == "dqn_dr_s1": kw["model"] = dr
                elif ctrl == "dqn":     kw["model"] = pilot
                elif ctrl == "maxpressure": kw["mp_ctrl"] = mp
                r = run_episode(ctrl, dens, seed, tram, **kw)
                rows.append(r)
                print(f"  {ctrl:<14}{dens:>4} s{seed} arr={r['n_arrived']:>4} "
                      f"E3={r['e3_mean']} tot={r['total_delay_s']:.0f} "
                      f"grid={str(r['gridlock'])[0]} tram={r['tram_delay_mean']} "
                      f"ph1={r['phase_1_share']:.2f}", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS_DIR / "n1_comparison.csv", index=False)

    # ── summary table (mean over 10 seeds per controller × density) ──
    print("\n" + "=" * 120)
    print("N1 SUMMARY (mean over seeds 42-51)")
    print("=" * 120)
    hdr = (f"{'controller':<22}{'dens':>4}{'arr':>7}{'grid/10':>8}{'E3_mn':>7}{'E3_md':>7}"
           f"{'E3_p95':>8}{'totDelay':>10}{'travel':>8}{'tram_mn':>9}{'tram_mx':>9}"
           f"{'tram%st':>8}{'ph0':>5}{'ph1':>5}{'ph2':>5}")
    print(hdr); print("-" * len(hdr))
    for dens in DENSITIES:
        for ctrl in CONTROLLERS:
            g = df[(df.controller == ctrl) & (df.density == dens)]
            lbl = g["label"].iloc[0]
            print(f"{lbl:<22}{dens:>4}{g.n_arrived.mean():>7.0f}{int(g.gridlock.sum()):>8}"
                  f"{g.e3_mean.mean():>7.2f}{g.e3_median.mean():>7.2f}{g.e3_p95.mean():>8.2f}"
                  f"{g.total_delay_s.mean():>10.0f}{g.travel_mean.mean():>8.1f}"
                  f"{g.tram_delay_mean.mean():>9.1f}{g.tram_delay_max.mean():>9.1f}"
                  f"{g.tram_pct_stopped.mean():>8.1f}{g.phase_0_share.mean():>5.2f}"
                  f"{g.phase_1_share.mean():>5.2f}{g.phase_2_share.mean():>5.2f}")

    # ── paired differences ──
    def paired(a_ctrl, b_ctrl, metric):
        print(f"\n  Paired diff ({metric}):  {a_ctrl}  −  {b_ctrl}   (per density, 10 seeds)")
        print(f"    {'dens':>4}{'mean_A':>10}{'mean_B':>10}{'diff(A-B)':>11}{'95% CI':>22}{'p (t-rel)':>12}")
        for dens in DENSITIES:
            a = df[(df.controller == a_ctrl) & (df.density == dens)].sort_values("seed")[metric].values
            b = df[(df.controller == b_ctrl) & (df.density == dens)].sort_values("seed")[metric].values
            d = a - b
            n = len(d); md = d.mean()
            se = d.std(ddof=1) / np.sqrt(n)
            tcrit = stats.t.ppf(0.975, n - 1)
            lo, hi = md - tcrit * se, md + tcrit * se
            tstat, p = stats.ttest_rel(a, b)
            print(f"    {dens:>4}{a.mean():>10.2f}{b.mean():>10.2f}{md:>11.2f}"
                  f"{f'[{lo:.2f}, {hi:.2f}]':>22}{p:>12.4g}")

    print("\n" + "=" * 120)
    print("N1 PAIRED DIFFERENCES (paired t-test across seeds; negative diff = A better/lower)")
    print("=" * 120)
    for metric in ["e3_mean", "total_delay_s"]:
        paired("dqn_dr_s1", "maxpressure", metric)
        paired("dqn_dr_s1", "actuated_y3s", metric)

    try: os.unlink(tram)
    except OSError: pass


if __name__ == "__main__":
    main()
