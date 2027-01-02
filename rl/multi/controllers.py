"""controllers.py - classical controllers for any number of junctions, and the episode runner.

    python rl/multi/controllers.py sumo/multi/j2 --levels 1 2 3 --seeds 101 102

Each controller is a function (env) -> one phase index per junction. All of them use the same
masks, so min / max green, tram service and the max-red rule are identical for everyone.
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np

from env import Env


def longest(score, hold=0):
    """Pick the allowed phase with the best score; keep the current phase on a tie.

    hold: seconds of green before a change is considered (tuned parameter; the plan's minimum green
    always applies)."""
    def act(env):
        out = []
        for i, s in enumerate(env.sig):
            if s.next is None and s.since < hold and env.mask[i, s.cur]:
                out.append(s.cur)
                continue
            v = np.array([score(env, i, k) for k in range(len(s.ph))], float)
            v[s.cur] += 1e-6
            v[~env.mask[i, :len(s.ph)]] = -np.inf
            out.append(int(v.argmax()))
        return out
    return act


def max_pressure(env, i, k):
    """Cars at the stop line of the phase minus the fill of its fullest exit lane."""
    return env.obs[i, k, 1] * 10 * (1 - env.obs[i, k, 3])


def make_actuated(gap=0):
    """Plan order; extend the green while more than `gap` cars are at the stop line, up to max
    green."""
    def act(env):
        out = []
        for i, s in enumerate(env.sig):
            ok = np.flatnonzero(env.mask[i, :len(s.ph)])
            cars = env.obs[i, :, 1] * 10
            if s.cur in ok and (len(ok) == 1 or cars[s.cur] > gap + 1e-3):
                out.append(s.cur)
                continue
            order = [(s.cur + d) % len(s.ph) for d in range(1, len(s.ph) + 1)]
            order = [k for k in order if k in ok]
            want = [k for k in order if cars[k] > 0]
            out.append(int((want or [s.cur if s.cur in ok else order[0]])[0]))
        return out
    return act


actuated = make_actuated()


def random_policy(seed):
    rng = np.random.default_rng(seed)
    return lambda env: [int(rng.choice(np.flatnonzero(m))) for m in env.mask]


GAP, HOLD = 4, 18                 # tuned on j5, scenarios at levels 0.5 and 0.7, seeds 201-203
CONTROLLERS = {"random": lambda s: random_policy(s), "actuated": lambda s: make_actuated(GAP),
               "max_pressure": lambda s: longest(max_pressure, HOLD)}


def run(env, policy, level, seed, begin="08:00"):
    env.reset(level, seed, begin, metrics=True)
    done = False
    while not done:
        _, _, done, _ = env.step(policy(env))
    return env.result()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--levels", type=float, nargs="+", default=[1, 2, 3])
    ap.add_argument("--seeds", type=int, nargs="+", default=[101, 102, 103])
    ap.add_argument("--demand", default="demand_base.json", help="demand file in the folder")
    a = ap.parse_args()
    env = Env(a.folder, demand=a.demand)
    print("junctions", env.nw.ids, "neighbours", env.adj)
    for lv in a.levels:
        for name, make in CONTROLLERS.items():
            t, rows = time.time(), [run(env, make(s), lv, s) for s in a.seeds]
            m = {k: round(float(np.mean([r[k] for r in rows])), 1) for k in rows[0]}
            print(f"{lv:g}x {name:13s}", json.dumps(m), f"{(time.time() - t) / len(rows):.1f} s")
    env.close()


if __name__ == "__main__":
    main()
