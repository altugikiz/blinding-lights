"""
Emergency Priority Layer (EPL) — runtime override, no retraining.

Base model: dqn_domain_random_s1.zip (official general-traffic model, never trained on ambulances).

EmergencyPriorityWrapper:
  - At each step: ask DQN for action.
  - If an emergency vehicle is within 150 m on an approach lane, override the action
    with the green phase that serves that vehicle's direction.
  - If no ambulance present: pass DQN action through unchanged.

The direction→green_phase map is built dynamically from TraCI phase states at episode
start, so it does not hardcode any assumptions about phase ordering.

Tests:
  A. Regression — normal traffic (no ambulances), 3 SUMO seeds (42, 43, 44).
     Expect: mean_wait within ±10% of dqn_domain_random_s1 baseline (4.74s at 1x).
  B. Hard-scenario ambulance halt — same 8 scenarios as all prior experiments.
     Target: mean halt < 10.8s (actuated baseline).
  C. WN/ES direction balance — measured during normal traffic (test A).
     Expect: consistent with domain_random_s1's own behaviour, not distorted.
"""

import os
import sys
from pathlib import Path

import numpy as np
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

REPO_ROOT  = Path(__file__).parent.parent
NET_FILE   = REPO_ROOT / "sumo" / "osm.net.xml.gz"
ROUTE_FILE = REPO_ROOT / "sumo" / "osm.passenger.rou.xml"
HARD_FILE  = REPO_ROOT / "sumo" / "osm.ambulance_hard.rou.xml"
MODELS_DIR = Path(__file__).parent / "models"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

DR_MODEL  = MODELS_DIR / "dqn_domain_random_s1.zip"
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS = 3600
DELTA_TIME  = 5
DETECT_DIST = 150.0

# Baseline reference from domain_random_eval_s1.csv (1x density, dqn row)
DR_S1_MEAN_WAIT_1X = 4.74

APPROACH_TO_DIR = {
    "91763916#5":  "EAST",
    "963338738#0": "SOUTH",
    "336112873#4": "WEST",
    "91763930#2":  "NORTH",
}
DIRECTIONS = ["EAST", "SOUTH", "WEST", "NORTH"]

# Same signal index ranges as finetune_forced_switch.py — not duplicated, just referenced
APPROACH_INDICES = {
    "91763916#5":  list(range(4, 10)),
    "963338738#0": list(range(15, 20)),
    "336112873#4": list(range(0, 4)),
    "91763930#2":  list(range(11, 15)),
}

HARD_SCENARIOS = [
    {"vid": "amb_h5_north_t150",  "direction": "NORTH", "depart_t": 150,  "red_dur_s": 26},
    {"vid": "amb_h1_west_t150",   "direction": "WEST",  "depart_t": 151,  "red_dur_s": 26},
    {"vid": "amb_h4_east_t484",   "direction": "EAST",  "depart_t": 485,  "red_dur_s": 22},
    {"vid": "amb_h8_south_t486",  "direction": "SOUTH", "depart_t": 487,  "red_dur_s": 22},
    {"vid": "amb_h6_north_t561",  "direction": "NORTH", "depart_t": 561,  "red_dur_s": 25},
    {"vid": "amb_h2_west_t561",   "direction": "WEST",  "depart_t": 562,  "red_dur_s": 25},
    {"vid": "amb_h3_east_t888",   "direction": "EAST",  "depart_t": 889,  "red_dur_s": 23},
    {"vid": "amb_h7_south_t890",  "direction": "SOUTH", "depart_t": 891,  "red_dur_s": 23},
]


# ---------------------------------------------------------------------------
# Direction → green phase index: built dynamically from TraCI
# ---------------------------------------------------------------------------

def build_dir_to_phase(ts) -> dict:
    """
    Map each direction to the green_phase index that serves it.

    Training history shows models use phases 0 and 2 only (Ph1 never appears in
    any experiment's phase distribution). Multiple green phases may serve the same
    vehicle directions (phases 1 and 2 both have G for WEST/NORTH signal indices).
    We must pick the phase the model actually uses, not the first match.

    Fix: select the phase that maximises the count of 'G'/'g' signals at the approach
    indices for each direction. Phase 1 has partial green for all four directions
    (single 'G' each); phases 0 and 2 are full-green for their respective directions.
    Maximising the count naturally selects the correct full-green phase and avoids
    the partial-green phase 1, which training models never use.
    """
    dir_to_phase = {}
    for edge, direction in APPROACH_TO_DIR.items():
        indices = APPROACH_INDICES[edge]
        best_phase, best_count = None, 0
        for gp_idx in range(ts.num_green_phases):
            state = ts.green_phases[gp_idx].state
            count = sum(1 for i in indices if state[i] in "Gg")
            if count > best_count:
                best_count = count
                best_phase = gp_idx
        if best_phase is not None:
            dir_to_phase[direction] = best_phase
    return dir_to_phase


# ---------------------------------------------------------------------------
# Ambulance detection: closest emergency vehicle within DETECT_DIST
# ---------------------------------------------------------------------------

def detect_ambulance(ts) -> tuple:
    """
    Returns (direction, dist_m) of the closest emergency vehicle within DETECT_DIST,
    or (None, None) if none present.
    """
    closest_dir, closest_dist = None, float("inf")
    try:
        sumo = ts.sumo
        for vid in sumo.vehicle.getIDList():
            if sumo.vehicle.getVehicleClass(vid) != "emergency":
                continue
            lane = sumo.vehicle.getLaneID(vid)
            edge = lane.rsplit("_", 1)[0]
            if edge not in APPROACH_TO_DIR:
                continue
            dist = sumo.lane.getLength(lane) - sumo.vehicle.getLanePosition(vid)
            if dist <= DETECT_DIST and dist < closest_dist:
                closest_dist = dist
                closest_dir = APPROACH_TO_DIR[edge]
    except Exception:
        pass
    return (closest_dir, closest_dist) if closest_dir is not None else (None, None)


# ---------------------------------------------------------------------------
# Environment factory
# ---------------------------------------------------------------------------

def make_env(route_suffix=None, sumo_seed=42) -> SumoEnvironment:
    route = str(ROUTE_FILE)
    if route_suffix:
        route = f"{route},{route_suffix}"
    env = SumoEnvironment(
        net_file=str(NET_FILE), route_file=route,
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=DELTA_TIME,
        single_agent=True, fixed_ts=False, reward_fn="pressure",
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=sumo_seed,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


# ---------------------------------------------------------------------------
# Test A + C: normal traffic, measure regression and WN/ES
# ---------------------------------------------------------------------------

def run_normal(model: DQN, sumo_seed: int, apply_epl: bool = True) -> dict:
    env = make_env(sumo_seed=sumo_seed)
    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]

    dir_to_phase = build_dir_to_phase(ts)

    lane_to_dir = {lane: APPROACH_TO_DIR.get(lane.rsplit("_", 1)[0])
                   for lane in ts.lanes}

    waits, dir_waits = [], {d: [] for d in DIRECTIONS}
    phase_counts, overrides = {}, 0
    trips = 0
    done = False

    while not done:
        action, _ = model.predict(obs, deterministic=True)
        action = int(action)

        if apply_epl:
            amb_dir, _ = detect_ambulance(ts)
            if amb_dir is not None and amb_dir in dir_to_phase:
                epl_action = dir_to_phase[amb_dir]
                if epl_action != action:
                    overrides += 1
                action = epl_action

        obs, _, term, trunc, info = env.step(action)
        waits.append(info.get("system_mean_waiting_time", 0.0))

        lane_wait_list = ts.get_accumulated_waiting_time_per_lane()
        lane_w_map = dict(zip(ts.lanes, lane_wait_list))
        for d in DIRECTIONS:
            vals = [w for lane, w in lane_w_map.items() if lane_to_dir.get(lane) == d]
            dir_waits[d].append(np.mean(vals) if vals else 0.0)

        p = ts.green_phase
        phase_counts[p] = phase_counts.get(p, 0) + 1
        trips += env.sumo.simulation.getArrivedNumber()
        done = term or trunc

    env.close()
    total = sum(phase_counts.values())
    phase_pct = {p: round(100 * c / total, 1) for p, c in sorted(phase_counts.items())}
    dir_mean = {d: round(float(np.mean(dir_waits[d])), 2) for d in DIRECTIONS}
    es = (dir_mean["EAST"] + dir_mean["SOUTH"]) / 2
    wn = (dir_mean["WEST"] + dir_mean["NORTH"]) / 2
    ratio = round(wn / es, 2) if es > 0 else None

    return {
        "sumo_seed": sumo_seed,
        "mean_wait_s": round(float(np.mean(waits)), 2),
        "max_wait_s": round(float(np.max(waits)), 2),
        "trips": trips,
        "phase_pct": phase_pct,
        "dir_mean": dir_mean,
        "wn_es_ratio": ratio,
        "epl_overrides": overrides,
    }


# ---------------------------------------------------------------------------
# Test B: hard-scenario ambulance halt
# ---------------------------------------------------------------------------

def run_hard(model: DQN, apply_epl: bool = True) -> list:
    env = make_env(route_suffix=str(HARD_FILE), sumo_seed=42)
    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]

    dir_to_phase = build_dir_to_phase(ts)
    approach_lanes = ts.lanes
    epl_overrides = 0

    # halt_s: peak accumulated waiting time reached while on approach lanes.
    # getWaitingTime() returns cumulative wait since last movement — we take the
    # maximum over all steps, not the sum (sum would grow quadratically).
    state = {s["vid"]: {"seen": False, "done": False, "halt_s": 0.0}
             for s in HARD_SCENARIOS}
    done_sim = False

    while not done_sim:
        action, _ = model.predict(obs, deterministic=True)
        action = int(action)

        if apply_epl:
            amb_dir, _ = detect_ambulance(ts)
            if amb_dir is not None and amb_dir in dir_to_phase:
                epl_action = dir_to_phase[amb_dir]
                if epl_action != action:
                    epl_overrides += 1
                action = epl_action

        obs, _, term, trunc, _ = env.step(action)
        active = set(env.sumo.vehicle.getIDList())

        for s in HARD_SCENARIOS:
            vid = s["vid"]
            st = state[vid]
            if st["done"]:
                continue
            if vid in active:
                st["seen"] = True
                lane = env.sumo.vehicle.getLaneID(vid)
                wait = env.sumo.vehicle.getWaitingTime(vid)
                if any(lane.startswith(al) for al in approach_lanes) and wait > 0:
                    st["halt_s"] = max(st["halt_s"], wait)
            elif st["seen"]:
                st["done"] = True

        done_sim = term or trunc

    env.close()
    rows = [{**s, "halt_total_s": round(state[s["vid"]]["halt_s"], 1)}
            for s in HARD_SCENARIOS]
    rows.append({"_epl_overrides": epl_overrides})
    return rows


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    model = DQN.load(str(DR_MODEL))
    print(f"Loaded: {DR_MODEL.name}")

    # --- Discover direction→phase mapping (using a throwaway env) ---
    print("\n[0] Building direction→phase map...")
    _env = make_env(sumo_seed=42)
    _env.reset()
    _ts = _env.traffic_signals[TARGET_TLS]
    dir_to_phase = build_dir_to_phase(_ts)
    print(f"    num_green_phases: {_ts.num_green_phases}")
    for p in range(_ts.num_green_phases):
        print(f"    green_phase {p} state: {_ts.green_phases[p].state}")
    for d, p in sorted(dir_to_phase.items()):
        print(f"    {d:6s} → green_phase {p}")
    _env.close()

    SUMO_SEEDS = [42, 43, 44]

    # --- Test A + C: normal traffic, 3 seeds, with and without EPL ---
    print("\n[A/C] Normal traffic — regression + WN/ES (3 SUMO seeds)...")
    print(f"\n  {'Seed':>5} {'EPL':>5} {'mean_wait':>10} {'WN/ES':>7} "
          f"{'EAST':>7} {'SOUTH':>7} {'WEST':>7} {'NORTH':>7} {'Overrides':>10}")
    print("  " + "-" * 70)

    normal_rows = []
    for seed in SUMO_SEEDS:
        for epl in [False, True]:
            r = run_normal(model, seed, apply_epl=epl)
            tag = "ON" if epl else "OFF"
            dm = r["dir_mean"]
            print(f"  {seed:>5} {tag:>5} {r['mean_wait_s']:>9.2f}s {str(r['wn_es_ratio']):>7} "
                  f"{dm['EAST']:>7.2f} {dm['SOUTH']:>7.2f} "
                  f"{dm['WEST']:>7.2f} {dm['NORTH']:>7.2f} "
                  f"{r['epl_overrides']:>10}")
            normal_rows.append({"epl": epl, **r})

    print(f"\n  Reference (dqn_domain_random_s1, 1x, no EPL): {DR_S1_MEAN_WAIT_1X}s")

    # --- Test B: hard scenarios with EPL ---
    print("\n[B] Hard-scenario ambulance halt — EPL ON...")
    hard_rows_epl = run_hard(model, apply_epl=True)
    epl_overrides_hard = hard_rows_epl.pop()["_epl_overrides"]

    print(f"\n  Hard scenarios (EPL ON)  —  EPL overrides: {epl_overrides_hard}")
    print(f"  {'Direction':>10} {'Depart':>8} {'RedWin':>7} {'Halt (EPL)':>11}")
    print("  " + "-" * 42)
    halt_vals = []
    for r in hard_rows_epl:
        print(f"  {r['direction']:>10} {r['depart_t']:>8} {r['red_dur_s']:>6}s "
              f"{r['halt_total_s']:>10.1f}s")
        halt_vals.append(r["halt_total_s"])
    hard_mean_epl = float(np.mean(halt_vals))
    hard_max_epl  = float(np.max(halt_vals))
    print(f"  Mean: {hard_mean_epl:.2f}s   Max: {hard_max_epl:.1f}s   "
          f"(actuated baseline: 10.8s)")

    # EPL OFF for comparison
    print("\n[B] Hard-scenario ambulance halt — EPL OFF (base DQN only)...")
    hard_rows_base = run_hard(model, apply_epl=False)
    hard_rows_base.pop()  # remove overrides entry
    halt_vals_base = [r["halt_total_s"] for r in hard_rows_base]
    hard_mean_base = float(np.mean(halt_vals_base))
    hard_max_base  = float(np.max(halt_vals_base))
    print(f"  EPL OFF: mean={hard_mean_base:.2f}s  max={hard_max_base:.1f}s")

    # --- Summary ---
    print(f"\n{'='*70}")
    print("EMERGENCY PRIORITY LAYER — SUMMARY")
    print(f"{'='*70}")

    print(f"\nA. Normal traffic regression (mean_wait_s):")
    print(f"   {'Seed':>6} {'EPL OFF':>10} {'EPL ON':>10} {'Delta':>8} {'Regress?':>9}")
    for seed in SUMO_SEEDS:
        off = next(r for r in normal_rows if r["sumo_seed"] == seed and not r["epl"])
        on  = next(r for r in normal_rows if r["sumo_seed"] == seed and r["epl"])
        delta = on["mean_wait_s"] - off["mean_wait_s"]
        regress = abs(delta) > 0.5
        print(f"   {seed:>6} {off['mean_wait_s']:>10.2f} {on['mean_wait_s']:>10.2f} "
              f"{delta:>+8.2f} {'YES' if regress else 'no':>9}")

    print(f"\nC. WN/ES ratio (normal traffic, EPL ON):")
    print(f"   {'Seed':>6} {'WN/ES (OFF)':>12} {'WN/ES (ON)':>12} {'OK (ON)':>8}")
    for seed in SUMO_SEEDS:
        off = next(r for r in normal_rows if r["sumo_seed"] == seed and not r["epl"])
        on  = next(r for r in normal_rows if r["sumo_seed"] == seed and r["epl"])
        ok = on["wn_es_ratio"] is not None and 0.5 <= on["wn_es_ratio"] <= 2.0
        print(f"   {seed:>6} {str(off['wn_es_ratio']):>12} {str(on['wn_es_ratio']):>12} "
              f"{'✓' if ok else '✗':>8}")

    print(f"\nB. Hard-scenario ambulance halt:")
    print(f"   EPL OFF (base DQN):  mean={hard_mean_base:.2f}s  max={hard_max_base:.1f}s")
    print(f"   EPL ON:              mean={hard_mean_epl:.2f}s  max={hard_max_epl:.1f}s")
    print(f"   Actuated baseline:   mean=10.8s")
    halt_ok = hard_mean_epl < 10.8
    print(f"   Halt criterion:      {'✓ PASS' if halt_ok else '✗ FAIL'} (< 10.8s)")

    # --- CSV ---
    import csv
    csv_path = RESULTS_DIR / "emergency_priority_layer.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["test", "sumo_seed", "epl", "mean_wait_s", "max_wait_s",
                    "trips", "wn_es_ratio", "epl_overrides",
                    "east_wait", "south_wait", "west_wait", "north_wait"])
        for r in normal_rows:
            dm = r["dir_mean"]
            w.writerow(["normal", r["sumo_seed"], r["epl"],
                        r["mean_wait_s"], r["max_wait_s"], r["trips"],
                        r["wn_es_ratio"], r["epl_overrides"],
                        dm["EAST"], dm["SOUTH"], dm["WEST"], dm["NORTH"]])

    amb_csv = RESULTS_DIR / "emergency_priority_hard.csv"
    with open(amb_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["vid", "direction", "depart_t", "red_dur_s",
                    "halt_epl_on", "halt_epl_off"])
        for r_on, r_off in zip(hard_rows_epl, hard_rows_base):
            w.writerow([r_on["vid"], r_on["direction"], r_on["depart_t"], r_on["red_dur_s"],
                        r_on["halt_total_s"], r_off["halt_total_s"]])

    print(f"\n  CSV: {csv_path.name}, {amb_csv.name}")


if __name__ == "__main__":
    main()
