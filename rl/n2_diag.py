"""
n2_diag.py — training diagnostics (N2).

1. Side-by-side hyperparameters: dqn_domain_random_s1 vs V1 pilot.
2. Pilot learning curve split by density bin. NOTE: per-episode density was NOT
   logged during pilot training; it is RECONSTRUCTED from the seeded density RNG
   (random.Random(42), one .choice per episode reset) used by V1DomainRandomWrapper.
   This is exact by construction (deterministic RNG), not fabricated, but is flagged
   as reconstructed per the data-provenance rule.
3. Validation car E3 per density over checkpoints (from l2_checkpoint_selection.csv).
4. Reward scale: reported from M3 (same-episode measurement).
"""
from __future__ import annotations
import random
from pathlib import Path
import pandas as pd

RESULTS = Path(__file__).parent / "results"

# V1 pilot density keys (train_v1_pilot.py ROUTE_FILES order) and RNG seed
V1_DENSITY_KEYS = ["1x", "1p5x", "2x", "2p5x", "3x", "3p5x"]
V1_RNG_SEED = 42
DENS_VAL = {"1x": 1.0, "1p5x": 1.5, "2x": 2.0, "2p5x": 2.5, "3x": 3.0, "3p5x": 3.5}


def bin_of(dens_key):
    v = DENS_VAL[dens_key]
    if v <= 1.5:
        return "A[1.0-1.5]"
    if v <= 2.5:
        return "B(1.5-2.5]"
    return "C(2.5-3.5]"


def side_by_side():
    print("=" * 92)
    print("N2.1  HYPERPARAMETERS — dqn_domain_random_s1  vs  V1 pilot   (* = differs)")
    print("=" * 92)
    rows = [
        ("warm-start",            "YES: dqn_target_tls_v2_seed0 (100k on 1x)", "NONE (fresh init)", True),
        ("total_timesteps",       "200,000", "40,000", True),
        ("effective experience",  "~300k (100k pretrain + 200k)", "40k", True),
        ("obs",                   "22-dim (sumo-rl default, obs_zone_m=0)", "28-dim v2 (obs_zone_m=200)", True),
        ("reward",                "sumo-rl pressure (zone_m=0)", "zone pressure (zone_m=200)", True),
        ("action masking",        "NONE (enforce_max_green=False)", "min+max green mask (max_green=60)", True),
        ("yellow_time",           "2 s (SB3 default)", "3 s", True),
        ("density levels",        "5 (1x,1.5x,2x,2.5x,3x)", "6 (1x..3.5x)", True),
        ("exploration_fraction",  "0.1 (decay over 20k)", "0.3 (decay over 12k)", True),
        ("seed",                  "0", "42", True),
        ("net_arch",              "[64, 64]", "[64, 64]", False),
        ("learning_rate",         "1e-4", "1e-4", False),
        ("batch_size",            "32", "32", False),
        ("buffer_size",           "50,000", "50,000", False),
        ("learning_starts",       "1000", "1000", False),
        ("train_freq / grad_steps","4 / 1", "4 / 1", False),
        ("target_update_interval","500", "500", False),
        ("gamma / tau",           "0.99 / 1.0", "0.99 / 1.0", False),
        ("exploration_init/final","1.0 / 0.05", "1.0 / 0.05", False),
        ("delta_time",            "5 s", "5 s", False),
        ("episode length",        "3600 s", "3600 s", False),
    ]
    print(f"  {'param':<24}{'dqn_domain_random_s1':<44}{'V1 pilot':<28}")
    for name, a, b, diff in rows:
        star = " *" if diff else ""
        print(f"  {name:<24}{a:<44}{b:<28}{star}")


def density_curve():
    print("\n" + "=" * 92)
    print("N2.2  PILOT LEARNING CURVE BY DENSITY BIN (density RECONSTRUCTED from RNG seed 42)")
    print("=" * 92)
    train = pd.read_csv(RESULTS / "v1_pilot_s42_train.csv")
    n_ep = len(train)
    rng = random.Random(V1_RNG_SEED)
    dens_seq = [rng.choice(V1_DENSITY_KEYS) for _ in range(n_ep)]
    train = train.copy()
    train["density"] = dens_seq
    train["bin"] = [bin_of(d) for d in dens_seq]

    print(f"  reconstructed density counts over {n_ep} episodes:")
    vc = pd.Series(dens_seq).value_counts()
    print("   " + "  ".join(f"{k}={int(vc.get(k,0))}" for k in V1_DENSITY_KEYS))
    binc = train["bin"].value_counts()
    print("   bins: " + "  ".join(f"{k}={int(binc.get(k,0))}" for k in ["A[1.0-1.5]","B(1.5-2.5]","C(2.5-3.5]"]))

    print("\n  mean episode reward per density bin over training (10k-step windows):")
    print(f"    {'window':<14}{'A[1.0-1.5]':>13}{'B(1.5-2.5]':>13}{'C(2.5-3.5]':>13}{'all':>10}")
    for lo in range(0, 40000, 10000):
        hi = lo + 10000
        w = train[(train.timestep > lo) & (train.timestep <= hi)]
        def m(bn):
            s = w[w.bin == bn]["ep_reward"]
            return f"{s.mean():.0f}" if len(s) else "-"
        print(f"    {f'{lo//1000}-{hi//1000}k':<14}{m('A[1.0-1.5]'):>13}{m('B(1.5-2.5]'):>13}"
              f"{m('C(2.5-3.5]'):>13}{w['ep_reward'].mean():>10.0f}")

    print("\n  (episode reward is naturally more negative at higher density — more vehicles,")
    print("   larger negative pressure — so compare WITHIN a bin across windows for a trend.)")


def val_e3():
    print("\n" + "=" * 92)
    print("N2.2b  VALIDATION CAR E3 PER DENSITY OVER CHECKPOINTS (from l2_checkpoint_selection.csv)")
    print("=" * 92)
    l2 = pd.read_csv(RESULTS / "l2_checkpoint_selection.csv")
    print(f"    {'steps':>7}{'E3_1x':>9}{'E3_3x':>9}{'gridlocks':>11}")
    for steps in sorted(l2.ckpt_steps.unique()):
        g = l2[l2.ckpt_steps == steps]
        e1 = g[g.density == "1x"].e3_mean.astype(float).mean()
        e3 = g[g.density == "3x"].e3_mean.astype(float).mean()
        print(f"    {steps:>7}{e1:>9.2f}{e3:>9.2f}{int(g.gridlock.sum()):>11}")
    print("  (L2 validation only ran 1x and 3x; bin B/2x was not evaluated. E3 shows no")
    print("   downward trend with training -> no learning, consistent with N2.2.)")


def reward_scale():
    print("\n" + "=" * 92)
    print("N2.3  PER-STEP REWARD SCALE (from M3, same episode: actuated 1x s42 w/ trams, 720 steps)")
    print("=" * 92)
    print(f"    {'reward':<28}{'min':>10}{'mean':>10}{'max':>10}{'std':>10}")
    print(f"    {'V1 zone (zone_m=200)':<28}{-72.00:>10.2f}{-42.30:>10.2f}{0.00:>10.2f}{17.66:>10.2f}")
    print(f"    {'sumo-rl pressure (zone=0)':<28}{-46.00:>10.2f}{-27.32:>10.2f}{1.00:>10.2f}{9.72:>10.2f}")
    print("  V1 zone reward is ~1.55x the magnitude of the old sumo-rl pressure; neither is")
    print("  normalized (both unbounded negative). N3 tests a [-1,1]-scaled variant.")


def main():
    side_by_side()
    density_curve()
    val_e3()
    reward_scale()


if __name__ == "__main__":
    main()
