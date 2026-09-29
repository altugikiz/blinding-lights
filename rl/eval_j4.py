"""
eval_j4.py — J4/J5/ambulance orchestration on the consolidated evaluation module.

All simulation + measurement lives in rl/evaluation.py (single source of truth).
This script only orchestrates runs and prints/saves tables. Every entry point
runs evaluation.golden_check() first (fail fast).

L2: re-select the best pilot checkpoint with the fixed evaluation.
L4: J4 pilot evaluation (1x/3x, seeds 42-44).
L5: tram-length sensitivity (28/33/38 m).
L6: ambulance hard scenarios (pilot DQN vs dqn_domain_random_s1).

PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import evaluation as ev
from evaluation import (run_episode, generate_tram_routes, golden_check,
                        NET_FILE, SUMO_DIR, TARGET_TLS, ROUTE_1X)
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController

RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

PILOT_CKPT_DIR = Path(__file__).parent / "models" / "v1_pilot_s42_checkpoints"
PILOT_MODEL    = Path(__file__).parent / "models" / "v1_pilot_s42.zip"
DR_S1_MODEL    = Path(__file__).parent / "models" / "dqn_domain_random_s1.zip"
AMB_ROUTE      = str(SUMO_DIR / "osm.ambulance_hard.rou.xml")

EVAL_SEEDS   = [42, 43, 44]
J4_DENSITIES = ["1x", "3x"]

J4_CONTROLLERS = ["dqn", "actuated_y3", "actuated_y3s", "maxpressure"]


# ── L2: checkpoint re-selection ─────────────────────────────────────────────────
def select_best_checkpoint(seeds=(42, 43), densities=("1x", "3x")) -> Path:
    print("\n" + "=" * 78)
    print("L2  PILOT CHECKPOINT RE-SELECTION (fixed evaluation)")
    print("  Pilot training did NOT use run_episode for validation; the previous")
    print("  find_best_checkpoint() sorted names lexicographically and wrongly")
    print("  returned the 8000-step checkpoint. Re-evaluating all checkpoints.")
    print("=" * 78)
    ckpts = sorted(PILOT_CKPT_DIR.glob("v1_pilot_s42_*_steps.zip"),
                   key=lambda p: int(p.stem.split("_")[-2]))
    tram = generate_tram_routes("08:00", "09:00")
    mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=60, delta_time=5)  # unused
    rows = []
    print(f"\n  {'checkpoint':<22}{'dens':>5}{'seed':>5}{'arrived':>8}{'in_net':>7}"
          f"{'grid':>6}{'e3_mean':>8}{'ph1':>6}")
    for ck in ckpts:
        steps = int(ck.stem.split("_")[-2])
        model = MaskedDQN.load(str(ck))
        for dens in densities:
            for seed in seeds:
                r = run_episode("dqn", dens, seed, tram, model=model)
                r["ckpt_steps"] = steps
                rows.append(r)
                print(f"  {ck.name:<22}{dens:>5}{seed:>5}{r['n_arrived']:>8}"
                      f"{r['n_in_net']:>7}{str(r['gridlock']):>6}"
                      f"{str(r['e3_mean']):>8}{r['phase_1_share']:>6.2f}", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS_DIR / "l2_checkpoint_selection.csv", index=False)

    print("\n  Per-checkpoint summary (mean over densities×seeds):")
    print(f"  {'steps':>7}{'mean_arr':>9}{'n_gridlock':>11}{'e3_mean':>9}{'tram_delay':>11}{'ph1':>6}")
    best_steps, best_key = None, None
    for steps, g in df.groupby("ckpt_steps"):
        n_grid = int(g["gridlock"].sum())
        mean_arr = g["n_arrived"].mean()
        e3 = g["e3_mean"].astype(float).mean()
        td = g["tram_delay_mean"].astype(float).mean()
        ph1 = g["phase_1_share"].mean()
        print(f"  {steps:>7}{mean_arr:>9.0f}{n_grid:>11}{e3:>9.2f}{td:>11.1f}{ph1:>6.2f}")
        # selection key: prefer fewer gridlocks, then lower car E3
        key = (n_grid, e3)
        if best_key is None or key < best_key:
            best_key, best_steps = key, steps
    best = next(p for p in ckpts if int(p.stem.split("_")[-2]) == best_steps)
    print(f"\n  RE-SELECTED best checkpoint: {best.name} "
          f"(gridlocks={best_key[0]}, car E3={best_key[1]:.2f} s)")
    try: os.unlink(tram)
    except OSError: pass
    return best


# ── L4: J4 evaluation ───────────────────────────────────────────────────────────
def _fmt(x, nd=1):
    if x is None or (isinstance(x, float) and x != x):
        return "  -"
    return f"{x:.{nd}f}"


def run_j4(checkpoint: Path):
    print("\n" + "=" * 78)
    print("L4  J4 PILOT EVALUATION — 08:00-09:00, seeds 42/43/44, 1x & 3x")
    print(f"  pilot DQN checkpoint: {checkpoint.name}")
    print("  PROVISIONAL: tram_length_m=33 not verified for T3 Antalya.")
    print("=" * 78)
    model = MaskedDQN.load(str(checkpoint))
    mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=60, delta_time=5)
    tram = generate_tram_routes("08:00", "09:00")

    rows = []
    for dens in J4_DENSITIES:
        for ctrl in J4_CONTROLLERS:
            for seed in EVAL_SEEDS:
                label = f"{ctrl}_{dens}_s{seed}"
                tri = str(RESULTS_DIR / f"tripinfo_j4_{label}.xml")
                r = run_episode(ctrl, dens, seed, tram,
                                model=model if ctrl == "dqn" else None,
                                mp_ctrl=mp if ctrl == "maxpressure" else None,
                                tripinfo_path=tri)
                rows.append(r)
                print(f"  {label:<22} dep={r['n_departed']:>4} arr={r['n_arrived']:>4} "
                      f"net={r['n_in_net']:>4} bklg={r['backlog']:>4} "
                      f"grid={str(r['gridlock']):>5} E3={_fmt(r['e3_mean'])} "
                      f"tram={_fmt(r['tram_delay_mean'])} ph1={r['phase_1_share']:.2f}",
                      flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS_DIR / "j4_eval_results.csv", index=False)

    print("\n  " + "-" * 118)
    print(f"  {'controller':<16}{'dens':>4}{'seed':>5}{'dep':>5}{'arr':>5}{'net':>5}{'bklg':>5}"
          f"{'grid':>6}{'E3_mean':>8}{'E3_med':>7}{'E3_p95':>7}{'totDelay':>9}"
          f"{'travel':>7}{'tram_n':>7}{'tramCD':>7}{'tramMax':>8}{'tram%st':>8}"
          f"{'ph0':>5}{'ph1':>5}{'ph2':>5}")
    for r in rows:
        print(f"  {r['label']:<16}{r['density']:>4}{r['seed']:>5}{r['n_departed']:>5}"
              f"{r['n_arrived']:>5}{r['n_in_net']:>5}{r['backlog']:>5}"
              f"{str(r['gridlock']):>6}{_fmt(r['e3_mean']):>8}{_fmt(r['e3_median']):>7}"
              f"{_fmt(r['e3_p95']):>7}{_fmt(r['total_delay_s'],0):>9}{_fmt(r['travel_mean']):>7}"
              f"{r['tram_n']:>7}{_fmt(r['tram_delay_mean']):>7}{_fmt(r['tram_delay_max']):>8}"
              f"{_fmt(r['tram_pct_stopped']):>8}{r['phase_0_share']:>5.2f}"
              f"{r['phase_1_share']:>5.2f}{r['phase_2_share']:>5.2f}")
    print(f"\n  gridlock rule — {rows[0]['gridlock_rule']} (1x); "
          f"{[x for x in rows if x['density']=='3x'][0]['gridlock_rule'] if any(x['density']=='3x' for x in rows) else 'n/a'} (3x)")
    try: os.unlink(tram)
    except OSError: pass
    return df


# ── L5: tram-length sensitivity ─────────────────────────────────────────────────
def run_j5():
    print("\n" + "=" * 78)
    print("L5  TRAM-LENGTH SENSITIVITY — 28/33/38 m, actuated(y3+skip) & Max-Pressure")
    print("  1x, seeds 42/43/44.  PROVISIONAL: all tram_length_m values provisional.")
    print("=" * 78)
    mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=60, delta_time=5)
    rows = []
    print(f"\n  {'tl(m)':>6}{'controller':<16}{'seed':>5}{'arrived':>8}{'grid':>6}"
          f"{'E3_mean':>8}{'tram_n':>7}{'tramCD_mean':>12}{'tramCD_max':>11}{'tram%st':>8}")
    for tl in (28, 33, 38):
        tram = generate_tram_routes("08:00", "09:00", tram_length_m=tl)
        for ctrl in ("actuated_y3s", "maxpressure"):
            for seed in EVAL_SEEDS:
                r = run_episode(ctrl, "1x", seed, tram,
                                mp_ctrl=mp if ctrl == "maxpressure" else None)
                r["tram_length_m"] = tl
                rows.append(r)
                print(f"  {tl:>6}{ctrl:<16}{seed:>5}{r['n_arrived']:>8}"
                      f"{str(r['gridlock']):>6}{_fmt(r['e3_mean']):>8}{r['tram_n']:>7}"
                      f"{_fmt(r['tram_delay_mean']):>12}{_fmt(r['tram_delay_max']):>11}"
                      f"{_fmt(r['tram_pct_stopped']):>8}", flush=True)
        try: os.unlink(tram)
        except OSError: pass
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS_DIR / "j5_tram_sensitivity.csv", index=False)

    print("\n  Summary (mean over 3 seeds):")
    print(f"  {'tl(m)':>6}{'controller':<16}{'arrived':>8}{'E3_mean':>8}{'tramCD_mean':>12}")
    for (tl, ctrl), g in df.groupby(["tram_length_m", "controller"]):
        print(f"  {tl:>6}{ctrl:<16}{g['n_arrived'].mean():>8.0f}"
              f"{g['e3_mean'].astype(float).mean():>8.2f}"
              f"{g['tram_delay_mean'].astype(float).mean():>12.1f}")
    return df


# ── L6: ambulance check ─────────────────────────────────────────────────────────
def run_ambulance(pilot_ckpt: Path):
    print("\n" + "=" * 78)
    print("L6  AMBULANCE CHECK — 8 hard scenarios, EPL off")
    print(f"  pilot DQN: {pilot_ckpt.name}   vs   dqn_domain_random_s1")
    print("=" * 78)
    import types as _t
    from sumo_rl import SumoEnvironment
    from env_config import EnvConfig
    from tls_env import TLSEnv

    pilot = MaskedDQN.load(str(pilot_ckpt))
    old = MaskedDQN.load(str(DR_S1_MODEL)) if DR_S1_MODEL.exists() else None
    tram = generate_tram_routes("08:00", "09:00")

    amb_ids = ["amb_h5_north_t150", "amb_h1_west_t150", "amb_h4_east_t484",
               "amb_h8_south_t486", "amb_h6_north_t561", "amb_h2_west_t561",
               "amb_h3_east_t888", "amb_h7_south_t890"]

    def run_amb(model):
        obs_dim = model.observation_space.shape[0] if model else 28
        use_zone = obs_dim >= 28
        cfg = EnvConfig(obs_zone_m=200.0 if use_zone else 0.0,
                        reward_zone_m=200.0 if use_zone else 0.0,
                        enforce_max_green=True, max_green=60, min_green=10,
                        yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=42,
                        use_trams=False)
        combined = ",".join([ROUTE_1X, AMB_ROUTE])
        env = TLSEnv(net_file=NET_FILE, route_file=combined, cfg=cfg, tram_route_file=tram)
        halt = {a: 0.0 for a in amb_ids}
        S = env._inner
        orig = S._sumo_step.__func__
        def patched(self):
            orig(self)
            for a in amb_ids:
                try:
                    if self.sumo.vehicle.getSpeed(a) < 0.1:
                        halt[a] += 1.0
                except Exception:
                    pass
        S._sumo_step = _t.MethodType(patched, S)
        obs, _ = env.reset()
        done = False
        while not done:
            action, _ = model.predict(obs, deterministic=True) if model else (0, None)
            obs, _, te, tr, _ = env.step(int(action))
            done = te or tr
        env.close()
        return halt

    ph = run_amb(pilot)
    s1 = run_amb(old) if old else {}
    print(f"\n  {'Scenario':<22}{'pilot_halt_s':>13}{'s1_halt_s':>11}")
    print("  " + "-" * 46)
    rows = []
    for a in amb_ids:
        print(f"  {a:<22}{_fmt(ph.get(a)):>13}{_fmt(s1.get(a)) if s1 else '  -':>11}")
        rows.append({"scenario": a, "pilot_halt_s": ph.get(a), "s1_halt_s": s1.get(a)})
    pd.DataFrame(rows).to_csv(RESULTS_DIR / "l6_ambulance.csv", index=False)
    try: os.unlink(tram)
    except OSError: pass


# ── entry point ──────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-l2", action="store_true")
    ap.add_argument("--skip-j4", action="store_true")
    ap.add_argument("--skip-j5", action="store_true")
    ap.add_argument("--skip-amb", action="store_true")
    ap.add_argument("--checkpoint", default=None)
    args = ap.parse_args()

    golden_check(verbose=True)  # fail fast

    if args.checkpoint:
        best = Path(args.checkpoint)
    elif args.skip_l2:
        best = PILOT_CKPT_DIR / "v1_pilot_s42_40000_steps.zip"
    else:
        best = select_best_checkpoint()

    if not args.skip_j4:
        run_j4(best)
    if not args.skip_j5:
        run_j5()
    if not args.skip_amb:
        run_ambulance(best)


if __name__ == "__main__":
    main()
