"""
Phase distribution + per-direction waiting analysis for domain-randomized model.
Usage: python analyze_dr_model.py <model_path> [seed]
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT = Path(__file__).parent.parent
SUMO_DIR = REPO_ROOT / "sumo"
NET_FILE = SUMO_DIR / "osm.net.xml.gz"

ROUTE_FILES = {
    "1x": SUMO_DIR / "osm.passenger.rou.xml",
    "2x": SUMO_DIR / "osm.passenger.rush2x.rou.xml",
    "3x": SUMO_DIR / "osm.passenger.rush3x.rou.xml",
}

TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME = 5

APPROACH_TO_DIR = {
    "91763916#5":  "EAST",
    "963338738#0": "SOUTH",
    "336112873#4": "WEST",
    "91763930#2":  "NORTH",
}


def make_env(route_key: str, seed: int = 42) -> SumoEnvironment:
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=str(ROUTE_FILES[route_key]),
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=False,
        sumo_warnings=False,
        add_system_info=False,
        add_per_agent_info=False,
        sumo_seed=seed,
        reward_fn="pressure",
        min_green=10,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def analyze(model: DQN, route_key: str) -> dict:
    env = make_env(route_key)
    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]

    # Build lane→dir map
    lane_to_dir = {}
    for lane in ts.lanes:
        edge = lane.rsplit("_", 1)[0]
        lane_to_dir[lane] = APPROACH_TO_DIR.get(edge)

    phase_counts = {}
    dir_waits = {"EAST": [], "SOUTH": [], "WEST": [], "NORTH": []}
    total_steps = 0
    done = False

    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))

        p = ts.green_phase
        phase_counts[p] = phase_counts.get(p, 0) + 1
        total_steps += 1

        lane_wait_list = ts.get_accumulated_waiting_time_per_lane()
        lane_w_map = dict(zip(ts.lanes, lane_wait_list))
        for d in dir_waits:
            vals = [w for lane, w in lane_w_map.items() if lane_to_dir.get(lane) == d]
            if vals:
                dir_waits[d].append(np.mean(vals))

        done = term or trunc

    env.close()

    phase_pct = {p: round(100 * c / total_steps, 1) for p, c in sorted(phase_counts.items())}
    locked = any(v > 60.0 for v in phase_pct.values())

    dir_mean = {d: round(float(np.mean(v)), 2) if v else 0.0 for d, v in dir_waits.items()}
    es_avg = (dir_mean["EAST"] + dir_mean["SOUTH"]) / 2
    wn_avg = (dir_mean["WEST"] + dir_mean["NORTH"]) / 2
    wn_es_ratio = round(wn_avg / es_avg, 2) if es_avg > 0 else None

    return {
        "density": route_key,
        "phase_pct": phase_pct,
        "phase_locked": locked,
        "dir_mean_wait": dir_mean,
        "wn_es_ratio": wn_es_ratio,
    }


def main():
    model_path = sys.argv[1] if len(sys.argv) > 1 else \
        str(Path(__file__).parent / "models" / "dqn_domain_random_s0.zip")
    label = sys.argv[2] if len(sys.argv) > 2 else Path(model_path).stem

    print(f"\nModel: {model_path}")
    model = DQN.load(model_path)

    results = []
    for dk in ["1x", "2x", "3x"]:
        print(f"  analyzing {dk} ...", end=" ", flush=True)
        r = analyze(model, dk)
        results.append(r)
        lock_str = "LOCKED" if r["phase_locked"] else "OK"
        print(f"{lock_str}")

    print(f"\n{'='*60}")
    print(f"PHASE DISTRIBUTION — {label}")
    print(f"{'='*60}")
    for r in results:
        phases = "  ".join(f"Ph{p}:{v}%" for p, v in r["phase_pct"].items())
        flag = " ← LOCK" if r["phase_locked"] else ""
        print(f"  {r['density']:6s}: {phases}{flag}")

    print(f"\n{'='*60}")
    print(f"PER-DIRECTION WAITING — {label}")
    print(f"{'='*60}")
    print(f"  {'Density':<8} {'EAST':>8} {'SOUTH':>8} {'WEST':>8} {'NORTH':>8} {'WN/ES':>8} {'Flag'}")
    print(f"  {'-'*56}")
    for r in results:
        dm = r["dir_mean_wait"]
        ratio = r["wn_es_ratio"]
        flag = ""
        if ratio is not None:
            if ratio > 2.0:
                flag = "WN >> ES (asym)"
            elif ratio < 0.5:
                flag = "ES >> WN (asym)"
        print(f"  {r['density']:<8} {dm['EAST']:>7.2f}s {dm['SOUTH']:>7.2f}s "
              f"{dm['WEST']:>7.2f}s {dm['NORTH']:>7.2f}s {str(ratio):>8}  {flag}")

    return results


if __name__ == "__main__":
    main()
