"""
NORTH spike audit for dqn_domain_random_s1.
Logs every step where any NORTH lane's accumulated waiting time exceeds 60s.
Records: sim time, per-lane wait, vehicle count in each NORTH lane, green phase.
5 SUMO seeds.
"""

import os, sys, csv
from pathlib import Path
import numpy as np

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci

from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT  = Path(__file__).parent.parent
NET_FILE   = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
MODELS_DIR = Path(__file__).parent / "models"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

MODEL_PATH = MODELS_DIR / "dqn_domain_random_s1.zip"
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME  = 5
SUMO_SEEDS  = [42, 43, 44, 45, 46]
SPIKE_THRESH = 60.0  # seconds

NORTH_EDGE = "91763930#2"


def run_seed(model: DQN, sumo_seed: int) -> list[dict]:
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

    north_lanes = [l for l in ts.lanes if l.rsplit("_", 1)[0] == NORTH_EDGE]

    spike_rows = []
    step_num = 0
    done = False

    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))
        step_num += 1
        sim_time = step_num * DELTA_TIME

        lane_wait_list = ts.get_accumulated_waiting_time_per_lane()
        lane_w_map = dict(zip(ts.lanes, lane_wait_list))

        for lane in north_lanes:
            wait = lane_w_map.get(lane, 0.0)
            if wait >= SPIKE_THRESH:
                # Count vehicles in this lane via TraCI
                veh_count = len(traci.lane.getLastStepVehicleIDs(lane))
                spike_rows.append({
                    "sumo_seed": sumo_seed,
                    "sim_time_s": sim_time,
                    "lane": lane,
                    "accumulated_wait_s": round(wait, 1),
                    "veh_count_in_lane": veh_count,
                    "green_phase": ts.green_phase,
                    "time_since_phase_change": ts.time_since_last_phase_change,
                })

        done = term or trunc

    env.close()
    return spike_rows


def main():
    model = DQN.load(str(MODEL_PATH))
    all_spikes = []

    for seed in SUMO_SEEDS:
        rows = run_seed(model, seed)
        all_spikes.extend(rows)

    # ---- per-seed summary ----
    print(f"\n{'='*80}")
    print(f"NORTH SPIKE AUDIT  —  dqn_domain_random_s1  (threshold={SPIKE_THRESH}s)")
    print(f"{'='*80}")

    for seed in SUMO_SEEDS:
        seed_rows = [r for r in all_spikes if r["sumo_seed"] == seed]
        if not seed_rows:
            print(f"\n  seed {seed}: NO spikes >= {SPIKE_THRESH}s")
            continue

        max_wait = max(r["accumulated_wait_s"] for r in seed_rows)
        unique_times = sorted(set(r["sim_time_s"] for r in seed_rows))
        spike_windows = _group_consecutive(unique_times, gap=DELTA_TIME * 3)

        print(f"\n  seed {seed}: {len(seed_rows)} spike-steps  |  max_wait={max_wait}s  "
              f"|  {len(spike_windows)} separate spike window(s)")

        # Show timeline of spike windows
        for wi, window in enumerate(spike_windows):
            t_start, t_end = window[0], window[-1]
            window_rows = [r for r in seed_rows if r["sim_time_s"] in window]
            max_w_in_window = max(r["accumulated_wait_s"] for r in window_rows)
            max_veh = max(r["veh_count_in_lane"] for r in window_rows)
            min_veh = min(r["veh_count_in_lane"] for r in window_rows)
            print(f"    window {wi+1}: t={t_start}–{t_end}s  "
                  f"peak_wait={max_w_in_window}s  "
                  f"veh_in_lane={min_veh}–{max_veh}  "
                  f"steps={len(window)}")

        # Show per-step detail for the peak window
        peak_row = max(seed_rows, key=lambda r: r["accumulated_wait_s"])
        peak_window_rows = [
            r for r in seed_rows
            if abs(r["sim_time_s"] - peak_row["sim_time_s"]) <= 60
        ]
        peak_window_rows.sort(key=lambda r: r["sim_time_s"])
        print(f"    --- peak window detail (±60s around max) ---")
        print(f"    {'time':>6}  {'lane':<26}  {'wait_s':>8}  {'veh':>4}  {'phase':>6}  {'phase_age':>10}")
        for r in peak_window_rows:
            print(f"    {r['sim_time_s']:>6}  {r['lane']:<26}  "
                  f"{r['accumulated_wait_s']:>8.1f}  {r['veh_count_in_lane']:>4}  "
                  f"{r['green_phase']:>6}  {r['time_since_phase_change']:>10.1f}")

    # ---- aggregate ----
    print(f"\n{'='*80}")
    print(f"AGGREGATE (all 5 seeds)")
    print(f"{'='*80}")
    for seed in SUMO_SEEDS:
        seed_rows = [r for r in all_spikes if r["sumo_seed"] == seed]
        veh_at_peak = [r["veh_count_in_lane"] for r in seed_rows if
                       r["accumulated_wait_s"] == max((x["accumulated_wait_s"] for x in seed_rows), default=0)]
        spike_windows = _group_consecutive(
            sorted(set(r["sim_time_s"] for r in seed_rows)), gap=DELTA_TIME * 3)
        max_wait = max((r["accumulated_wait_s"] for r in seed_rows), default=0.0)
        print(f"  seed {seed}: NORTH max={max_wait}s  "
              f"windows={len(spike_windows)}  "
              f"veh_at_peak={veh_at_peak}")

    # ---- CSV ----
    csv_path = RESULTS_DIR / "north_spike_audit.csv"
    if all_spikes:
        with open(csv_path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(all_spikes[0].keys()))
            w.writeheader()
            w.writerows(all_spikes)
    print(f"\nCSV: {csv_path.name}  ({len(all_spikes)} spike-step rows)")


def _group_consecutive(times: list, gap: int) -> list[list]:
    """Group a sorted list of times into windows where consecutive gap <= `gap`."""
    if not times:
        return []
    windows, current = [], [times[0]]
    for t in times[1:]:
        if t - current[-1] <= gap:
            current.append(t)
        else:
            windows.append(current)
            current = [t]
    windows.append(current)
    return windows


if __name__ == "__main__":
    main()
