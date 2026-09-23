"""
Adım A (extended): Multi-scenario ambulance sensitivity analysis.

6 ambulances × 2 conditions (actuated / DQN seed0 unaware) = 12 runs total.
Each scenario has a different departure time and approach direction.

Metrics per ambulance: halted steps on approach, total halt time,
max accumulated waiting, trip duration (tripinfo).

Output:
  rl/results/ambulance_multi.csv   — one row per (scenario, condition)
  rl/results/ambulance_multi_summary.csv — aggregated comparison table
"""

import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT    = Path(__file__).parent.parent
NET_FILE     = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE   = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
AMB_FILE     = REPO_ROOT / "sumo" / "osm.ambulance_multi.rou.xml"
RESULTS_DIR  = Path(__file__).parent / "results"
MODEL_PATH   = Path(__file__).parent / "models" / "dqn_target_tls_v2_seed0.zip"

TARGET_TLS   = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS  = 3600
DELTA_TIME   = 5

# All 6 ambulance vehicle IDs and their labels for reporting
AMBULANCES = [
    ("amb_s1_east_t600",    "S1 EAST   t=600"),
    ("amb_s2_south_t1200",  "S2 SOUTH  t=1200"),
    ("amb_s3_west_t1800",   "S3 WEST   t=1800"),
    ("amb_s4_east_t2400",   "S4 EAST   t=2400"),
    ("amb_s5_south2_t2700", "S5 SOUTH2 t=2700"),
    ("amb_s6_north_t3000",  "S6 NORTH  t=3000"),
]


def make_env(use_model: bool, tripinfo_path: str) -> SumoEnvironment:
    route_files = f"{ROUTE_FILE},{AMB_FILE}"
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=route_files,
        use_gui=False,
        num_seconds=SIM_SECONDS,
        delta_time=DELTA_TIME,
        single_agent=True,
        fixed_ts=(not use_model),
        reward_fn="pressure",
        min_green=10,
        sumo_warnings=False,
        add_system_info=False,
        add_per_agent_info=False,
        additional_sumo_cmd=f"--tripinfo-output {tripinfo_path}",
    )
    env.ts_ids       = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards      = {TARGET_TLS: None}
    return env


def _parse_tripinfo(path: str, veh_id: str) -> float | None:
    """Return trip duration for a specific vehicle from tripinfo XML."""
    try:
        for trip in ET.parse(path).getroot().findall("tripinfo"):
            if trip.get("id") == veh_id:
                return float(trip.get("duration", 0))
    except Exception:
        pass
    return None


def run_condition(label: str, use_model: bool) -> list[dict]:
    """
    Run one full 3600s simulation tracking all 6 ambulances.
    Returns list of per-ambulance result dicts.
    """
    tripinfo = f"/tmp/amb_multi_{label}_tripinfo.xml"
    env = make_env(use_model=use_model, tripinfo_path=tripinfo)
    if use_model:
        model = DQN.load(str(MODEL_PATH))
    obs, _ = env.reset()
    approach_lanes = env.traffic_signals[TARGET_TLS].lanes

    # Per-ambulance tracking state
    state = {vid: {
        "seen": False, "done": False,
        "depart_t": None, "arrive_t": None,
        "halt_steps": 0, "halt_total_s": 0.0,
        "max_acc_wait": 0.0,
    } for vid, _ in AMBULANCES}

    done_sim = False
    while not done_sim:
        if use_model:
            action, _ = model.predict(obs, deterministic=True)
            obs, _, term, trunc, _ = env.step(int(action))
        else:
            obs, _, term, trunc, _ = env.step(action=None)

        sim_t   = env.sim_step
        sumo    = env.sumo
        active  = set(sumo.vehicle.getIDList())

        for vid, _ in AMBULANCES:
            s = state[vid]
            if s["done"]:
                continue
            if vid in active:
                if not s["seen"]:
                    s["seen"]    = True
                    s["depart_t"] = sim_t
                lane     = sumo.vehicle.getLaneID(vid)
                wait     = sumo.vehicle.getWaitingTime(vid)
                acc_wait = sumo.vehicle.getAccumulatedWaitingTime(vid)
                on_app   = any(lane.startswith(al) for al in approach_lanes)
                if on_app:
                    if wait > 0:
                        s["halt_steps"]   += 1
                        s["halt_total_s"] += wait
                    s["max_acc_wait"] = max(s["max_acc_wait"], acc_wait)
            elif s["seen"] and not s["done"]:
                s["done"]     = True
                s["arrive_t"] = sim_t

        done_sim = term or trunc
    env.close()

    # Build result rows
    rows = []
    for vid, slabel in AMBULANCES:
        s = state[vid]
        trip_dur = _parse_tripinfo(tripinfo, vid)
        rows.append({
            "scenario_id":      vid,
            "scenario_label":   slabel,
            "condition":        label,
            "depart_t":         s["depart_t"],
            "arrive_t":         s["arrive_t"],
            "completed":        s["done"],
            "halt_steps":       s["halt_steps"],
            "halt_total_s":     round(s["halt_total_s"], 1),
            "max_acc_wait_s":   round(s["max_acc_wait"], 1),
            "trip_duration_s":  round(trip_dur, 1) if trip_dur is not None else None,
        })
    return rows


def print_table(df: pd.DataFrame) -> None:
    """Print per-scenario comparison table and aggregate stats."""
    act = df[df.condition == "actuated"]
    dqn = df[df.condition == "dqn_seed0"]

    print("\n" + "=" * 80)
    print("AMBULANCE MULTI-SCENARIO: actuated vs DQN seed0 (ambulance-UNAWARE)")
    print("Metric: halt_total_s = total seconds halted on junction approach lanes")
    print("=" * 80)
    print(f"{'Scenario':<22} {'Depart':>6} | "
          f"{'Act halt':>8} {'Act trip':>8} | "
          f"{'DQN halt':>8} {'DQN trip':>8} | "
          f"{'Δ halt':>8}  {'DQN better?':>12}")
    print("-" * 80)

    dqn_better = 0
    for _, ar in act.iterrows():
        sid   = ar.scenario_id
        dr    = dqn[dqn.scenario_id == sid].iloc[0]
        delta = dr.halt_total_s - ar.halt_total_s
        better = "YES" if delta < 0 else ("TIE" if delta == 0 else "NO")
        if delta < 0:
            dqn_better += 1
        print(f"  {ar.scenario_label:<20} {ar.depart_t or '?':>6.0f} | "
              f"{ar.halt_total_s:>8.1f} {ar.trip_duration_s or 0:>8.1f} | "
              f"{dr.halt_total_s:>8.1f} {dr.trip_duration_s or 0:>8.1f} | "
              f"{delta:>+8.1f}  {better:>12}")

    print("-" * 80)

    act_mean = act.halt_total_s.mean()
    dqn_mean = dqn.halt_total_s.mean()
    act_max  = act.halt_total_s.max()
    dqn_max  = dqn.halt_total_s.max()
    print(f"  {'MEAN':<20} {'':>6} | "
          f"{act_mean:>8.1f} {'':>8} | "
          f"{dqn_mean:>8.1f} {'':>8} | "
          f"{dqn_mean-act_mean:>+8.1f}")
    print(f"  {'MAX':<20} {'':>6} | "
          f"{act_max:>8.1f} {'':>8} | "
          f"{dqn_max:>8.1f} {'':>8} | "
          f"{dqn_max-act_max:>+8.1f}")
    print()
    print(f"  DQN better in {dqn_better}/{len(act)} scenarios")
    n_lucky = sum(1 for _, r in dqn[dqn.halt_total_s == 0].iterrows() if True)
    print(f"  DQN 0-halt (lucky green) : {n_lucky} scenario(s)")
    print(f"  Act 0-halt               : {(act.halt_total_s == 0).sum()} scenario(s)")
    print("=" * 80)
    print("\nNOTE: 'before' numbers for Adım B comparison.")
    print(f"  Actuated mean halt: {act_mean:.1f}s | DQN mean halt: {dqn_mean:.1f}s")


def main() -> None:
    print("Multi-scenario ambulance baseline (Adım A extended)")
    print(f"6 scenarios × 2 conditions = 12 simulations × ~9s ≈ ~2 min\n")

    all_rows = []

    for cond_label, use_model in [("actuated", False), ("dqn_seed0", True)]:
        print(f"--- Running condition: {cond_label} ---")
        rows = run_condition(cond_label, use_model)
        for r in rows:
            if r["completed"]:
                print(f"  {r['scenario_label']:22s}  halt={r['halt_total_s']:5.1f}s  "
                      f"trip={r['trip_duration_s']}s")
            else:
                print(f"  {r['scenario_label']:22s}  DID NOT COMPLETE")
        all_rows.extend(rows)

    df = pd.DataFrame(all_rows)
    csv_path = RESULTS_DIR / "ambulance_multi.csv"
    df.to_csv(csv_path, index=False)

    print_table(df)

    # Summary CSV (wide format: one row per scenario)
    act = df[df.condition == "actuated"].set_index("scenario_id")
    dqn = df[df.condition == "dqn_seed0"].set_index("scenario_id")
    summary_rows = []
    for vid, slabel in AMBULANCES:
        summary_rows.append({
            "scenario":              slabel,
            "depart_t":              act.loc[vid, "depart_t"],
            "actuated_halt_s":       act.loc[vid, "halt_total_s"],
            "actuated_trip_s":       act.loc[vid, "trip_duration_s"],
            "dqn_halt_s":            dqn.loc[vid, "halt_total_s"],
            "dqn_trip_s":            dqn.loc[vid, "trip_duration_s"],
            "delta_halt_s":          round(dqn.loc[vid, "halt_total_s"] - act.loc[vid, "halt_total_s"], 1),
            "dqn_better":            dqn.loc[vid, "halt_total_s"] < act.loc[vid, "halt_total_s"],
        })
    pd.DataFrame(summary_rows).to_csv(RESULTS_DIR / "ambulance_multi_summary.csv", index=False)
    print(f"\nSaved: {csv_path}")
    print(f"Saved: {RESULTS_DIR / 'ambulance_multi_summary.csv'}")


if __name__ == "__main__":
    main()
