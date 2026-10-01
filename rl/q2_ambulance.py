"""
q2_ambulance.py — 8 hard ambulance scenarios (EPL off), halt time per scenario.
Models: V1/V2/V3 best-by-validation seeds + dqn_domain_random_s1. (PROTOCOL.md Q2.)
"""
from __future__ import annotations
import os, types
from pathlib import Path
import pandas as pd

import evaluation as ev
from env_config import EnvConfig
from tls_env import TLSEnv
from masked_dqn import MaskedDQN
from stable_baselines3 import DQN

AMB_ROUTE = str(ev.SUMO_DIR / "osm.ambulance_hard.rou.xml")
AMB_IDS = ["amb_h5_north_t150", "amb_h1_west_t150", "amb_h4_east_t484",
           "amb_h8_south_t486", "amb_h6_north_t561", "amb_h2_west_t561",
           "amb_h3_east_t888", "amb_h7_south_t890"]

# best-by-validation seed per variant (lowest mean car E3 in Q1): V1_s1, V2_s0, V3_s0
MODELS = [
    ("V1_s1", "models/final/V1_s1_ck_110000_steps.zip", "masked", False),
    ("V2_s0", "models/final/V2_s0_ck_40000_steps.zip",  "masked", True),
    ("V3_s0", "models/final/V3_s0_ck_80000_steps.zip",  "masked", False),
    ("dqn_domain_random_s1", "models/final/dqn_domain_random_s1.zip", "plain", False),
]


def run_amb(label, mpath, loader, tmask, tram):
    model = MaskedDQN.load(mpath) if loader == "masked" else DQN.load(mpath)
    obs_dim = model.observation_space.shape[0]
    use_zone = obs_dim >= 28
    cfg = EnvConfig(obs_zone_m=200.0 if use_zone else 0.0,
                    reward_zone_m=200.0 if use_zone else 0.0,
                    enforce_max_green=use_zone, max_green=60, min_green=10,
                    yellow_time=3, delta_time=5, sim_seconds=3600, sumo_seed=42,
                    use_trams=False, tram_service_mask=tmask, tram_t_max=60.0)
    env = TLSEnv(net_file=ev.NET_FILE, route_file=f"{ev.ROUTE_1X},{AMB_ROUTE}",
                 cfg=cfg, tram_route_file=tram)
    halt = {a: 0.0 for a in AMB_IDS}
    S = env._inner
    orig = S._sumo_step.__func__
    def patched(self):
        orig(self)
        for a in AMB_IDS:
            try:
                if self.sumo.vehicle.getSpeed(a) < 0.1:
                    halt[a] += 1.0
            except Exception:
                pass
    S._sumo_step = types.MethodType(patched, S)
    obs, _ = env.reset()
    done = False
    while not done:
        act, _ = model.predict(obs, deterministic=True)
        obs, _, te, tr, _ = env.step(int(act))
        done = te or tr
    env.close()
    return halt


def main():
    ev.golden_check(verbose=True)
    tram = ev.generate_tram_routes("08:00", "09:00")
    results = {}
    for label, mpath, loader, tmask in MODELS:
        print(f"  running ambulance: {label} ...", flush=True)
        results[label] = run_amb(label, mpath, loader, tmask, tram)
    try: os.unlink(tram)
    except OSError: pass

    labels = [m[0] for m in MODELS]
    print("\n" + "=" * 96)
    print("Q2  AMBULANCE HALT TIME (s) per scenario, EPL off")
    print("=" * 96)
    hdr = f"  {'scenario':<22}" + "".join(f"{l:>22}" for l in labels)
    print(hdr); print("  " + "-" * (len(hdr) - 2))
    rows = []
    for a in AMB_IDS:
        line = f"  {a:<22}" + "".join(f"{results[l].get(a, float('nan')):>22.1f}" for l in labels)
        print(line)
        rows.append({"scenario": a, **{l: results[l].get(a) for l in labels}})
    pd.DataFrame(rows).to_csv("results/q2_ambulance.csv", index=False)


if __name__ == "__main__":
    main()
