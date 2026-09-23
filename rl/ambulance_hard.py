"""
Adım A (hard scenarios): ambulance timed to arrive at red lights.

Pipeline:
  1. Run 3600s actuated sim, log TLS state every delta_time seconds.
  2. Build approach-edge → red-window mapping.
  3. For each approach direction, pick 2 "hard" departure times so ambulance
     arrives at the approach lane mid-red (depart = red_start + offset - travel_s).
  4. Write sumo/osm.ambulance_hard.rou.xml.
  5. Run all scenarios × 2 conditions (actuated / DQN seed0).
  6. Output results table + CSVs.

Output:
  rl/results/tls_phase_log.csv          — full per-step phase log
  rl/results/ambulance_hard.csv         — per (scenario, condition) row
  rl/results/ambulance_hard_summary.csv — wide comparison table
  sumo/osm.ambulance_hard.rou.xml       — hard scenario route file
"""

import os, sys, xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import pandas as pd
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import sumolib, traci  # noqa: E402

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE  = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
HARD_FILE   = REPO_ROOT / "sumo" / "osm.ambulance_hard.rou.xml"
RESULTS_DIR = Path(__file__).parent / "results"
MODEL_PATH  = Path(__file__).parent / "models" / "dqn_target_tls_v2_seed0.zip"

TARGET_TLS  = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME  = 5

# State-string indices per approach edge (from probe run)
APPROACH_INDICES = {
    "336112873#4": list(range(0, 4)),    # WEST
    "91763916#5":  list(range(4, 10)),   # EAST
    "91763930#2":  list(range(11, 15)),  # NORTH
    "963338738#0": list(range(15, 20)),  # SOUTH/SOUTH2
}

# Full ambulance routes per approach direction (pre-validated)
APPROACH_ROUTES = {
    "91763916#5":  "91763916#2 91763916#3 91763916#5 91763916#7",    # EAST
    "963338738#0": "91761580#1 91761580#3 963338738#0 91763916#7",   # SOUTH
    "336112873#4": "336112873#1 336112873#3 336112873#4 91763916#7", # WEST
    "91763930#2":  "336128150 91763930#2 91763916#7",                # NORTH
}

# Approach edge → edges BEFORE the approach edge (to estimate travel time)
APPROACH_PREFIXES = {
    "91763916#5":  ["91763916#2", "91763916#3"],
    "963338738#0": ["91761580#1", "91761580#3"],
    "336112873#4": ["336112873#1", "336112873#3"],
    "91763930#2":  ["336128150"],
}

DIRECTION_NAMES = {
    "91763916#5":  "EAST",
    "963338738#0": "SOUTH",
    "336112873#4": "WEST",
    "91763930#2":  "NORTH",
}


# ---------------------------------------------------------------------------
# Step 1 — log TLS phases
# ---------------------------------------------------------------------------

def log_tls_phases() -> tuple[pd.DataFrame, dict[str, list[int]]]:
    """Run actuated sim, return per-step phase log and link-to-edge mapping."""
    print("=== Step 1: logging TLS phases (actuated, 3600s) ===")
    cmd = [
        sumolib.checkBinary("sumo"),
        "-n", str(NET_FILE),
        "-r", str(ROUTE_FILE),
        "--no-warnings", "--no-step-log", "--end", str(SIM_SECONDS),
    ]
    traci.start(cmd, label="phase_log")
    conn = traci.getConnection("phase_log")

    # Build edge → state-string indices from controlled links
    links = conn.trafficlight.getControlledLinks(TARGET_TLS)
    edge_to_indices: dict[str, list[int]] = defaultdict(list)
    for i, lnk in enumerate(links):
        if lnk:
            from_lane = lnk[0][0]
            edge = "_".join(from_lane.split("_")[:-1])
            edge_to_indices[edge].append(i)

    rows = []
    t = 0
    while t <= SIM_SECONDS:
        conn.simulationStep()
        t = conn.simulation.getTime()
        state = conn.trafficlight.getRedYellowGreenState(TARGET_TLS)
        phase_idx = conn.trafficlight.getPhase(TARGET_TLS)
        rows.append({"sim_t": t, "phase_idx": phase_idx, "state": state})

    conn.close()
    df = pd.DataFrame(rows)
    out = RESULTS_DIR / "tls_phase_log.csv"
    df.to_csv(out, index=False)
    print(f"  Saved {len(df)} rows → {out}")
    return df, dict(edge_to_indices)


# ---------------------------------------------------------------------------
# Step 2 — find red windows
# ---------------------------------------------------------------------------

def is_red(state: str, indices: list[int]) -> bool:
    """True if ALL main signal links for this approach are red."""
    return all(state[i] in "rR" for i in indices)


def find_red_windows(df: pd.DataFrame) -> dict[str, list[tuple[float, float]]]:
    """Return {approach_edge: [(start_t, end_t), ...]} for red windows ≥ 12s."""
    windows: dict[str, list[tuple[float, float]]] = {}
    for edge, indices in APPROACH_INDICES.items():
        red_starts = []
        in_red = False
        start_t = None
        for _, row in df.iterrows():
            red = is_red(row["state"], indices)
            if red and not in_red:
                in_red = True
                start_t = row["sim_t"]
            elif not red and in_red:
                in_red = False
                dur = row["sim_t"] - start_t
                if dur >= 12:
                    red_starts.append((start_t, row["sim_t"]))
        windows[edge] = red_starts
    return windows


# ---------------------------------------------------------------------------
# Step 3 — estimate travel times from sumolib edge lengths
# ---------------------------------------------------------------------------

def estimate_travel_times(net_path: str) -> dict[str, float]:
    """Return {approach_edge: seconds_from_depart_to_approach_start}."""
    net = sumolib.net.readNet(net_path)
    amb_speed_factor = 1.4
    travel: dict[str, float] = {}
    for approach_edge, prefix_edges in APPROACH_PREFIXES.items():
        total_s = 0.0
        for eid in prefix_edges:
            e = net.getEdge(eid)
            length = e.getLength()
            speed  = e.getSpeed()           # road speed limit
            total_s += length / (speed * amb_speed_factor)
        travel[approach_edge] = round(total_s, 1)
    return travel


# ---------------------------------------------------------------------------
# Step 4 — pick hard departure times
# ---------------------------------------------------------------------------

def pick_hard_departures(
    red_windows: dict[str, list[tuple[float, float]]],
    travel_times: dict[str, float],
    n_per_direction: int = 2,
    arrive_offset: float = 8.0,    # seconds into the red window to target
    min_depart: float = 60.0,
    max_depart: float = 3400.0,
) -> list[dict]:
    """
    For each direction, pick up to n_per_direction red windows and compute
    the departure time so ambulance arrives arrive_offset seconds after red starts.
    """
    scenarios = []
    vid_counter = 1
    for approach_edge, windows in red_windows.items():
        travel_s   = travel_times.get(approach_edge, 25.0)
        direction  = DIRECTION_NAMES[approach_edge]
        route_str  = APPROACH_ROUTES[approach_edge]
        picked = 0
        # Sort windows by duration descending to pick longest reds first
        for (start_t, end_t) in sorted(windows, key=lambda x: -(x[1]-x[0])):
            red_dur = end_t - start_t
            depart_t = start_t + arrive_offset - travel_s
            if depart_t < min_depart or depart_t > max_depart:
                continue
            # Target arrival = depart_t + travel_s → should land ~arrive_offset into red
            target_arrival = depart_t + travel_s
            vid = f"amb_h{vid_counter}_{direction.lower()}_t{int(depart_t)}"
            scenarios.append({
                "vid":           vid,
                "direction":     direction,
                "approach_edge": approach_edge,
                "depart_t":      round(depart_t),
                "target_red_t":  round(target_arrival),
                "red_dur_s":     round(red_dur),
                "travel_s":      travel_s,
                "route_edges":   route_str,
                "label":         f"{direction} t≈{int(depart_t)} (red {red_dur:.0f}s)",
            })
            vid_counter += 1
            picked += 1
            if picked >= n_per_direction:
                break
    return sorted(scenarios, key=lambda x: x["depart_t"])


# ---------------------------------------------------------------------------
# Step 5 — write route XML
# ---------------------------------------------------------------------------

VTYPE_XML = """\
    <vType id="ambulance"
           vClass="emergency"
           color="1,1,1"
           speedFactor="1.4"
           speedDeviation="0.0"
           emergencyDecel="9.0"
           has.bluelight.device="false"
           length="5.5"
           width="2.1"
           maxSpeed="22.2"/>
"""


def write_route_file(scenarios: list[dict]) -> None:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<routes>", VTYPE_XML]
    for s in scenarios:
        lines.append(
            f'    <!-- {s["label"]} | red_dur={s["red_dur_s"]}s -->\n'
            f'    <vehicle id="{s["vid"]}" type="ambulance"'
            f' depart="{s["depart_t"]}"'
            f' departLane="best" departSpeed="max">\n'
            f'        <route edges="{s["route_edges"]}"/>\n'
            f"    </vehicle>"
        )
    lines.append("</routes>")
    HARD_FILE.write_text("\n".join(lines))
    print(f"  Wrote {len(scenarios)} vehicles → {HARD_FILE}")


# ---------------------------------------------------------------------------
# Step 6 — run hard scenarios
# ---------------------------------------------------------------------------

def make_env(use_model: bool, tripinfo_path: str) -> SumoEnvironment:
    env = SumoEnvironment(
        net_file=str(NET_FILE),
        route_file=f"{ROUTE_FILE},{HARD_FILE}",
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


def run_condition(
    cond_label: str,
    use_model: bool,
    scenarios: list[dict],
) -> list[dict]:
    tripinfo = f"/tmp/amb_hard_{cond_label}_tripinfo.xml"
    env = make_env(use_model=use_model, tripinfo_path=tripinfo)
    model = DQN.load(str(MODEL_PATH)) if use_model else None
    obs, _ = env.reset()
    approach_lanes = env.traffic_signals[TARGET_TLS].lanes

    state = {s["vid"]: {
        "seen": False, "done": False,
        "halt_steps": 0, "halt_total_s": 0.0, "max_acc_wait": 0.0,
        "depart_t": None, "arrive_t": None,
    } for s in scenarios}

    done_sim = False
    while not done_sim:
        if use_model:
            action, _ = model.predict(obs, deterministic=True)
            obs, _, term, trunc, _ = env.step(int(action))
        else:
            obs, _, term, trunc, _ = env.step(action=None)
        sim_t  = env.sim_step
        active = set(env.sumo.vehicle.getIDList())
        for s in scenarios:
            vid = s["vid"]
            st  = state[vid]
            if st["done"]:
                continue
            if vid in active:
                if not st["seen"]:
                    st["seen"] = True
                    st["depart_t"] = sim_t
                lane     = env.sumo.vehicle.getLaneID(vid)
                wait     = env.sumo.vehicle.getWaitingTime(vid)
                acc_wait = env.sumo.vehicle.getAccumulatedWaitingTime(vid)
                on_app   = any(lane.startswith(al) for al in approach_lanes)
                if on_app and wait > 0:
                    st["halt_steps"]   += 1
                    st["halt_total_s"] += wait
                st["max_acc_wait"] = max(st["max_acc_wait"], acc_wait)
            elif st["seen"]:
                st["done"]    = True
                st["arrive_t"] = sim_t
        done_sim = term or trunc
    env.close()

    # Parse tripinfo
    trip_durs: dict[str, float] = {}
    try:
        for trip in ET.parse(tripinfo).getroot().findall("tripinfo"):
            trip_durs[trip.get("id")] = float(trip.get("duration", 0))
    except Exception:
        pass

    rows = []
    for s in scenarios:
        vid = s["vid"]
        st  = state[vid]
        rows.append({
            "scenario_id":    vid,
            "label":          s["label"],
            "direction":      s["direction"],
            "depart_t":       s["depart_t"],
            "target_red_t":   s["target_red_t"],
            "red_dur_s":      s["red_dur_s"],
            "condition":      cond_label,
            "completed":      st["done"],
            "halt_steps":     st["halt_steps"],
            "halt_total_s":   round(st["halt_total_s"], 1),
            "max_acc_wait_s": round(st["max_acc_wait"], 1),
            "trip_duration_s": round(trip_durs[vid], 1) if vid in trip_durs else None,
        })
    return rows


# ---------------------------------------------------------------------------
# Step 7 — print results table
# ---------------------------------------------------------------------------

def print_table(df: pd.DataFrame) -> None:
    act = df[df.condition == "actuated"]
    dqn = df[df.condition == "dqn_seed0"]
    print("\n" + "=" * 90)
    print("HARD SCENARIOS: actuated vs DQN seed0 (ambulance-UNAWARE)")
    print("Ambulances timed to arrive during guaranteed red windows")
    print("=" * 90)
    print(f"{'Label':<32} {'RedDur':>6} | "
          f"{'Act halt':>8} {'ActTrip':>7} | "
          f"{'DQN halt':>8} {'DQNTrip':>7} | "
          f"{'Δ halt':>8}  {'DQN better?':>12}")
    print("-" * 90)
    dqn_better = dqn_worse = dqn_tie = 0
    for _, ar in act.iterrows():
        sid = ar.scenario_id
        dr  = dqn[dqn.scenario_id == sid].iloc[0]
        delta  = dr.halt_total_s - ar.halt_total_s
        better = "YES" if delta < 0 else ("TIE" if delta == 0 else "NO (worse)")
        if delta < 0:   dqn_better += 1
        elif delta > 0: dqn_worse  += 1
        else:           dqn_tie    += 1
        print(f"  {ar.label:<30} {ar.red_dur_s:>6.0f} | "
              f"{ar.halt_total_s:>8.1f} {ar.trip_duration_s or 0:>7.1f} | "
              f"{dr.halt_total_s:>8.1f} {dr.trip_duration_s or 0:>7.1f} | "
              f"{delta:>+8.1f}  {better:>12}")
    print("-" * 90)
    act_mean = act.halt_total_s.mean()
    dqn_mean = dqn.halt_total_s.mean()
    act_max  = act.halt_total_s.max()
    dqn_max  = dqn.halt_total_s.max()
    print(f"  {'MEAN':<30} {'':>6} | "
          f"{act_mean:>8.1f} {'':>7} | "
          f"{dqn_mean:>8.1f} {'':>7} | "
          f"{dqn_mean-act_mean:>+8.1f}")
    print(f"  {'MAX':<30} {'':>6} | "
          f"{act_max:>8.1f} {'':>7} | "
          f"{dqn_max:>8.1f} {'':>7} | "
          f"{dqn_max-act_max:>+8.1f}")
    print()
    print(f"  DQN better : {dqn_better}/{len(act)} | "
          f"TIE: {dqn_tie}/{len(act)} | "
          f"DQN worse: {dqn_worse}/{len(act)}")
    n_zero_dqn = (dqn.halt_total_s == 0).sum()
    n_zero_act = (act.halt_total_s == 0).sum()
    print(f"  DQN 0-halt (lucky) : {n_zero_dqn}/{len(dqn)} scenarios")
    print(f"  Act 0-halt         : {n_zero_act}/{len(act)} scenarios")
    print("=" * 90)
    print(f"\n  'Before' baseline for Adım B:")
    print(f"    Actuated mean halt = {act_mean:.1f}s | max = {act_max:.1f}s")
    print(f"    DQN(unaware) mean  = {dqn_mean:.1f}s | max = {dqn_max:.1f}s")


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main() -> None:
    # --- Phase logging ---
    phase_df, _ = log_tls_phases()

    # --- Red window analysis ---
    print("\n=== Step 2: red window analysis ===")
    red_windows = find_red_windows(phase_df)
    for edge, wins in red_windows.items():
        dir_name = DIRECTION_NAMES.get(edge, edge)
        durations = [e - s for s, e in wins]
        print(f"  {dir_name:6s} ({edge}): {len(wins)} windows, "
              f"max={max(durations):.0f}s, mean={sum(durations)/len(durations):.0f}s"
              if wins else f"  {dir_name}: no windows ≥12s")

    # --- Travel time estimates ---
    print("\n=== Step 3: travel time estimates ===")
    travel_times = estimate_travel_times(str(NET_FILE))
    for edge, t in travel_times.items():
        print(f"  {DIRECTION_NAMES[edge]:6s}: {t}s travel to junction")

    # --- Pick hard departures ---
    print("\n=== Step 4: picking hard departure times ===")
    scenarios = pick_hard_departures(red_windows, travel_times, n_per_direction=2)
    for s in scenarios:
        print(f"  {s['vid']}: depart={s['depart_t']}s → "
              f"arrive≈{s['target_red_t']}s (red for {s['red_dur_s']}s)")

    # --- Write route file ---
    print("\n=== Step 5: writing route file ===")
    write_route_file(scenarios)

    # --- Run scenarios ---
    print(f"\n=== Step 6: running {len(scenarios)*2} simulations ===")
    all_rows = []
    for cond_label, use_model in [("actuated", False), ("dqn_seed0", True)]:
        print(f"\n--- condition: {cond_label} ---")
        rows = run_condition(cond_label, use_model, scenarios)
        for r in rows:
            status = f"halt={r['halt_total_s']:.1f}s  trip={r['trip_duration_s']}s" \
                     if r["completed"] else "DID NOT COMPLETE"
            print(f"  {r['label']:<38} {status}")
        all_rows.extend(rows)

    df = pd.DataFrame(all_rows)
    csv_path = RESULTS_DIR / "ambulance_hard.csv"
    df.to_csv(csv_path, index=False)

    # Wide summary
    act = df[df.condition == "actuated"].set_index("scenario_id")
    dqn = df[df.condition == "dqn_seed0"].set_index("scenario_id")
    summary = []
    for s in scenarios:
        vid = s["vid"]
        summary.append({
            "scenario":        s["label"],
            "direction":       s["direction"],
            "depart_t":        s["depart_t"],
            "target_red_t":    s["target_red_t"],
            "red_dur_s":       s["red_dur_s"],
            "actuated_halt_s": act.loc[vid, "halt_total_s"],
            "actuated_trip_s": act.loc[vid, "trip_duration_s"],
            "dqn_halt_s":      dqn.loc[vid, "halt_total_s"],
            "dqn_trip_s":      dqn.loc[vid, "trip_duration_s"],
            "delta_halt_s":    round(float(dqn.loc[vid, "halt_total_s"]) -
                                     float(act.loc[vid, "halt_total_s"]), 1),
            "dqn_better":      float(dqn.loc[vid, "halt_total_s"]) <
                                float(act.loc[vid, "halt_total_s"]),
        })
    pd.DataFrame(summary).to_csv(RESULTS_DIR / "ambulance_hard_summary.csv", index=False)

    print_table(df)
    print(f"\nSaved: {csv_path}")
    print(f"Saved: {RESULTS_DIR / 'ambulance_hard_summary.csv'}")


if __name__ == "__main__":
    main()
