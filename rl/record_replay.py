"""
Record simulation replay data for 2D visualization.

Uses the SAME SumoEnvironment path as eval scripts (fixed_ts=False,
sumo-rl installs the custom 9-phase 'online' program via setProgramLogic).
Frames are captured by monkeypatching env._sumo_step so that every
simulation second (not every 5-second env.step) produces a snapshot.
TLS integrity checks are run after each scenario and raise on any violation.

Outputs:
  rl/results/replay_normal.json          — 300s normal-traffic run
  rl/results/replay_ambulance.json       — ambulance window ±60s
  rl/results/replay_rush.json            — 300s rush-hour 2x
  rl/results/replay_rush_ambulance.json  — rush + ambulance window ±90s
  rl/results/replay_geometry.json        — static lane geometry
"""

import os, sys, json, types
from pathlib import Path
import numpy as np

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import sumolib
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT    = Path(__file__).parent.parent
NET_FILE     = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
PASS_ROUTE   = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
RUSH2X_ROUTE = str(REPO_ROOT / "sumo" / "osm.passenger.rush2x.rou.xml")
AMB_ROUTE    = str(REPO_ROOT / "sumo" / "osm.ambulance_hard.rou.xml")
MODELS_DIR   = Path(__file__).parent / "models"
RESULTS_DIR  = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

MODEL_PATH = MODELS_DIR / "dqn_domain_random_s1.zip"
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"

CONTROLLED_LANES = [
    "336112873#4_0",
    "91763916#5_0", "91763916#5_1", "91763916#5_2",
    "963340892#11_0",
    "91763930#2_0",
    "963338738#0_0", "963338738#0_1",
    "963340891#3_0",
]

JX, JY   = 1113.98, 966.23
BBOX_HALF = 175.0


# ---------------------------------------------------------------------------
# Environment factory  (identical args to eval scripts)
# ---------------------------------------------------------------------------

def _build_env(route_files: list, num_seconds: int) -> SumoEnvironment:
    env = SumoEnvironment(
        net_file=NET_FILE,
        route_file=",".join(route_files),
        use_gui=False, num_seconds=num_seconds, delta_time=5,
        single_agent=True, fixed_ts=False, reward_fn="pressure",
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=42,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


# ---------------------------------------------------------------------------
# Per-second snapshot
# ---------------------------------------------------------------------------

def _snapshot(sumo, sim_time: int) -> dict:
    tls_state = sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
    vehicles = []
    for vid in sumo.vehicle.getIDList():
        x, y = sumo.vehicle.getPosition(vid)
        if abs(x - JX) > BBOX_HALF or abs(y - JY) > BBOX_HALF:
            continue
        vtype  = sumo.vehicle.getTypeID(vid)
        angle  = round(sumo.vehicle.getAngle(vid), 1)
        vclass = "emergency" if vtype == "ambulance" else "normal"
        vehicles.append({"id": vid, "x": round(x, 1), "y": round(y, 1),
                         "angle": angle, "type": vclass})
    return {"simulation_time": sim_time, "traffic_light_state": tls_state,
            "vehicles": vehicles}


# ---------------------------------------------------------------------------
# Run one scenario
# ---------------------------------------------------------------------------

def run_scenario(route_files: list, record_start: int, record_end: int,
                 sim_end: int, model: DQN, label: str):
    """Returns (frames, meta_dict).  Raises RuntimeError on TLS violation."""
    frames = []
    env = _build_env(route_files, num_seconds=sim_end)

    original_sumo_step = env._sumo_step.__func__

    def patched_sumo_step(self):
        original_sumo_step(self)
        t = int(self.sumo.simulation.getTime())
        if record_start <= t <= record_end:
            frames.append(_snapshot(self.sumo, t))

    env._sumo_step = types.MethodType(patched_sumo_step, env)

    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]
    prog_id = env.sumo.trafficlight.getProgram(TARGET_TLS)
    # Copy while env is still open
    all_phases = list(ts.all_phases)
    min_green  = ts.min_green
    yellow_time = ts.yellow_time

    done = False
    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, _, term, trunc, _ = env.step(int(action))
        done = term or trunc

    env.close()

    meta = {
        "yellow_time":  yellow_time,
        "min_green":    min_green,
        "delta_time":   5,
        "program_id":   prog_id,
        "record_start": record_start,
        "record_end":   record_end,
        "snapshot_interval_s": 1,
    }

    # ---- TLS integrity checks ----
    known_states = {ph.state for ph in all_phases}
    viol_a = []   # (a) G/g→r without yellow
    viol_b = []   # (b) green duration < min_green
    viol_c = []   # (c) y on previously-red link
    viol_d = []   # (d) state string not in custom program

    green_starts: dict[int, int] = {}  # link pos → first green second

    for i, fr in enumerate(frames):
        s = fr["traffic_light_state"]
        t = fr["simulation_time"]

        if s not in known_states:
            viol_d.append(t)

        if i > 0:
            s_prev = frames[i - 1]["traffic_light_state"]
            t_prev = frames[i - 1]["simulation_time"]
            if t - t_prev == 1:
                for pos, (cp, pp) in enumerate(zip(s, s_prev)):
                    if pp in "Gg" and cp == "r":
                        viol_a.append((t, pos))
                    if pp == "r" and cp in "yY":
                        viol_c.append((t, pos))

        for pos, c in enumerate(s):
            if c in "Gg":
                green_starts.setdefault(pos, t)
            elif pos in green_starts:
                dur = t - green_starts.pop(pos)
                if dur < min_green:
                    viol_b.append((t, pos, dur))

    violations = {
        "a_Gr_without_y":  viol_a,
        "b_green_lt_min":  viol_b,
        "c_y_on_red":      viol_c,
        "d_unknown_state": viol_d,
    }
    status = "PASS" if not any(violations.values()) else "FAIL"
    n_amb = sum(1 for fr in frames for v in fr["vehicles"] if v["type"] == "emergency")
    print(f"  [{label}] {len(frames)} frames | t={record_start}–{record_end}s | "
          f"emergency={n_amb} | program='{prog_id}' | checks={status}")

    if any(violations.values()):
        for k, vs in violations.items():
            if vs:
                print(f"    !! {k}: {len(vs)} violations  first={vs[0]}")
        raise RuntimeError(f"[{label}] TLS integrity check FAILED — recorder bug present")

    return frames, meta


# ---------------------------------------------------------------------------
# TLS phase extraction (for geometry — captures sumo-rl's custom program)
# ---------------------------------------------------------------------------

def _get_tls_phases() -> list:
    env = _build_env([PASS_ROUTE], num_seconds=60)
    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]
    phases = []
    for i, ph in enumerate(ts.all_phases):
        state_lower = ph.state.lower()
        if "y" in state_lower:
            role = "yellow"
        elif set(state_lower) <= {"r"}:
            role = "allred"
        else:
            role = "green"
        phases.append({"phase_idx": i, "state": ph.state, "role": role})
    env.close()
    return phases


# ---------------------------------------------------------------------------
# Geometry extraction
# ---------------------------------------------------------------------------

def extract_geometry() -> dict:
    net = sumolib.net.readNet(NET_FILE, withPrograms=True, withInternal=True)

    APPROACH_EDGES  = ["91763916#5", "963338738#0", "336112873#4", "91763930#2",
                       "963340891#3", "963340892#11"]
    DEPARTURE_EDGES = ["91763916#7", "963338738#3", "336112873#8", "91763930#6",
                       "963340891#6", "963340892#14"]

    def edge_geom(edge_id: str, role: str):
        try:
            e = net.getEdge(edge_id)
        except Exception:
            return None
        lanes_out = []
        for lane in e.getLanes():
            shape = [[round(x, 1), round(y, 1)] for x, y in lane.getShape()]
            lanes_out.append({"lane_id": lane.getID(), "shape": shape})
        return {"edge_id": edge_id, "role": role, "lanes": lanes_out}

    edges = []
    for eid in APPROACH_EDGES:
        g = edge_geom(eid, "approach")
        if g:
            edges.append(g)
    for eid in DEPARTURE_EDGES:
        g = edge_geom(eid, "departure")
        if g:
            edges.append(g)

    tls = net.getTLS(TARGET_TLS)
    connections = tls.getConnections()
    link_lane_map = [
        {"link_index": int(li), "from_lane": fl.getID(), "to_lane": tl.getID()}
        for fl, tl, li in sorted(connections, key=lambda c: c[2])
    ]

    stop_line_positions = {}
    for lid in CONTROLLED_LANES:
        lane = net.getLane(lid)
        last_pt = lane.getShape()[-1]
        stop_line_positions[lid] = [round(last_pt[0], 1), round(last_pt[1], 1)]

    print("  Extracting sumo-rl TLS phases (short env run)...")
    tls_phases = _get_tls_phases()

    return {
        "junction_id":        TARGET_TLS,
        "junction_x":         round(JX, 2),
        "junction_y":         round(JY, 2),
        "bbox_half":          BBOX_HALF,
        "edges":              edges,
        "tls_phases":         tls_phases,
        "controlled_lanes":   CONTROLLED_LANES,
        "link_lane_map":      link_lane_map,
        "stop_line_positions": stop_line_positions,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    model = DQN.load(str(MODEL_PATH))
    print(f"Model loaded: {MODEL_PATH.name}")

    # --- Geometry (also refreshes tls_phases to sumo-rl's custom program) ---
    print("\n[1] Extracting geometry...")
    geom = extract_geometry()
    geom_path = RESULTS_DIR / "replay_geometry.json"
    with open(geom_path, "w") as f:
        json.dump(geom, f, indent=2)
    print(f"    Saved: {geom_path.name}  ({geom_path.stat().st_size // 1024} KB)")

    # --- Normal traffic: first 300 s ---
    print("\n[2] Recording normal traffic (t=0–300s)...")
    normal_frames, normal_meta = run_scenario(
        route_files=[PASS_ROUTE],
        record_start=1, record_end=300, sim_end=305,
        model=model, label="normal",
    )
    normal_meta.update({"route": "osm.passenger.rou.xml", "model": MODEL_PATH.name})
    normal_path = RESULTS_DIR / "replay_normal.json"
    with open(normal_path, "w") as f:
        json.dump({"meta": normal_meta, "frames": normal_frames}, f, separators=(",", ":"))
    print(f"    Saved: {normal_path.name}  ({normal_path.stat().st_size // 1024} KB)")

    # --- Ambulance scenario: amb_h4_east_t484 departs at t=485 ---
    AMB_DEPART  = 485
    rec_start   = AMB_DEPART - 60
    rec_end     = AMB_DEPART + 60
    sim_end_amb = rec_end + 10

    print(f"\n[3] Recording ambulance (t={rec_start}–{rec_end}s, amb departs t={AMB_DEPART})...")
    amb_frames, amb_meta = run_scenario(
        route_files=[PASS_ROUTE, AMB_ROUTE],
        record_start=rec_start, record_end=rec_end, sim_end=sim_end_amb,
        model=model, label="ambulance",
    )
    amb_meta.update({"route_passenger": "osm.passenger.rou.xml",
                     "route_ambulance": "osm.ambulance_hard.rou.xml",
                     "model": MODEL_PATH.name,
                     "ambulance_id": "amb_h4_east_t484",
                     "ambulance_depart_s": AMB_DEPART})
    amb_path = RESULTS_DIR / "replay_ambulance.json"
    with open(amb_path, "w") as f:
        json.dump({"meta": amb_meta, "frames": amb_frames}, f, separators=(",", ":"))
    print(f"    Saved: {amb_path.name}  ({amb_path.stat().st_size // 1024} KB)")

    # --- Rush-hour 2x, no ambulance: first 300 s ---
    print("\n[4] Recording rush-hour 2x (t=0–300s)...")
    rush_frames, rush_meta = run_scenario(
        route_files=[RUSH2X_ROUTE],
        record_start=1, record_end=300, sim_end=305,
        model=model, label="rush",
    )
    rush_meta.update({"route": "osm.passenger.rush2x.rou.xml", "model": MODEL_PATH.name})
    rush_path = RESULTS_DIR / "replay_rush.json"
    with open(rush_path, "w") as f:
        json.dump({"meta": rush_meta, "frames": rush_frames}, f, separators=(",", ":"))
    print(f"    Saved: {rush_path.name}  ({rush_path.stat().st_size // 1024} KB)")

    # --- Rush-hour 2x + ambulance: ±90 s window ---
    RUSH_AMB_DEPART = 485
    rush_rec_start  = RUSH_AMB_DEPART - 90
    rush_rec_end    = RUSH_AMB_DEPART + 90
    rush_sim_end    = rush_rec_end + 10

    print(f"\n[5] Recording rush 2x + ambulance "
          f"(t={rush_rec_start}–{rush_rec_end}s, amb departs t={RUSH_AMB_DEPART})...")
    rush_amb_frames, rush_amb_meta = run_scenario(
        route_files=[RUSH2X_ROUTE, AMB_ROUTE],
        record_start=rush_rec_start, record_end=rush_rec_end, sim_end=rush_sim_end,
        model=model, label="rush_ambulance",
    )
    rush_amb_meta.update({"route_passenger": "osm.passenger.rush2x.rou.xml",
                          "route_ambulance": "osm.ambulance_hard.rou.xml",
                          "model": MODEL_PATH.name,
                          "ambulance_id": "amb_h4_east_t484",
                          "ambulance_depart_s": RUSH_AMB_DEPART})
    rush_amb_path = RESULTS_DIR / "replay_rush_ambulance.json"
    with open(rush_amb_path, "w") as f:
        json.dump({"meta": rush_amb_meta, "frames": rush_amb_frames}, f, separators=(",", ":"))
    print(f"    Saved: {rush_amb_path.name}  ({rush_amb_path.stat().st_size // 1024} KB)")

    # --- Summary ---
    all_outputs = [geom_path, normal_path, amb_path, rush_path, rush_amb_path]
    print("\n" + "=" * 62)
    print("OUTPUT SUMMARY")
    print("=" * 62)
    for p in all_outputs:
        print(f"  {p.name:<40}  {p.stat().st_size / 1024:7.1f} KB")

    print("\n--- Average vehicles per frame (within BBOX) ---")
    for lbl, frames in [("normal (1x)",   normal_frames),
                        ("rush (2x)",     rush_frames),
                        ("amb normal",    amb_frames),
                        ("amb rush",      rush_amb_frames)]:
        avg   = sum(len(fr["vehicles"]) for fr in frames) / max(1, len(frames))
        n_amb = sum(1 for fr in frames for v in fr["vehicles"] if v["type"] == "emergency")
        print(f"  {lbl:<16}  avg_veh={avg:5.1f}  emergency_appearances={n_amb}")

    print("\n--- rush_ambulance: first 3 frames with emergency vehicle ---")
    shown = 0
    for fr in rush_amb_frames:
        emvs = [v for v in fr["vehicles"] if v["type"] == "emergency"]
        if emvs:
            print(f"  t={fr['simulation_time']}  tls={fr['traffic_light_state'][:10]}…  "
                  f"emergency: {emvs[0]}")
            shown += 1
            if shown >= 3:
                break


if __name__ == "__main__":
    main()
