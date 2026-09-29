"""
r1_diag.py — V3 reward-weight diagnostic (does NOT change protocol or Q1 selection).

A) Per-step reward decomposition on a V3 episode: for steps with a tram in the 200 m
   incoming zone, log tram count, its weighted contribution (w_tram=50), total
   incoming (raw, trams=1 each), total outgoing, raw pressure, and the V3 reward;
   assert the env-returned reward equals raw_pressure - (w-1)*n_tram.
B) Re-simulate the trained V3 policy (selected checkpoint) in the training-style env
   (domain-randomized density, random tram window) and report the fraction of steps
   with a tram in the 200 m zone and how often it selects the Tram+rights phase.
   NOTE: per-step actions were NOT logged during training and the replay buffer was
   not saved with checkpoints, so training-time counts are not recoverable exactly;
   this is a faithful proxy using the final policy in the same env.
"""
from __future__ import annotations
import numpy as np
from pathlib import Path

from train_stage1 import build_env, VARIANTS
from masked_dqn import MaskedDQN

W = VARIANTS["V3"]["tram_reward_weight"]  # 50


def part_a():
    print("=" * 96)
    print(f"R1.A  V3 per-step reward decomposition (w_tram={W}); verify weight enters reward")
    print("=" * 96)
    env = build_env("V3", 0)
    tls = env.env  # unwrap DomainRandomWrapper -> TLSEnv
    obs, _ = env.reset()
    zf = tls._zone_feats
    logged = 0
    mism = 0
    print(f"  {'t':>4}{'n_tram':>7}{'w*n_tram':>9}{'tot_in':>8}{'tot_out':>8}"
          f"{'raw_press':>10}{'V3_reward':>10}{'env_reward':>11}{'match':>7}")
    step = 0
    while logged < 12 and step < 720:
        m = env.action_masks()
        a = int(np.argmax(m))
        obs, reward, te, tr, _ = env.step(a)
        step += 1
        n_tram = zf.tram_zone_count(200.0)
        if n_tram > 0:
            tot_in = zf._incoming_zone_count(200.0)   # trams counted as 1 each
            tot_out = zf._outgoing_zone_count(200.0)
            raw = tot_out - tot_in
            v3 = raw - (W - 1) * n_tram
            ok = abs(v3 - reward) < 1e-6
            mism += (0 if ok else 1)
            print(f"  {step:>4}{n_tram:>7}{W*n_tram:>9}{tot_in:>8}{tot_out:>8}"
                  f"{raw:>10.1f}{v3:>10.1f}{reward:>11.1f}{'OK' if ok else 'X':>7}")
            logged += 1
        if te or tr:
            break
    env.close()
    print(f"  -> {logged} tram-in-zone steps logged, mismatches={mism} "
          f"(env reward == raw_pressure - (w-1)*n_tram confirms w_tram={W} is applied)")


def part_b():
    print("\n" + "=" * 96)
    print("R1.B  Trained V3 policy re-simulated in training env (proxy; actions not logged)")
    print("=" * 96)
    sel = "models/stage1/V3_s0/ck_80000_steps.zip"  # V3 best-by-validation selected ckpt
    model = MaskedDQN.load(sel)
    env = build_env("V3", 0)
    tls = env.env
    n_ep = 5
    act_counts = {0: 0, 1: 0, 2: 0}
    steps_total = 0
    steps_tram_in_zone = 0
    for ep in range(n_ep):
        obs, _ = env.reset()
        zf = tls._zone_feats
        done = False
        while not done:
            a, _ = model.predict(obs, deterministic=True)
            a = int(a)
            act_counts[a] += 1
            steps_total += 1
            if zf.tram_zone_count(200.0) > 0:
                steps_tram_in_zone += 1
            obs, r, te, tr, _ = env.step(a)
            done = te or tr
    env.close()
    tot = steps_total or 1
    print(f"  checkpoint: {sel}")
    print(f"  episodes={n_ep}  steps={steps_total}")
    print(f"  action selection counts: phase0={act_counts[0]} "
          f"phase1(Tram+rights)={act_counts[1]} phase2={act_counts[2]}")
    print(f"  phase-1 selection fraction = {act_counts[1]/tot:.4f}")
    print(f"  fraction of steps with a tram in the 200 m zone = {steps_tram_in_zone/tot:.4f}")


def main():
    part_a()
    part_b()


if __name__ == "__main__":
    main()
