"""train.py - shared Double DQN without neighbour information (EXPLORATORY, PROVISIONAL; CPU).

    python rl/multi/train.py sumo/multi/j5 --out runs/local_s1 --seed 1

One small network serves all junctions. It scores each phase from the features of that phase and a
summary of the junction's own phases, so it fits any number of junctions and phases. A later GNN
adds messages between the junction summaries and nothing else; this model is its baseline.

Learning happens between decision points: a junction that can only keep its phase (yellow, all-red,
minimum green, tram rule) makes no decision, and its reward is added up with gamma per 5 s until it
can choose again. The hour is a time limit, not an end state.
Writes model.pt (final weights, no checkpoint picking), curve.csv and config.json.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from env import DT, F, Env  # noqa: E402  (libsumo before torch)

import numpy as np  # noqa: E402
import torch as th  # noqa: E402
import torch.nn as nn  # noqa: E402

DEFAULT = dict(episodes=60, gamma=0.95, lr=5e-4, batch=64, buffer=100_000, warmup=1000,
               target_every=500, eps_frac=0.3, eps_end=0.05, hidden=64)


class PhaseNet(nn.Module):
    """Q value of every phase of every junction. x: [..., K, F], valid: [..., K] (real phases)."""

    def __init__(self, hidden=64, n_features=len(F)):
        super().__init__()
        self.phase = nn.Sequential(nn.Linear(n_features, hidden), nn.ReLU(),
                                   nn.Linear(hidden, hidden), nn.ReLU())
        self.q = nn.Sequential(nn.Linear(2 * hidden, hidden), nn.ReLU(), nn.Linear(hidden, 1))

    def forward(self, x, valid):
        h = self.phase(x) * valid[..., None]
        whole = h.sum(-2, keepdim=True).expand_as(h)
        return self.q(th.cat([h, whole], -1))[..., 0]


def valid_phases(env):
    v = np.zeros((env.J, env.K), np.float32)
    for i, j in enumerate(env.nw.ids):
        v[i, :len(env.nw.phases[j])] = 1
    return v


def greedy(net):
    """Policy (env) -> action per junction, as in controllers.py."""
    def act(env):
        with th.no_grad():
            q = net(th.from_numpy(env.obs), th.from_numpy(valid_phases(env))).numpy().copy()
        q[~env.mask] = -np.inf
        return q.argmax(1).tolist()
    return act


def load(run_dir):
    cfg = json.loads((Path(run_dir) / "config.json").read_text(encoding="utf-8"))
    net = PhaseNet(cfg["hidden"])
    net.load_state_dict(th.load(Path(run_dir) / "model.pt", weights_only=True))
    return greedy(net)


def train(folder, out, cfg):
    out = Path(out)
    out.mkdir(parents=True)                                 # an existing run is never overwritten
    (out / "config.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    th.set_num_threads(1)
    th.manual_seed(cfg["seed"])
    rng = np.random.default_rng(cfg["seed"])
    envs = [Env(folder, demand=f"demand_{d}.json") for d in cfg["scenarios"]]
    J, K, n_f = envs[0].J, envs[0].K, envs[0].F
    valid = valid_phases(envs[0])
    net, target = PhaseNet(cfg["hidden"]), PhaseNet(cfg["hidden"])
    target.load_state_dict(net.state_dict())
    opt = th.optim.Adam(net.parameters(), lr=cfg["lr"])
    N = cfg["buffer"]
    S, S2 = (np.zeros((N, K, n_f), np.float32) for _ in range(2))
    M2, V = np.zeros((N, K), bool), np.zeros((N, K), np.float32)
    A, R, G = np.zeros(N, np.int64), np.zeros(N, np.float32), np.zeros(N, np.float32)
    n = updates = decisions = 0
    act, rows, t0 = greedy(net), [], time.time()
    plan = cfg["episodes"] * 3600 // DT                     # steps of the whole run
    for ep in range(cfg["episodes"]):
        env = envs[int(rng.integers(len(envs)))]
        level = float(rng.choice(cfg["levels"]))
        begin = int(rng.integers(7 * 60, 19 * 60))          # start minute, for the tram timetable
        obs, mask = env.reset(level, 10**6 * (cfg["seed"] + 1) + ep, f"{begin // 60}:{begin % 60}")
        open_ = [None] * J                                  # running transition of each junction
        done, loss_sum, loss_n, press = False, 0.0, 0, 0.0
        while not done:
            step = ep * 3600 // DT + env.t // DT
            eps = max(cfg["eps_end"], 1 - (1 - cfg["eps_end"]) * step / (cfg["eps_frac"] * plan))
            a = act(env)
            for i in range(J):
                if mask[i].sum() > 1:
                    if n < cfg["warmup"] or rng.random() < eps:
                        a[i] = int(rng.choice(np.flatnonzero(mask[i])))
                    open_[i] = [obs[i].copy(), a[i], 0.0, 1.0]
                    decisions += 1
            obs, r, done, mask = env.step(a)
            press -= float(r.sum())
            for i in range(J):
                if open_[i] is None:
                    continue
                open_[i][2] += open_[i][3] * float(r[i])
                open_[i][3] *= cfg["gamma"]
                if mask[i].sum() > 1:                       # next decision point of this junction
                    k = n % N
                    S[k], A[k], R[k], G[k] = open_[i]
                    S2[k], M2[k], V[k] = obs[i], mask[i], valid[i]
                    n, open_[i] = n + 1, None
                    if n < cfg["warmup"]:
                        continue
                    b = rng.integers(0, min(n, N), cfg["batch"])
                    s2, v = th.from_numpy(S2[b]), th.from_numpy(V[b])
                    with th.no_grad():
                        best = net(s2, v).masked_fill(~th.from_numpy(M2[b]), -1e9).argmax(1)
                        y = th.from_numpy(R[b]) + th.from_numpy(G[b]) * target(s2, v).gather(
                            1, best[:, None])[:, 0]
                    q = net(th.from_numpy(S[b]), v).gather(1, th.from_numpy(A[b])[:, None])[:, 0]
                    loss = nn.functional.smooth_l1_loss(q, y)
                    opt.zero_grad()
                    loss.backward()
                    nn.utils.clip_grad_norm_(net.parameters(), 10.0)
                    opt.step()
                    loss_sum, loss_n, updates = loss_sum + float(loss.detach()), loss_n + 1, updates + 1
                    if updates % cfg["target_every"] == 0:
                        target.load_state_dict(net.state_dict())
        env.close_sim()
        rows.append({"episode": ep + 1, "scenario": env.nw.base["scenario"], "level": level,
                     "eps": round(eps, 3), "mean_pressure": round(press / (3600 / DT), 3),
                     "loss": round(loss_sum / max(1, loss_n), 4), "decisions": decisions,
                     "updates": updates, "wall_s": round(time.time() - t0)})
        with open(out / "curve.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(rows[-1], flush=True)
    th.save(net.state_dict(), out / "model.pt")
    for e in envs:
        e.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--scenarios", nargs="+", default=["even", "west", "east"])
    ap.add_argument("--levels", type=float, nargs="+", default=[0.4, 0.5, 0.6, 0.7])
    for k, v in DEFAULT.items():
        ap.add_argument("--" + k.replace("_", "-"), type=type(v), default=v)
    a = vars(ap.parse_args())
    folder, out = a.pop("folder"), a.pop("out")
    train(folder, out, a)


if __name__ == "__main__":
    main()
