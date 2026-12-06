"""
rp_sigma.py — σ re-derivation (PREREGISTRATION §4a D5), Study D procedure
(rl/analysis/study_d_sigma.py): pooled raw per-step reward std (ddof=1) over 5 probe episodes,
one per level 1x, 1.5x, 2x, 2.5x, 3x, demand seeds 1 100 000–1 100 004, window 0809, main
scenario, 3600 s. Reference policy = fixed-time controller 4d (no 5-phase RL exists).
Writes rl/results/real_plan_study/sigma.json.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np                       # noqa: E402

import rp_config as C                    # noqa: E402
from rp_controllers import FixedTime     # noqa: E402
from rp_env import RPEnv                 # noqa: E402

DENS = ["1x", "1.5x", "2x", "2.5x", "3x"]


def probe(density: str, seed: int, w: float = C.TRAM_WEIGHT):
    env = RPEnv(sigma=1.0, train=False, scenario="main", density=density, demand_seed=seed,
                window="0809", w=w)
    ctrl = FixedTime()
    env.reset()
    raws, done = [], False
    while not done:
        a = ctrl.decide(env.action_masks(), env.ep.sched.state(), env.ep.det)
        _, r, term, trunc, _ = env.step(a)
        raws.append(r)             # sigma=1.0 -> raw reward
        done = term or trunc
    env.close()
    return raws


def main():
    pooled, per = [], {}
    for d, s in zip(DENS, C.SIGMA_PROBE_SEEDS):
        r = probe(d, s)
        per[d] = {"seed": s, "n_steps": len(r), "mean": float(np.mean(r)), "std": float(np.std(r, ddof=1))}
        pooled += r
        print(d, per[d], flush=True)
    sig = float(np.std(pooled, ddof=1))
    out = {"sigma": round(sig, 4), "n_steps": len(pooled), "w": C.TRAM_WEIGHT,
           "reference_policy": "fixed-time 4d", "window": "0809", "per_level": per,
           "procedure": "rl/analysis/study_d_sigma.py (pooled raw per-step reward std, ddof=1)"}
    C.RES.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(C.RES / "sigma.json", "w"), indent=1)
    print("sigma =", out["sigma"])


if __name__ == "__main__":
    main()
