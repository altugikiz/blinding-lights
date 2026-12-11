"""
rp_sigma.py — σ re-derivation (PREREGISTRATION §4a D5), Study D procedure
(rl/analysis/study_d_sigma.py): pooled raw per-step reward std (ddof=1) over 5 probe episodes,
one per level 1x, 1.5x, 2x, 2.5x, 3x, demand seeds 1 100 000–1 100 004, window 0809, main
scenario, 3600 s. Reference policy = fixed-time controller 4d (no 5-phase RL exists).
Writes rl/results/real_plan_study/sigma.json.

--design v2 (PREREGISTRATION Amendment 4 D): the same 5 probe episodes and reference policy, the
fixed-time controller AS FROZEN (max-red not enforced, so its trajectory equals v1), v2 raw
reward (−in − backlog − 29·n_tram). Writes sigma_v2.json; sigma.json is never touched.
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


def probe(density: str, seed: int, w: float = C.TRAM_WEIGHT, design: str = "v1"):
    env = RPEnv(sigma=1.0, train=False, scenario="main", density=density, demand_seed=seed,
                window="0809", w=w, design=design, maxred_enforce=False)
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
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", choices=C.DESIGNS, default="v1")
    a = ap.parse_args()
    pooled, per = [], {}
    for d, s in zip(DENS, C.SIGMA_PROBE_SEEDS):
        r = probe(d, s, design=a.design)
        per[d] = {"seed": s, "n_steps": len(r), "mean": float(np.mean(r)), "std": float(np.std(r, ddof=1))}
        pooled += r
        print(d, per[d], flush=True)
    sig = float(np.std(pooled, ddof=1))
    out = {"sigma": round(sig, 4), "n_steps": len(pooled), "w": C.TRAM_WEIGHT,
           "reference_policy": "fixed-time 4d", "window": "0809", "per_level": per,
           "procedure": "rl/analysis/study_d_sigma.py (pooled raw per-step reward std, ddof=1)"}
    if a.design == "v2":
        out.update(design="v2", reward="-in - backlog - (w-1)*n_tram (PREREGISTRATION Amendment 4 D)",
                   reference_policy="fixed-time 4d as frozen (max-red not enforced)")
    C.RES.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(C.RES / C.sigma_file(a.design), "w"), indent=1)
    print("sigma =", out["sigma"])


if __name__ == "__main__":
    main()
