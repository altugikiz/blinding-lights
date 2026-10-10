"""
collapse_check.py (branch v2-junction-only) — shared collapse probe for stage 3 and stage 3b.
Read-only: loads a checkpoint, runs ONE fixed probe episode (2x, validation seed 101, 08:00
window, same env setup as selection: net sumo/v2s/, cut T3 trams, mask active, tram_force on,
E3 override) and reports:
  - unmasked (pre-mask) network argmax action distribution (ph0/ph1/ph2 shares),
  - applied (post-mask) action distribution,
  - mean |Q| and min/max Q over the episode,
  - collapse flag = the unmasked argmax is the SAME action in >= 95% of decisions.

max_green is inferred from the checkpoint path ("mg60"->60, "mg40"->40) unless --max-green given.

Usage:
  python analysis/collapse_check.py --ckpt models/stage3/V3mg60_s1/ck_10000_steps.zip
  python analysis/collapse_check.py --glob "models/stage3/*/ck_*_steps.zip" \
         --out results/stage3_collapse.csv
"""
from __future__ import annotations
import os, sys, csv, glob as _glob, argparse, re
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import numpy as np
import torch as th

import eval_v2net as E2
from eval_v2net_c import V2SNET
from masked_dqn import MaskedDQN, _mask_from_obs, N_PHASES
from env_config import EnvConfig
from tls_env import TLSEnv

REPO = Path(__file__).resolve().parents[2]
VAL2X_101 = REPO / "rl" / "results" / "stage3" / "val_demand" / "val_2x_101.rou.xml"
COLLAPSE_THRESH = 0.95   # unmasked argmax same action in >= 95% of decisions


def _max_green_from_path(p: str) -> int:
    if "mg60" in p:
        return 60
    if "mg40" in p:
        return 40
    raise ValueError(f"cannot infer max_green from {p}; pass --max-green")


def probe(ckpt: str, max_green: int) -> dict:
    model = MaskedDQN.load(str(REPO / "rl" / ckpt) if not os.path.isabs(ckpt) else ckpt)
    # Auto-detect the model's observation dimension so the probe env matches it:
    # stage 3/3b models are 29-dim (obs_outgoing off); stage-4 models are 38-dim
    # (obs_outgoing on). The 29-dim path is unchanged (stage 3/3b results unaffected).
    obs_dim = int(model.observation_space.shape[0])
    outgoing = obs_dim > 29
    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True,
                    max_green=max_green, min_green=10, yellow_time=3, delta_time=5,
                    sim_seconds=3600, sumo_seed=101, use_trams=False,
                    tram_service_mask=True, tram_t_max=60.0, obs_outgoing=outgoing)
    env = TLSEnv(net_file=V2SNET, route_file=str(VAL2X_101), cfg=cfg,
                 tram_route_file=E2.TRAM["0809"])
    obs, _ = env.reset()
    raw, applied, qabs, qmin, qmax = [], [], [], np.inf, -np.inf
    done = False
    while not done:
        ot = th.tensor(np.asarray(obs)[None, :], dtype=th.float32)
        with th.no_grad():
            q = model.q_net(ot)[0].cpu().numpy()
        raw.append(int(np.argmax(q)))
        mask = _mask_from_obs(ot, apply_tram_force=True)[0].cpu().numpy()
        qm = q.copy(); qm[mask < 0.5] = -np.inf
        a = int(np.argmax(qm)); applied.append(a)
        qabs.append(float(np.mean(np.abs(q))))
        qmin = min(qmin, float(q.min())); qmax = max(qmax, float(q.max()))
        obs, _, term, trunc, _ = env.step(a); done = term or trunc
    try: env.close()
    except Exception: pass
    raw = np.array(raw); applied = np.array(applied); n = len(raw)
    raw_counts = {a: int((raw == a).sum()) for a in range(N_PHASES)}
    top_share = max(raw_counts.values()) / n
    return dict(
        n_dec=n,
        raw_ph0=round(100*raw_counts[0]/n, 1), raw_ph1=round(100*raw_counts[1]/n, 1),
        raw_ph2=round(100*raw_counts[2]/n, 1),
        app_ph0=round(100*(applied==0).mean(), 1), app_ph1=round(100*(applied==1).mean(), 1),
        app_ph2=round(100*(applied==2).mean(), 1),
        mean_absQ=round(float(np.mean(qabs)), 2), q_min=round(qmin, 2), q_max=round(qmax, 2),
        top_raw_share=round(100*top_share, 1),
        collapsed=int(top_share >= COLLAPSE_THRESH),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt"); ap.add_argument("--glob"); ap.add_argument("--out")
    ap.add_argument("--max-green", type=int, default=None)
    a = ap.parse_args()
    if a.ckpt:
        mg = a.max_green or _max_green_from_path(a.ckpt)
        r = probe(a.ckpt, mg); r = {"ckpt_path": a.ckpt, "max_green": mg, **r}
        print(r)
        return
    files = sorted(_glob.glob(a.glob))
    rows = []
    for f in files:
        rel = os.path.relpath(f, REPO / "rl")
        mg = a.max_green or _max_green_from_path(f)
        step = int(re.search(r"ck_(\d+)_steps", f).group(1))
        run = Path(f).parent.name
        r = probe(rel, mg)
        row = {"run": run, "ckpt": step, "max_green": mg, **r}
        rows.append(row)
        print(f"[{run} ck_{step}] raw ph0/1/2={r['raw_ph0']}/{r['raw_ph1']}/{r['raw_ph2']} "
              f"mean|Q|={r['mean_absQ']} collapsed={r['collapsed']}", flush=True)
    if a.out:
        with open(a.out, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader()
            w.writerows(rows)
        print(f"wrote {a.out} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
