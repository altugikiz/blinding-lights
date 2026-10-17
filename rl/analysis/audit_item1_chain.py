"""
audit_item1_chain.py (branch final-audit) — ITEM 1: observation -> DQN -> action chain.

Read-only audit. Reproduces the FINAL reference configuration env for the RL controller
V3bD_w30_mg60_s0 (v2s net, all_red_s=3, decision_mode=green_only, tram_service_mask on),
seed 101, 2x, window 0809, no ambulance (rule inert). At every decision step compares:
  (a) driver inference path : model.predict(obs, deterministic=True, apply_tram_force=True)
  (b) model.predict (same)  : identical call (confirms the driver uses this path)
  (c) masked argmax of Q    : q_net(obs) -> _mask_from_obs -> -inf on invalid -> argmax
All three must be identical at every step. Reports NaN/inf in obs or Q, obs outside the
documented Box [0,1], and the share of steps where the mask changed the unmasked argmax.

Does NOT change any model/result file. Prints a JSON summary and writes it to
results/final_audit/item1_chain.json.
"""
from __future__ import annotations
import os, sys, json, hashlib
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import numpy as np
import torch as th

from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN, _mask_from_obs
import eval_v2net as E2
from eval_v2net_c import V2SNET
import make_v2_demand

REPO = Path(__file__).resolve().parents[2]
OUTD = REPO/"rl"/"results"/"final_audit"; OUTD.mkdir(parents=True, exist_ok=True)
RLMODEL = REPO/"rl"/"models"/"final"/"V3bD_w30_mg60_s0.zip"
EXPECT_SHA = "cc9ce77bc9a8006f0e626a6ab3a33af0ff29c14ca7ab53f24bf0d5c9bd04d0c2"


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def demand(density, seed):
    out = OUTD/"demand"; out.mkdir(exist_ok=True)
    f = out/f"gen_{density}_{seed}.rou.xml"
    if not f.exists():
        make_v2_demand.generate(density, seed, str(f))
    return str(f)


def main():
    seed, density, window = 101, 2.0, "0809"
    rep = {"model_file": str(RLMODEL.relative_to(REPO)), "expect_sha256": EXPECT_SHA}
    got = sha256(RLMODEL)
    rep["got_sha256"] = got
    rep["sha256_match"] = (got == EXPECT_SHA)

    model = MaskedDQN.load(str(RLMODEL))
    pol = model.policy
    rep["policy_class"] = type(pol).__name__
    rep["q_net_arch"] = str(model.q_net)
    rep["net_arch_cfg"] = getattr(pol, "net_arch", None)
    rep["obs_space"] = {"shape": list(model.observation_space.shape),
                        "dtype": str(model.observation_space.dtype),
                        "low": float(np.min(model.observation_space.low)),
                        "high": float(np.max(model.observation_space.high))}
    rep["action_space"] = {"type": type(model.action_space).__name__,
                           "n": int(getattr(model.action_space, "n", -1))}

    cfg = EnvConfig(obs_zone_m=200.0, reward_zone_m=200.0, enforce_max_green=True, max_green=60,
                    min_green=10, yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=seed,
                    use_trams=False, tram_service_mask=True, tram_t_max=60.0,
                    all_red_s=3, decision_mode="green_only", reward_scale=1.0)
    env = TLSEnv(net_file=V2SNET, route_file=demand(density, seed), cfg=cfg,
                 tram_route_file=E2.TRAM[window])
    rep["env_obs_shape"] = list(env.observation_space.shape)
    rep["env_action_n"] = int(env.action_space.n)

    obs, _ = env.reset()
    done = False
    n_steps = 0
    mismatch_ab = mismatch_ac = 0
    mask_changed = 0
    nan_obs = inf_obs = nan_q = inf_q = 0
    obs_min = np.full(obs.shape, np.inf)
    obs_max = np.full(obs.shape, -np.inf)
    out_of_box = 0
    low = float(np.min(env.observation_space.low)); high = float(np.max(env.observation_space.high))
    examples = []

    while not done:
        o = np.asarray(obs, dtype=np.float32)
        obs_min = np.minimum(obs_min, o); obs_max = np.maximum(obs_max, o)
        if np.isnan(o).any(): nan_obs += 1
        if np.isinf(o).any(): inf_obs += 1
        if (o < low - 1e-6).any() or (o > high + 1e-6).any():
            out_of_box += 1
            if len(examples) < 10:
                idx = np.where((o < low - 1e-6) | (o > high + 1e-6))[0].tolist()
                examples.append({"step": n_steps, "idx": idx, "vals": [float(o[i]) for i in idx]})

        # (a) driver inference path
        a_a, _ = model.predict(obs, deterministic=True, apply_tram_force=True)
        a_a = int(a_a)
        # (b) model.predict with same mask (identical call)
        a_b, _ = model.predict(obs, deterministic=True, apply_tram_force=True)
        a_b = int(a_b)
        # (c) manual masked argmax of Q
        ot = th.tensor(o[np.newaxis, :], dtype=th.float32, device=model.device)
        with th.no_grad():
            q = model.q_net(ot)
        qn = q.cpu().numpy().ravel()
        if np.isnan(qn).any(): nan_q += 1
        if np.isinf(qn).any(): inf_q += 1
        mask = _mask_from_obs(ot, apply_tram_force=True).cpu().numpy().ravel()
        qm = qn.copy(); qm[mask < 0.5] = -np.inf
        a_c = int(np.argmax(qm))
        unmasked = int(np.argmax(qn))
        if a_c != unmasked:
            mask_changed += 1
        if a_a != a_b: mismatch_ab += 1
        if a_a != a_c: mismatch_ac += 1

        obs, _, term, trunc, _ = env.step(a_a)
        done = term or trunc
        n_steps += 1

    env.close()
    rep["decision_steps"] = n_steps
    rep["mismatch_a_vs_b"] = mismatch_ab
    rep["mismatch_a_vs_c"] = mismatch_ac
    rep["all_three_identical"] = (mismatch_ab == 0 and mismatch_ac == 0)
    rep["mask_changed_unmasked_argmax"] = mask_changed
    rep["mask_changed_share"] = round(mask_changed / n_steps, 4) if n_steps else None
    rep["nan_obs_steps"] = nan_obs
    rep["inf_obs_steps"] = inf_obs
    rep["nan_q_steps"] = nan_q
    rep["inf_q_steps"] = inf_q
    rep["obs_out_of_box_steps"] = out_of_box
    rep["obs_out_of_box_examples"] = examples
    rep["obs_min"] = [round(float(x), 4) for x in obs_min]
    rep["obs_max"] = [round(float(x), 4) for x in obs_max]

    with open(OUTD/"item1_chain.json", "w") as f:
        json.dump(rep, f, indent=2)
    print(json.dumps({k: v for k, v in rep.items() if k not in ("q_net_arch", "obs_min", "obs_max", "obs_out_of_box_examples")}, indent=2))
    print("\nq_net:\n", rep["q_net_arch"])


if __name__ == "__main__":
    main()
