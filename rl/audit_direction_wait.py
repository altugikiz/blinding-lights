"""
Per-direction waiting time audit for dqn_domain_random_s1.
Measures N/E/S/W separately: total, mean, max, P95 accumulated waiting time.
5 SUMO seeds, 1x route file. No retraining.
"""

import os, sys
from pathlib import Path
import numpy as np
import csv

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE  = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
MODELS_DIR  = Path(__file__).parent / "models"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

MODEL_PATH = MODELS_DIR / "dqn_domain_random_s1.zip"
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME  = 5
SUMO_SEEDS  = [42, 43, 44, 45, 46]

APPROACH_TO_DIR = {
    "91763916#5":  "EAST",
    "963338738#0": "SOUTH",
    "336112873#4": "WEST",
    "91763930#2":  "NORTH",
}
DIRECTIONS = ["EAST", "SOUTH", "WEST", "NORTH"]


def run_seed(model: DQN, sumo_seed: int) -> dict:
    env = SumoEnvironment(
        net_file=str(NET_FILE), route_file=str(ROUTE_FILE),
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=DELTA_TIME,
        single_agent=True, fixed_ts=False, reward_fn="pressure",
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=sumo_seed,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}

    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]

    lane_to_dir = {lane: APPROACH_TO_DIR.get(lane.rsplit("_", 1)[0])
                   for lane in ts.lanes}

    # Per-step mean accumulated waiting time per direction (one value per step)
    dir_series = {d: [] for d in DIRECTIONS}
    done = False

    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))

        lane_wait_list = ts.get_accumulated_waiting_time_per_lane()
        lane_w_map = dict(zip(ts.lanes, lane_wait_list))

        for d in DIRECTIONS:
            vals = [w for lane, w in lane_w_map.items() if lane_to_dir.get(lane) == d]
            dir_series[d].append(np.mean(vals) if vals else 0.0)

        done = term or trunc

    env.close()

    result = {"sumo_seed": sumo_seed}
    for d in DIRECTIONS:
        s = np.array(dir_series[d])
        result[f"{d}_mean"] = round(float(np.mean(s)), 2)
        result[f"{d}_max"]  = round(float(np.max(s)), 2)
        result[f"{d}_p95"]  = round(float(np.percentile(s, 95)), 2)
        result[f"{d}_total"] = round(float(np.sum(s)), 1)
    return result


def main():
    model = DQN.load(str(MODEL_PATH))
    rows = []

    for seed in SUMO_SEEDS:
        r = run_seed(model, seed)
        rows.append(r)

    # Print table
    print(f"\n{'='*90}")
    print("PER-DIRECTION WAITING TIME AUDIT  —  dqn_domain_random_s1  (1x traffic, 5 seeds)")
    print(f"{'='*90}")
    print(f"\nMetric: accumulated waiting time per lane, averaged per direction each step.")
    print(f"        total = sum over all steps | mean/max/p95 across steps.\n")

    # Mean waiting time table
    print(f"{'Seed':>6} | {'EAST mean':>10} {'SOUTH mean':>11} {'WEST mean':>10} {'NORTH mean':>11} | {'WN/ES':>6}")
    print("-" * 70)
    for r in rows:
        es = (r["EAST_mean"] + r["SOUTH_mean"]) / 2
        wn = (r["WEST_mean"] + r["NORTH_mean"]) / 2
        ratio = round(wn / es, 2) if es > 0 else None
        print(f"{r['sumo_seed']:>6} | {r['EAST_mean']:>10.2f} {r['SOUTH_mean']:>11.2f} "
              f"{r['WEST_mean']:>10.2f} {r['NORTH_mean']:>11.2f} | {str(ratio):>6}")

    # Max waiting time table
    print(f"\n{'Seed':>6} | {'EAST max':>10} {'SOUTH max':>10} {'WEST max':>9} {'NORTH max':>10}")
    print("-" * 55)
    for r in rows:
        print(f"{r['sumo_seed']:>6} | {r['EAST_max']:>10.2f} {r['SOUTH_max']:>10.2f} "
              f"{r['WEST_max']:>9.2f} {r['NORTH_max']:>10.2f}")

    # P95 table
    print(f"\n{'Seed':>6} | {'EAST p95':>10} {'SOUTH p95':>10} {'WEST p95':>9} {'NORTH p95':>10}")
    print("-" * 55)
    for r in rows:
        print(f"{r['sumo_seed']:>6} | {r['EAST_p95']:>10.2f} {r['SOUTH_p95']:>10.2f} "
              f"{r['WEST_p95']:>9.2f} {r['NORTH_p95']:>10.2f}")

    # Cross-seed aggregates
    print(f"\n{'--- Cross-seed aggregate (mean ± std across 5 seeds) ---':}")
    print(f"{'':>8} {'EAST':>10} {'SOUTH':>10} {'WEST':>9} {'NORTH':>10}")
    print("-" * 55)
    for metric in ["mean", "max", "p95"]:
        agg = {}
        for d in DIRECTIONS:
            vals = [r[f"{d}_{metric}"] for r in rows]
            agg[d] = (round(np.mean(vals), 2), round(np.std(vals), 2))
        print(f"{'  '+metric:>8} | "
              f"{agg['EAST'][0]:>6.2f}±{agg['EAST'][1]:<3.2f} "
              f"{agg['SOUTH'][0]:>6.2f}±{agg['SOUTH'][1]:<4.2f} "
              f"{agg['WEST'][0]:>5.2f}±{agg['WEST'][1]:<3.2f} "
              f"{agg['NORTH'][0]:>6.2f}±{agg['NORTH'][1]:<3.2f}")

    print(f"\n{'--- WN/ES breakdown: which direction dominates the asymmetry? ---':}")
    for r in rows:
        es = (r["EAST_mean"] + r["SOUTH_mean"]) / 2
        wn = (r["WEST_mean"] + r["NORTH_mean"]) / 2
        ratio = round(wn / es, 2) if es > 0 else None
        low_dir = min(DIRECTIONS, key=lambda d: r[f"{d}_mean"])
        high_dir = max(DIRECTIONS, key=lambda d: r[f"{d}_mean"])
        print(f"  seed {r['sumo_seed']}: WN/ES={ratio}  "
              f"lowest={low_dir}({r[f'{low_dir}_mean']}s)  "
              f"highest={high_dir}({r[f'{high_dir}_mean']}s)  "
              f"ratio={round(r[f'{high_dir}_mean']/max(r[f'{low_dir}_mean'],0.01),1)}x")

    # CSV
    csv_path = RESULTS_DIR / "direction_wait_audit.csv"
    fieldnames = ["sumo_seed"] + [f"{d}_{m}" for d in DIRECTIONS
                                   for m in ["mean", "max", "p95", "total"]]
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    print(f"\nCSV: {csv_path.name}")


if __name__ == "__main__":
    main()
