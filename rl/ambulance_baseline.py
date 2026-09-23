"""
Adım A: Ambulance waiting time — "before" measurement.

Runs the 3600 s scenario with one emergency vehicle (ambulance_0, depart=1800s)
approaching the TARGET TLS junction on the main arterial.

Two conditions:
  1. actuated_baseline — SUMO's built-in actuated program, no RL (fixed_ts=True)
  2. dqn_seed0        — official DQN model (seed 0, deterministic), ambulance-unaware

Metrics tracked per-step for the ambulance:
  - accumulated waiting time at the junction approach lanes
  - whether the ambulance is currently on a junction approach lane

Output: rl/results/ambulance_baseline.csv  (one row per condition)
"""

import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE  = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
AMB_FILE    = REPO_ROOT / "sumo" / "osm.ambulance.rou.xml"
RESULTS_DIR = Path(__file__).parent / "results"
MODEL_PATH  = Path(__file__).parent / "models" / "dqn_target_tls_v2_seed0.zip"

TARGET_TLS  = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
AMB_ID      = "ambulance_0"
SIM_SECONDS = 3600
DELTA_TIME  = 5

# Approach lanes for TARGET TLS — all incoming lane IDs
# (populated at runtime from traffic_signals after env.reset)
_APPROACH_LANES: list[str] = []


def make_env(use_model: bool, tripinfo_path: str) -> SumoEnvironment:
    """Build env with both normal traffic + ambulance route files."""
    route_files = f"{ROUTE_FILE},{AMB_FILE}"   # SUMO accepts comma-separated list
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=route_files,
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=(not use_model),   # actuated: no RL actions; dqn: RL controls
        reward_fn="pressure",
        min_green=10,
        sumo_warnings=False,
        add_system_info=True,
        add_per_agent_info=False,
        additional_sumo_cmd=f"--tripinfo-output {tripinfo_path}",
    )
    env.ts_ids     = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards      = {TARGET_TLS: None}
    return env


def run_scenario(label: str, use_model: bool) -> dict:
    """
    Run one full scenario. Track ambulance waiting time every delta_time seconds.
    Returns summary dict.
    """
    tripinfo = f"/tmp/amb_{label}_tripinfo.xml"
    print(f"\n  [{label}] starting simulation...")
    env = make_env(use_model=use_model, tripinfo_path=tripinfo)

    if use_model:
        model = DQN.load(str(MODEL_PATH))

    obs, _ = env.reset()

    # Capture approach lane IDs after reset (traffic_signals built)
    approach_lanes = env.traffic_signals[TARGET_TLS].lanes
    print(f"  [{label}] approach lanes at TARGET TLS: {len(approach_lanes)} lanes")

    amb_present       = False   # ambulance has entered the simulation
    amb_arrived       = False   # ambulance has completed its route
    amb_total_wait_s  = 0.0     # accumulated waiting time while on approach lanes
    amb_max_wait_step = 0.0     # max waiting time in a single step
    amb_depart_sim_t  = None
    amb_arrive_sim_t  = None
    step_log          = []

    done = False
    while not done:
        if use_model:
            action, _ = model.predict(obs, deterministic=True)
            obs, _, terminated, truncated, info = env.step(int(action))
        else:
            obs, _, terminated, truncated, info = env.step(action=None)

        sim_t = env.sim_step
        sumo  = env.sumo

        # Track ambulance vehicle state
        active_vehs = sumo.vehicle.getIDList()
        if AMB_ID in active_vehs and not amb_present:
            amb_present    = True
            amb_depart_sim_t = sim_t
            print(f"  [{label}]   ambulance entered simulation at t={sim_t:.0f}s")

        if amb_present and not amb_arrived:
            if AMB_ID in active_vehs:
                lane      = sumo.vehicle.getLaneID(AMB_ID)
                speed     = sumo.vehicle.getSpeed(AMB_ID)
                wait      = sumo.vehicle.getWaitingTime(AMB_ID)   # seconds halted this step
                acc_wait  = sumo.vehicle.getAccumulatedWaitingTime(AMB_ID)
                on_approach = any(lane.startswith(al) for al in approach_lanes)
                step_log.append({
                    "sim_time_s":  sim_t,
                    "speed_ms":    round(speed, 2),
                    "wait_s":      round(wait, 2),
                    "acc_wait_s":  round(acc_wait, 2),
                    "lane":        lane,
                    "on_approach": on_approach,
                })
                if on_approach and wait > 0:
                    amb_total_wait_s  += wait
                    amb_max_wait_step  = max(amb_max_wait_step, wait)
            else:
                # Ambulance left the simulation (arrived at destination)
                if not amb_arrived:
                    amb_arrived      = True
                    amb_arrive_sim_t = sim_t
                    print(f"  [{label}]   ambulance arrived at t={sim_t:.0f}s")

        done = terminated or truncated

    env.close()

    # Authoritative trip info for ambulance
    amb_travel_s = _parse_amb_tripinfo(tripinfo)

    # Determine if ambulance actually waited at junction
    on_approach_steps = [r for r in step_log if r["on_approach"]]
    waiting_steps     = [r for r in on_approach_steps if r["wait_s"] > 0]
    max_acc_wait      = max((r["acc_wait_s"] for r in on_approach_steps), default=0.0)

    print(f"  [{label}] done.")
    print(f"    Ambulance in simulation: t={amb_depart_sim_t}s → "
          f"{'t='+str(amb_arrive_sim_t)+'s' if amb_arrived else 'did not arrive'}")
    print(f"    Steps on approach lanes : {len(on_approach_steps)}")
    print(f"    Steps halted on approach: {len(waiting_steps)}")
    print(f"    Total halted time       : {amb_total_wait_s:.1f}s")
    print(f"    Max acc. waiting time   : {max_acc_wait:.1f}s")
    print(f"    Trip duration (tripinfo): {amb_travel_s:.1f}s" if amb_travel_s else
          f"    Trip duration (tripinfo): not found (did not complete)")

    return {
        "condition":            label,
        "amb_depart_sim_t":     amb_depart_sim_t,
        "amb_arrive_sim_t":     amb_arrive_sim_t if amb_arrived else None,
        "amb_steps_on_approach":len(on_approach_steps),
        "amb_steps_halted":     len(waiting_steps),
        "amb_total_halt_s":     round(amb_total_wait_s, 1),
        "amb_max_acc_wait_s":   round(max_acc_wait, 1),
        "amb_trip_duration_s":  round(amb_travel_s, 1) if amb_travel_s else None,
        "step_log":             step_log,      # not written to summary CSV
    }


def _parse_amb_tripinfo(tripinfo_path: str) -> float:
    """Return ambulance trip duration from tripinfo XML, or 0 if not found."""
    try:
        for trip in ET.parse(tripinfo_path).getroot().findall("tripinfo"):
            if trip.get("id") == AMB_ID:
                return float(trip.get("duration", 0))
    except Exception:
        pass
    return 0.0


def print_comparison(results: list[dict]) -> None:
    print("\n" + "=" * 60)
    print("AMBULANCE WAITING TIME — before ambulance-aware training")
    print("Approach: east arterial (91763916#2→#3→#5), depart t=1800s")
    print("=" * 60)
    for r in results:
        print(f"\n  Condition: {r['condition']}")
        print(f"    Steps halted at junction approach : {r['amb_steps_halted']} "
              f"× {DELTA_TIME}s = {r['amb_steps_halted']*DELTA_TIME}s")
        print(f"    Total halt time                  : {r['amb_total_halt_s']}s")
        print(f"    Max accumulated waiting          : {r['amb_max_acc_wait_s']}s")
        print(f"    Trip duration                    : {r['amb_trip_duration_s']}s")
    print()
    if len(results) == 2:
        a, b = results[0], results[1]
        diff = b["amb_total_halt_s"] - a["amb_total_halt_s"]
        print(f"  DQN vs Actuated halt difference: {diff:+.1f}s  "
              f"({'DQN worse' if diff > 0 else 'DQN better'})")
    print("=" * 60)
    print("\nNOTE: Neither model is ambulance-aware. These are the 'before'")
    print("numbers. After Adım B (ambulance-weighted reward), compare against these.")


def main() -> None:
    print("Ambulance baseline measurement (Adım A)")
    print(f"Route: 91763916#2→#3→#5 → TARGET TLS → 91763916#7")
    print(f"Depart: t=1800s  |  Model: {MODEL_PATH.name}\n")

    results = []

    # Condition 1: SUMO actuated (no RL)
    r_act = run_scenario("actuated_baseline", use_model=False)
    results.append(r_act)

    # Condition 2: DQN seed 0 (ambulance-unaware)
    r_dqn = run_scenario("dqn_seed0_unaware", use_model=True)
    results.append(r_dqn)

    # Save summary (drop step_log column)
    summary = [{k: v for k, v in r.items() if k != "step_log"} for r in results]
    out_csv = RESULTS_DIR / "ambulance_baseline.csv"
    pd.DataFrame(summary).to_csv(out_csv, index=False)
    print(f"\nResults saved to {out_csv}")

    # Save detailed per-step ambulance logs
    for r in results:
        if r["step_log"]:
            detail_path = RESULTS_DIR / f"ambulance_steplog_{r['condition']}.csv"
            pd.DataFrame(r["step_log"]).to_csv(detail_path, index=False)
            print(f"Step log saved to {detail_path}")

    print_comparison(results)


if __name__ == "__main__":
    main()
