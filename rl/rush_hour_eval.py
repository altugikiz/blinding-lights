"""
Rush-hour stress test: evaluate v2_seed0 (no training) on 1x / 2x / 3x traffic density.

Route generation strategy
--------------------------
The existing osm.passenger.rou.xml has 844 vehicles spanning 0-3596 s (≈4.27 s mean gap).
To double/triple density while keeping uniform flow throughout the simulation:
  - 2x: original 844 + 844 copies shifted by +2.13 s  → 1688 vehicles, ≈2.13 s gap
  - 3x: original 844 + two copies shifted +1.42 s and +2.84 s → 2532 vehicles, ≈1.42 s gap

Full routes (edge lists) are already present in the .rou.xml; no duarouter call needed.

Trips metric
------------
To avoid the getArrivedNumber() per-step accumulator bug, we enable tripinfo output and
count completed trips from the XML file after each simulation run.
"""

import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from copy import deepcopy

import numpy as np
import pandas as pd
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT = Path(__file__).parent.parent
SUMO_DIR = REPO_ROOT / "sumo"
NET_FILE = SUMO_DIR / "osm.net.xml.gz"
BASE_ROUTE = SUMO_DIR / "osm.passenger.rou.xml"
RUSH2X_ROUTE = SUMO_DIR / "osm.passenger.rush2x.rou.xml"
RUSH3X_ROUTE = SUMO_DIR / "osm.passenger.rush3x.rou.xml"
MODEL_PATH = Path(__file__).parent / "models" / "dqn_target_tls_v2_seed0.zip"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)
CSV_OUT = RESULTS_DIR / "rush_hour_test.csv"

TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME = 5


# ---------------------------------------------------------------------------
# Route file generation
# ---------------------------------------------------------------------------

def _last_depart(tree: ET.ElementTree) -> float:
    vehicles = tree.findall(".//vehicle")
    return max(float(v.get("depart")) for v in vehicles)


def generate_route_file(multiplier: int, out_path: Path) -> None:
    if out_path.exists():
        print(f"  {out_path.name} already exists — skipping generation.")
        return

    tree = ET.parse(BASE_ROUTE)
    root = tree.getroot()

    vehicles = root.findall("vehicle")
    n = len(vehicles)
    last_t = _last_depart(tree)
    shift = last_t / (n * multiplier - 1)   # gap between each copy's vehicles

    print(f"  Generating {multiplier}x route: {n} base vehicles, "
          f"{n * multiplier} total, shift={shift:.3f} s/copy ...")

    # Remove original vehicles from root (we will re-insert sorted)
    for v in vehicles:
        root.remove(v)

    all_vehicles = []
    for copy_idx in range(multiplier):
        offset = copy_idx * shift
        for orig_idx, v in enumerate(vehicles):
            new_v = deepcopy(v)
            orig_depart = float(v.get("depart"))
            new_depart = round(orig_depart + offset, 4)
            new_id = f"{v.get('id')}_c{copy_idx}" if copy_idx > 0 else v.get("id")
            new_v.set("id", new_id)
            new_v.set("depart", str(new_depart))
            all_vehicles.append((new_depart, new_v))

    all_vehicles.sort(key=lambda x: x[0])
    for _, v in all_vehicles:
        root.append(v)

    tree.write(str(out_path), encoding="unicode", xml_declaration=True)
    print(f"  Written: {out_path.name} ({len(all_vehicles)} vehicles)")


# ---------------------------------------------------------------------------
# Environment helpers
# ---------------------------------------------------------------------------

def _tripinfo_path(label: str) -> Path:
    return RESULTS_DIR / f"tripinfo_{label}.xml"


def make_env(route_file: Path, label: str, fixed_ts: bool) -> SumoEnvironment:
    tripinfo = str(_tripinfo_path(label))
    add_opts = f'--tripinfo-output {tripinfo}'
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=str(route_file),
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=fixed_ts,
        sumo_warnings=False,
        add_system_info=True,
        add_per_agent_info=False,
        sumo_seed=42,
        additional_sumo_cmd=add_opts,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def count_trips_from_xml(label: str) -> int:
    path = _tripinfo_path(label)
    if not path.exists():
        return -1
    tree = ET.parse(path)
    return len(tree.findall("tripinfo"))


# ---------------------------------------------------------------------------
# Run a single simulation, return metrics dict
# ---------------------------------------------------------------------------

def run_sim(route_file: Path, label: str, model: DQN | None) -> dict:
    fixed_ts = model is None
    mode = "actuated" if fixed_ts else "dqn_v2"
    print(f"\n  [{label} | {mode}] starting ...")

    env = make_env(route_file, label, fixed_ts)
    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]

    waits, queues, speeds = [], [], []
    done = False

    while not done:
        if fixed_ts:
            obs, _, term, trunc, info = env.step(action=None)
        else:
            action, _ = model.predict(obs, deterministic=True)
            obs, _, term, trunc, info = env.step(int(action))

        waits.append(info.get("system_mean_waiting_time", 0.0))
        queues.append(ts.get_total_queued())
        speeds.append(ts.get_average_speed())
        done = term or trunc

    env.close()

    trips = count_trips_from_xml(label)

    return {
        "label": label,
        "mode": mode,
        "mean_wait_s": round(float(np.mean(waits)), 2),
        "max_wait_s": round(float(np.max(waits)), 2),
        "mean_queue": round(float(np.mean(queues)), 2),
        "mean_speed_norm": round(float(np.mean(speeds)), 3),
        "trips_completed": trips,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

SCENARIOS = [
    ("normal",  BASE_ROUTE,    844),
    ("rush_2x", RUSH2X_ROUTE, 1688),
    ("rush_3x", RUSH3X_ROUTE, 2532),
]


def main() -> None:
    # 1. Generate route files
    print("=== Generating route files ===")
    generate_route_file(2, RUSH2X_ROUTE)
    generate_route_file(3, RUSH3X_ROUTE)

    # 2. Load model (eval only — no training)
    print(f"\n=== Loading model: {MODEL_PATH.name} ===")
    model = DQN.load(str(MODEL_PATH))
    print("  Model loaded.")

    # 3. Run all 6 simulations (3 densities × 2 controllers)
    print("\n=== Running simulations ===")
    rows = []
    for density_label, route_file, n_veh in SCENARIOS:
        for use_model in [False, True]:
            sim_label = f"{density_label}_{'dqn' if use_model else 'actuated'}"
            result = run_sim(route_file, sim_label, model if use_model else None)
            result["density"] = density_label
            result["n_vehicles"] = n_veh
            rows.append(result)
            print(f"    {sim_label}: mean_wait={result['mean_wait_s']}s  "
                  f"max_wait={result['max_wait_s']}s  "
                  f"queue={result['mean_queue']}  "
                  f"speed={result['mean_speed_norm']}  "
                  f"trips={result['trips_completed']}")

    # 4. Build comparison table
    df = pd.DataFrame(rows)
    df.to_csv(CSV_OUT, index=False)

    print("\n" + "=" * 72)
    print("RUSH HOUR STRESS TEST — SUMMARY")
    print("=" * 72)
    print(f"{'Density':<12} {'Controller':<12} {'mean_wait':>10} {'max_wait':>10} "
          f"{'queue':>7} {'speed':>7} {'trips':>7}")
    print("-" * 72)
    for _, row in df.iterrows():
        print(f"{row['density']:<12} {row['mode']:<12} "
              f"{row['mean_wait_s']:>9.2f}s "
              f"{row['max_wait_s']:>9.2f}s "
              f"{row['mean_queue']:>7.2f} "
              f"{row['mean_speed_norm']:>7.3f} "
              f"{row['trips_completed']:>7}")

    print("\n  % improvement of DQN v2 over actuated (mean_wait):")
    for density_label, _, _ in SCENARIOS:
        act_row = df[(df["density"] == density_label) & (df["mode"] == "actuated")].iloc[0]
        dqn_row = df[(df["density"] == density_label) & (df["mode"] == "dqn_v2")].iloc[0]
        if act_row["mean_wait_s"] > 0:
            pct = (act_row["mean_wait_s"] - dqn_row["mean_wait_s"]) / act_row["mean_wait_s"] * 100
            print(f"    {density_label:<12}: {pct:+.1f}%  "
                  f"(actuated={act_row['mean_wait_s']}s  dqn={dqn_row['mean_wait_s']}s)")

    print(f"\n  CSV saved: {CSV_OUT}")


if __name__ == "__main__":
    main()
