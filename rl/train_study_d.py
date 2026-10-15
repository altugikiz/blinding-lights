"""
train_allred_c.py (branch allred-c) — ALLRED_C: IDENTICAL to train_allred_b.py EXCEPT
EnvConfig.decision_mode="green_only" (one-change principle vs B, PROTOCOL_ALLRED_C.md). Variant
names V3bARC_mg{40,60}; out-dir models/allred_c/. Original header follows.

train_stage3b.py (branch v2-junction-only) — STAGE 3b: identical to train_stage3.py EXCEPT
the training reward is scaled r' = r / SIGMA via the existing EnvConfig.reward_scale field
(applied per step at the point r is produced in tls_env.py:709-710; reward function and
accumulation unchanged). SIGMA is fixed for all runs. See PROTOCOL_STAGE3B.md. Original:
train_stage3.py (branch v2-junction-only) — retraining in the CORRECTED junction-only
environment. See rl/configs/PROTOCOL_STAGE3.md. NOT merged to main.

Identical algorithm / hyperparameters / obs / reward / mask / T_max / total timesteps /
checkpoint interval as V2mg40 (PROTOCOL_STAGE2.md); the ONLY differences are the
environment (sumo/v2s/ corrected net + generated demand + cut T3 trams) and the variant
max_green (V3mg60=60, V3mg40=40). Both variants: mask ON, tram_t_max 60, w_tram 1.

Per training episode the log records: demand level, demand seed, episode reward, TD loss,
arrived vehicles, gridlocked (arrived < 90% of scheduled), collisions, teleports.

Usage:
    python train_stage3.py --variant V3mg60 --seed 0 [--steps 200000] --out-dir ...
"""
from __future__ import annotations
import argparse
import os
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd
import gymnasium as gym
from stable_baselines3.common.callbacks import BaseCallback, CheckpointCallback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from sumo_rl import SumoEnvironment
import make_v2_demand

REPO = Path(__file__).resolve().parents[1]
V2SNET = str(REPO / "sumo" / "v2s" / "osm.net.xml.gz")

LEVELS = [1.0, 1.5, 2.0, 2.5, 3.0]          # uniform, 1/5 each (no 3.5x bin)
LEVELKEY = {1.0: "1x", 1.5: "1.5x", 2.0: "2x", 2.5: "2.5x", 3.0: "3x"}
DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102
SIGMA = 3.2080   # std of raw per-step reward (Step 1 probe; V3mg40_s0 ck_40000, seeds
                 # 500000-500004 one per level, 08:00; 3600 steps). Fixed for all runs.

VARIANTS = {"mg60": dict(max_green=60), "mg40": dict(max_green=40)}
SIGMA_W = {10: 5.6238, 30: 13.3839, 100: 43.1059}

# edges present in the junction-only net (for cutting the full-net T3 tram routes).
_NET_EDGES = {e.get("id") for e in ET.parse(
    __import__("gzip").open(V2SNET)).getroot().findall("edge")
    if e.get("function") != "internal"}


# ── episode collector (arrived / teleports / collisions) via inner _sumo_step ──────
_CUR = None
_ORIG_STEP = SumoEnvironment._sumo_step


def _patched_step(self):
    _ORIG_STEP(self)
    if _CUR is None or getattr(self, "sumo", None) is None:
        return
    s = self.sumo
    try:
        _CUR["arrived"] += s.simulation.getArrivedNumber()
        for v in s.simulation.getStartingTeleportIDList():
            _CUR["teleports"].add(v)
        _CUR["collisions"] += len(s.simulation.getCollisions())
    except Exception:
        pass


SumoEnvironment._sumo_step = _patched_step


class Stage3DemandEnv(TLSEnv):
    """TLSEnv on the corrected net; draws a fresh (level, demand seed) each reset and
    generates the demand file; cuts the T3 tram routes to the junction-only edges."""

    def __init__(self, cfg, rng_seed):
        self._rng = np.random.default_rng(1000 + rng_seed)
        self._tmpdir = Path(tempfile.mkdtemp(prefix="studyd_demand_"))
        self._ngen = 0
        self.ep_level = None
        self.ep_demand_seed = None
        self.ep_scheduled = 0
        # snapshot of the episode that just ended (set in reset(), read by the logger).
        # Captured BEFORE the counters are zeroed / new demand overwrites ep_*, so the
        # SB3 auto-reset (which fires before the done callback) cannot contaminate them.
        self.last = None
        super().__init__(net_file=V2SNET,
                         route_file=self._new_demand(),  # initial file for __init__
                         cfg=cfg)

    def _new_demand(self) -> str:
        level = float(self._rng.choice(LEVELS))
        dseed = int(self._rng.integers(DEMAND_SEED_LO, DEMAND_SEED_HI + 1))
        out = str(self._tmpdir / f"gen_{LEVELKEY[level]}_{dseed}_{self._ngen}.rou.xml")
        self._ngen += 1
        make_v2_demand.generate(level, dseed, out)
        self.ep_level = LEVELKEY[level]
        self.ep_demand_seed = dseed
        self.ep_scheduled = sum(1 for _ in ET.parse(out).getroot().findall("vehicle"))
        return out

    def _generate_tram_routes(self) -> str:
        """Full-net T3 trams (random window as stage 2), cut to junction-only edges."""
        full = super()._generate_tram_routes()
        tree = ET.parse(full)
        root = tree.getroot()
        for r in root.findall("route"):
            kept = [e for e in r.get("edges").split() if e in _NET_EDGES]
            r.set("edges", " ".join(kept))
        tree.write(full)
        return full

    def step(self, action):
        global _CUR
        obs, rew, term, trunc, info = super().step(action)
        if (term or trunc) and _CUR is not None:
            # snapshot the just-ended episode NOW (after its last step, before any
            # SB3 auto-reset) so the done-callback reads clean, correctly-attributed data.
            self.last = {
                "level": self.ep_level, "demand_seed": self.ep_demand_seed,
                "n_scheduled": self.ep_scheduled,
                "n_arrived": _CUR["arrived"], "collisions": _CUR["collisions"],
                "teleports": len(_CUR["teleports"]),
            }
        return obs, rew, term, trunc, info

    def reset(self, seed=None, options=None):
        global _CUR
        _CUR = {"arrived": 0, "teleports": set(), "collisions": 0}
        self._base_route_file = self._new_demand()
        return super().reset(seed=seed, options=options)


class Stage3Logger(BaseCallback):
    def __init__(self, env: Stage3DemandEnv, log_path: Path):
        super().__init__()
        self._env = env
        self.log_path = log_path
        self.rows = []
        self._r = 0.0
        self._n = 0
        self._steps = []   # scaled per-step rewards for this episode (== buffer rewards)
        self._t0 = time.time()

    def _on_step(self):
        rstep = float(self.locals["rewards"][0])   # SCALED reward stored in the buffer
        self._r += rstep
        self._steps.append(rstep)
        self._n += 1
        if self.locals["dones"][0]:
            # env.reset() already fired (SB3 auto-reset) and snapshotted the ended
            # episode's demand/arrived/collisions/teleports into self._env.last.
            loss = getattr(self.model, "_last_td_loss", float("nan"))
            snap = self._env.last or {}
            sched = snap.get("n_scheduled", 0)
            arrived = snap.get("n_arrived", 0)
            sc = np.asarray(self._steps, dtype=float)      # scaled per-step rewards
            raw = sc * SIGMA                               # raw = scaled * sigma
            self.rows.append({
                "episode": len(self.rows) + 1,
                "timestep": self.num_timesteps,
                "level": snap.get("level"),
                "demand_seed": snap.get("demand_seed"),
                "ep_reward": round(self._r, 2),            # sum of scaled (buffer) rewards
                "ep_steps": self._n,
                "td_loss": loss,
                "scaled_step_mean": round(float(sc.mean()), 4),
                "scaled_step_std": round(float(sc.std(ddof=1)) if len(sc) > 1 else 0.0, 4),
                "scaled_step_min": round(float(sc.min()), 4),
                "scaled_step_max": round(float(sc.max()), 4),
                "raw_step_mean": round(float(raw.mean()), 4),
                "raw_step_std": round(float(raw.std(ddof=1)) if len(raw) > 1 else 0.0, 4),
                "raw_step_min": round(float(raw.min()), 4),
                "raw_step_max": round(float(raw.max()), 4),
                "n_scheduled": sched,
                "n_arrived": arrived,
                "gridlock": int(arrived < 0.9 * sched) if sched else 0,
                "collisions": snap.get("collisions", 0),
                "teleports": snap.get("teleports", 0),
                "elapsed_s": round(time.time() - self._t0, 1),
            })
            pd.DataFrame(self.rows).to_csv(self.log_path, index=False)
            self._r = 0.0
            self._n = 0
            self._steps = []
        return True


def build_env(variant: str, seed: int, w: int) -> Stage3DemandEnv:
    mg = VARIANTS[variant]["max_green"]
    cfg = EnvConfig(
        obs_zone_m=200.0, reward_zone_m=200.0,
        enforce_max_green=True, max_green=mg, min_green=10, yellow_time=3,
        delta_time=5, sim_seconds=3600, sumo_seed=seed,
        use_trams=True, provisional_tram_length=True,
        timetable_path=str(REPO / "sumo" / "tram_t3_timetable.yaml"),
        tram_window_start="06:30", tram_window_end="20:30",
        tram_service_mask=True, tram_t_max=60.0, tram_reward_weight=1.0,
        reward_scale=SIGMA_W[w],
        all_red_s=3,
        decision_mode="green_only",
        tram_weight=float(w),   # STUDY D: the single change vs C
    )
    return Stage3DemandEnv(cfg, rng_seed=seed)


def main():
    global _CUR
    ap = argparse.ArgumentParser()
    ap.add_argument("--w", type=int, required=True, choices=[10, 30, 100])
    ap.add_argument("--variant", required=True, choices=["mg60", "mg40"])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--steps", type=int, default=200_000)
    ap.add_argument("--ckpt-interval", type=int, default=10_000)
    ap.add_argument("--out-dir", default=None)
    args = ap.parse_args()

    out = Path(args.out_dir) if args.out_dir else (
        REPO / "rl" / "models" / "study_d" / f"V3bD_w{args.w}_{args.variant}_s{args.seed}")
    out.mkdir(parents=True, exist_ok=True)
    res_dir = REPO / "rl" / "results"
    res_dir.mkdir(exist_ok=True)
    train_log = res_dir / f"study_d_V3bD_w{args.w}_{args.variant}_s{args.seed}_train.csv"

    print("=" * 70, flush=True)
    print(f"STUDY D TRAINING (green_only + all_red_s=3 + tram_weight)  variant={args.variant}  seed={args.seed}", flush=True)
    print(f"  steps={args.steps:,}  ckpt every {args.ckpt_interval:,}  "
          f"max_green={VARIANTS[args.variant]['max_green']}", flush=True)
    print(f"  net={V2SNET}  (corrected 50 km/h, generated demand, cut T3 trams)", flush=True)
    print(f"  out={out}", flush=True)
    print("=" * 70, flush=True)

    env = build_env(args.variant, args.seed, args.w)
    _CUR = {"arrived": 0, "teleports": set(), "collisions": 0}
    print(f"  obs_space={env.observation_space}  act_space={env.action_space}", flush=True)

    model = MaskedDQN(
        "MlpPolicy", env,
        learning_rate=1e-4, batch_size=32, buffer_size=50_000,
        learning_starts=1000, train_freq=4, gradient_steps=1,
        target_update_interval=500, gamma=0.99,
        exploration_fraction=0.1, exploration_initial_eps=1.0,
        exploration_final_eps=0.05, seed=args.seed, verbose=0,
    )
    logger = Stage3Logger(env, train_log)
    ckcb = CheckpointCallback(save_freq=args.ckpt_interval, save_path=str(out),
                              name_prefix="ck", verbose=1)
    t0 = time.time()
    model.learn(total_timesteps=args.steps, callback=[logger, ckcb],
                reset_num_timesteps=True)
    model.save(str(out / "final.zip"))
    dt = time.time() - t0
    print(f"\n  DONE variant={args.variant} seed={args.seed} in {dt/60:.1f} min "
          f"({1000*dt/args.steps:.1f} s/1k steps)", flush=True)
    print(f"  train log: {train_log}", flush=True)


if __name__ == "__main__":
    main()
