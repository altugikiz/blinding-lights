"""s_dqn.py - small masked Double DQN for SimpleEnv (EXPLORATORY; CPU only).

    python simple/s_dqn.py --out DIR --seed 1 [--gamma 0.9 --lr 5e-4 ...]

Every option that differs from the v3 training is a flag, so one factor can be changed at a time.
`--preset v3` reproduces the v3 learning setup (5 actions, tram term, snapshot reward, v3 mask,
gamma 0.99, lr 1e-4, 1 update / 4 steps, plain DQN).
Writes model.pt, curve.csv (validation seeds only) and config.json into --out.
"""
from __future__ import annotations

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s_env as E                                              # noqa: E402  (libsumo first)

import argparse                                                # noqa: E402
import csv                                                     # noqa: E402
import json                                                    # noqa: E402
import time                                                    # noqa: E402

import numpy as np                                             # noqa: E402
import torch as th                                             # noqa: E402
import torch.nn as nn                                          # noqa: E402

V3 = dict(tram_rule=0, integral=0, forced=1, gamma=0.99, lr=1e-4, train_every=4, double=0)


def make_net(n_actions, hidden=64):
    return nn.Sequential(nn.Linear(31, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU(),
                         nn.Linear(hidden, n_actions))


class NetPolicy:
    """Greedy masked policy for s_env.evaluate."""

    def __init__(self, net, n_actions):
        self.net, self.n = net, n_actions

    def __call__(self, obs, mask, state=None, det=None):
        with th.no_grad():
            q = self.net(th.as_tensor(obs)[None])[0].numpy().copy()
        q[mask[: self.n] < 0.5] = -np.inf
        return int(q.argmax())


def load_policy(run_dir):
    cfg = json.load(open(os.path.join(run_dir, "config.json"), encoding="utf-8"))
    net = make_net(cfg["n_actions"], cfg["hidden"])
    net.load_state_dict(th.load(os.path.join(run_dir, "model.pt")))
    return NetPolicy(net, cfg["n_actions"]), cfg


def quick_eval(policy, cfg, cells):
    rows = [E.evaluate(policy, d, s, w, tram_rule=bool(cfg["tram_rule"]),
                       forced=bool(cfg["forced"])) for d, s, w in cells]
    out = {}
    for d in dict.fromkeys(c[0] for c in cells):
        r = [x for x in rows if x["density"] == d]
        out[f"car_{d}"] = round(float(np.mean([x["car_e3"] for x in r])), 3)
        out[f"tram_{d}"] = round(float(np.mean([x["tram_delay"] for x in r])), 3)
        out[f"grid_{d}"] = int(sum(x["gridlock"] for x in r))
    return out


def train(cfg, out):
    os.makedirs(out, exist_ok=True)
    th.set_num_threads(1)
    th.manual_seed(cfg["seed"])
    rng = np.random.default_rng(cfg["seed"])
    env = E.SimpleEnv(cfg["seed"], bool(cfg["tram_rule"]), bool(cfg["integral"]), bool(cfg["forced"]))
    nA = cfg["n_actions"] = env.n_actions
    q, tq = make_net(nA, cfg["hidden"]), make_net(nA, cfg["hidden"])
    tq.load_state_dict(q.state_dict())
    opt = th.optim.Adam(q.parameters(), lr=cfg["lr"])
    N = cfg["buffer"]
    S, S2 = np.zeros((N, 31), np.float32), np.zeros((N, 31), np.float32)
    A, R, G = np.zeros(N, np.int64), np.zeros(N, np.float32), np.zeros(N, np.float32)
    M2 = np.zeros((N, nA), np.float32)
    json.dump(cfg, open(os.path.join(out, "config.json"), "w", encoding="utf-8"), indent=1)
    cells = [(d, 101, "0809") for d in ("1x", "2x", "3x")]
    pol, rows, t0, losses = NetPolicy(q, nA), [], time.time(), []
    obs, mask, _ = env.reset()
    for t in range(1, cfg["steps"] + 1):
        eps = max(cfg["eps_end"], 1.0 - (1.0 - cfg["eps_end"]) * t / (cfg["eps_frac"] * cfg["steps"]))
        if t <= cfg["warmup"] or rng.random() < eps:
            a = int(rng.choice(np.flatnonzero(mask > 0.5)))
        else:
            a = pol(obs, mask)
        obs2, r, limit, mask2, dt = env.step(a)
        i = (t - 1) % N
        S[i], S2[i], A[i], R[i], M2[i] = obs, obs2, a, r, mask2
        G[i] = cfg["gamma"] ** (dt / 5.0) if cfg["integral"] else cfg["gamma"]
        obs, mask = obs2, mask2
        if t > cfg["warmup"] and t % cfg["train_every"] == 0:
            b = rng.integers(0, min(t, N), cfg["batch"])
            with th.no_grad():
                n = tq(th.from_numpy(S2[b]))
                bad = th.from_numpy(M2[b]) < 0.5
                if cfg["double"]:
                    best = q(th.from_numpy(S2[b])).masked_fill(bad, -1e9).argmax(1, keepdim=True)
                    nv = n.gather(1, best)[:, 0]
                else:
                    nv = n.masked_fill(bad, -1e9).max(1).values
                y = th.from_numpy(R[b]) + th.from_numpy(G[b]) * nv
            p = q(th.from_numpy(S[b])).gather(1, th.from_numpy(A[b])[:, None])[:, 0]
            loss = nn.functional.smooth_l1_loss(p, y)
            opt.zero_grad(); loss.backward()
            nn.utils.clip_grad_norm_(q.parameters(), 10.0); opt.step()
            losses.append(float(loss.detach()))
        if t % cfg["target_every"] == 0:
            tq.load_state_dict(q.state_dict())
        if limit:
            obs, mask, _ = env.reset()
        if t % cfg["eval_every"] == 0:
            # libsumo holds one simulation per process: finish the training episode first
            E.close_quietly(env.ep); env.ep = None
            row = {"steps": t, "eps": round(eps, 3), "loss": round(float(np.mean(losses[-2000:])), 4),
                   **quick_eval(pol, cfg, cells), "wall_s": round(time.time() - t0)}
            rows.append(row)
            with open(os.path.join(out, "curve.csv"), "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(row)); w.writeheader(); w.writerows(rows)
            print(row, flush=True)
            obs, mask, _ = env.reset()
    th.save(q.state_dict(), os.path.join(out, "model.pt"))     # final model, no checkpoint picking
    env.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--preset", choices=["simple", "v3"], default="simple")
    d = dict(tram_rule=1, integral=1, forced=0, gamma=0.95, lr=5e-4, train_every=1, double=1,
             hidden=64, batch=64, buffer=50_000, warmup=1000, target_every=500, eps_frac=0.3,
             eps_end=0.05, steps=60_000, eval_every=10_000)
    for k, v in d.items():
        ap.add_argument(f"--{k.replace('_', '-')}", type=type(v), default=None)
    a = vars(ap.parse_args())
    cfg = dict(d)
    if a["preset"] == "v3":
        cfg.update(V3, batch=32, eps_frac=0.1)
    cfg.update({k: v for k, v in a.items() if k in d and v is not None})
    cfg.update(seed=a["seed"], preset=a["preset"])
    train(cfg, a["out"])


if __name__ == "__main__":
    main()
