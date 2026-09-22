"""
Baseline measurement: SUMO actuated TLS controller (no RL intervention).

Runs the full scenario (3600 s) with fixed_ts=True so sumo-rl never sends
phase-change commands; the target junction keeps its built-in actuated program.
Metrics are collected every DELTA_TIME seconds and saved to results/baseline_metrics.csv.
"""

import os
import sys
from pathlib import Path

import pandas as pd
from sumo_rl import SumoEnvironment

REPO_ROOT = Path(__file__).parent.parent
SUMO_DIR = REPO_ROOT / "sumo"
NET_FILE = SUMO_DIR / "osm.net.xml.gz"
ROUTE_FILE = SUMO_DIR / "osm.passenger.rou.xml"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)
CSV_OUT = RESULTS_DIR / "baseline_metrics.csv"

TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME = 5       # seconds between metric samples (matches sumo-rl default)
LOG_INTERVAL = 300   # print a progress line every N sim-seconds


def build_env() -> SumoEnvironment:
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=str(ROUTE_FILE),
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=True,       # never send RL actions; SUMO runs its own actuated program
        sumo_warnings=False,
        add_system_info=True,
        add_per_agent_info=False,
    )
    # Restrict managed TLS to target only (sumo-rl has no ts_id constructor param).
    # reset() rebuilds traffic_signals from self.ts_ids, so other junctions keep their
    # SUMO-internal actuated timing without sumo-rl tracking overhead.
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


def collect_step_metrics(env: SumoEnvironment, info: dict, arrived_this_step: int) -> dict:
    ts = env.traffic_signals[TARGET_TLS]

    tls_queue: int = ts.get_total_queued()
    tls_waiting_per_lane: list = ts.get_accumulated_waiting_time_per_lane()
    tls_total_waiting: float = sum(tls_waiting_per_lane)
    tls_avg_speed: float = ts.get_average_speed()   # normalized [0,1]; 1.0 = free flow

    return {
        "sim_time_s": env.sim_step,
        # --- target junction metrics ---
        "tls_queue_veh": tls_queue,                        # halting vehicles on approach lanes
        "tls_waiting_time_s": tls_total_waiting,           # accumulated waiting time [s] on approach lanes
        "tls_avg_speed_norm": round(tls_avg_speed, 4),     # normalized speed (1.0 = free flow)
        # --- network-wide metrics (from sumo-rl info dict) ---
        "sys_total_waiting_s": info.get("system_total_waiting_time", 0.0),
        "sys_total_stopped_veh": info.get("system_total_stopped", 0),
        "sys_mean_waiting_s": info.get("system_mean_waiting_time", 0.0),
        "sys_mean_speed_ms": info.get("system_mean_speed", 0.0),  # m/s
        # --- throughput ---
        "arrived_this_step": arrived_this_step,
    }


def print_summary(df: pd.DataFrame, total_arrived: int) -> None:
    print("\n" + "=" * 60)
    print("BASELINE SUMMARY  (actuated TLS, no RL)")
    print("=" * 60)
    print(f"  Simulation duration          : {SIM_SECONDS} s")
    print(f"  Total vehicles arrived       : {total_arrived}")
    print()
    print("  Target junction (Baha Sürelsan × Meltem Blv.)")
    print(f"    Mean queue          : {df['tls_queue_veh'].mean():.2f} veh")
    print(f"    Max  queue          : {df['tls_queue_veh'].max():.0f} veh")
    print(f"    Mean waiting time   : {df['tls_waiting_time_s'].mean():.2f} s")
    print(f"    Max  waiting time   : {df['tls_waiting_time_s'].max():.2f} s")
    print(f"    Mean speed (norm.)  : {df['tls_avg_speed_norm'].mean():.4f}")
    print()
    print("  Network-wide")
    print(f"    Mean total waiting  : {df['sys_total_waiting_s'].mean():.2f} s")
    print(f"    Max  total waiting  : {df['sys_total_waiting_s'].max():.2f} s")
    print(f"    Mean stopped veh    : {df['sys_total_stopped_veh'].mean():.2f}")
    print(f"    Mean speed          : {df['sys_mean_speed_ms'].mean():.2f} m/s")
    print("=" * 60)
    print(f"  CSV saved to: {CSV_OUT}")


def main() -> None:
    print("Building environment...")
    env = build_env()

    print("Resetting environment (starts SUMO)...")
    env.reset()

    # Confirm setup
    managed = list(env.traffic_signals.keys())
    assert managed == [TARGET_TLS], f"Unexpected traffic_signals: {managed}"
    print(f"  Managed TLS: {managed[0]}")
    print(f"  fixed_ts=True → no RL actions will be sent")
    print(f"  Running {SIM_SECONDS} s at delta_time={DELTA_TIME} s "
          f"({SIM_SECONDS // DELTA_TIME} steps)...\n")

    rows = []
    total_arrived = 0
    last_log_time = -LOG_INTERVAL

    while True:
        # With fixed_ts=True, action is ignored; pass None explicitly for clarity
        obs, reward, terminated, truncated, info = env.step(action=None)

        arrived_this_step = env.sumo.simulation.getArrivedNumber()
        total_arrived += arrived_this_step

        row = collect_step_metrics(env, info, arrived_this_step)
        rows.append(row)

        sim_t = row["sim_time_s"]
        if sim_t - last_log_time >= LOG_INTERVAL:
            print(
                f"  t={sim_t:6.0f}s | "
                f"tls_queue={row['tls_queue_veh']:3d} veh | "
                f"tls_wait={row['tls_waiting_time_s']:7.1f}s | "
                f"sys_wait={row['sys_total_waiting_s']:7.1f}s | "
                f"arrived_total={total_arrived}"
            )
            last_log_time = sim_t

        if terminated or truncated:
            break

    env.close()

    df = pd.DataFrame(rows)
    df.to_csv(CSV_OUT, index=False)

    print_summary(df, total_arrived)


if __name__ == "__main__":
    main()
