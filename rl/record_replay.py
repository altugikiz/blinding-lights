"""
Record simulation replay data for 2D visualization.

Outputs:
  rl/results/replay_normal.json     — 300s normal-traffic run, 1s snapshots
  rl/results/replay_ambulance.json  — ambulance scenario window (±60s around amb arrival)
  rl/results/replay_geometry.json   — static lane geometry for background rendering

Uses dqn_domain_random_s1.zip with raw TraCI (step-length=1s) so snapshots are
at exact 1s granularity without reimplementing sumo-rl's env wrapper.
"""

import os, sys, json
from pathlib import Path
import numpy as np

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci, sumolib
from stable_baselines3 import DQN

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
PASS_ROUTE  = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
RUSH2X_ROUTE = str(REPO_ROOT / "sumo" / "osm.passenger.rush2x.rou.xml")
AMB_ROUTE   = str(REPO_ROOT / "sumo" / "osm.ambulance_hard.rou.xml")
MODELS_DIR  = Path(__file__).parent / "models"
RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

MODEL_PATH = MODELS_DIR / "dqn_domain_random_s1.zip"
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"

# Lanes in the order sumo-rl sees them (getControlledLanes deduplicated)
CONTROLLED_LANES = [
    "336112873#4_0",
    "91763916#5_0", "91763916#5_1", "91763916#5_2",
    "963340892#11_0",
    "91763930#2_0",
    "963338738#0_0", "963338738#0_1",
    "963340891#3_0",
]
# SUMO phase indices for green / yellow phases
GREEN_SUMO_PHASES  = [0, 2, 4]
YELLOW_AFTER_GREEN = {0: 1, 2: 3, 4: 5}   # green → its following yellow
YELLOW_DURATION = 6   # seconds
MIN_GREEN       = 10  # seconds (matches training)
DELTA_TIME      = 5   # policy decision interval (seconds)

# Bounding box for snapshot: ~175 m around junction
JX, JY = 1113.98, 966.23
BBOX_HALF = 175.0


# ---------------------------------------------------------------------------
# DQN policy replication (raw TraCI, no sumo-rl wrapper)
# ---------------------------------------------------------------------------

class TLSController:
    """Minimal replica of sumo-rl's TrafficSignal phase management."""

    def __init__(self, lane_lengths: dict):
        self.lane_lengths = lane_lengths
        self.green_idx = 0          # index into GREEN_SUMO_PHASES (0,1,2)
        self.time_in_phase = 0      # seconds since last phase transition
        self.in_yellow = False
        self.yellow_target_idx = 0  # green_idx to switch to after yellow
        # Force initial phase
        traci.trafficlight.setPhase(TARGET_TLS, GREEN_SUMO_PHASES[self.green_idx])

    @property
    def current_sumo_phase(self) -> int:
        return traci.trafficlight.getPhase(TARGET_TLS)

    def build_obs(self) -> np.ndarray:
        phase_onehot  = [1 if i == self.green_idx else 0 for i in range(3)]
        # min_green flag: 1 when phase has been held long enough to switch
        min_green_flag = [0 if self.time_in_phase < MIN_GREEN + YELLOW_DURATION else 1]
        densities = [
            min(1.0, traci.lane.getLastStepVehicleNumber(l) /
                max(1, self.lane_lengths[l] / 7.5))
            for l in CONTROLLED_LANES
        ]
        queues = [
            min(1.0, traci.lane.getLastStepHaltingNumber(l) /
                max(1, self.lane_lengths[l] / 7.5))
            for l in CONTROLLED_LANES
        ]
        return np.array(phase_onehot + min_green_flag + densities + queues,
                        dtype=np.float32)

    def tick(self, model: DQN, sim_time: int):
        """Called every simulation second. Manages yellow transitions and policy calls."""
        self.time_in_phase += 1

        if self.in_yellow:
            if self.time_in_phase >= YELLOW_DURATION:
                # Transition complete → activate target green
                self.green_idx = self.yellow_target_idx
                traci.trafficlight.setPhase(TARGET_TLS, GREEN_SUMO_PHASES[self.green_idx])
                self.in_yellow = False
                self.time_in_phase = 0
            # else: stay in yellow, do nothing
            return

        # In green phase — policy fires every DELTA_TIME seconds
        if sim_time % DELTA_TIME == 0 and self.time_in_phase >= MIN_GREEN:
            obs = self.build_obs()
            action, _ = model.predict(obs, deterministic=True)
            target_idx = int(action)

            if target_idx != self.green_idx:
                # Start yellow transition
                yellow_phase = YELLOW_AFTER_GREEN[GREEN_SUMO_PHASES[self.green_idx]]
                traci.trafficlight.setPhase(TARGET_TLS, yellow_phase)
                self.in_yellow = True
                self.yellow_target_idx = target_idx
                self.time_in_phase = 0


# ---------------------------------------------------------------------------
# Snapshot capture
# ---------------------------------------------------------------------------

def snapshot(sim_time: int) -> dict:
    """Take a 1s snapshot: TLS state + vehicles within BBOX."""
    tls_state = traci.trafficlight.getRedYellowGreenState(TARGET_TLS)
    vehicles = []
    for vid in traci.vehicle.getIDList():
        x, y = traci.vehicle.getPosition(vid)
        if abs(x - JX) > BBOX_HALF or abs(y - JY) > BBOX_HALF:
            continue
        vtype  = traci.vehicle.getTypeID(vid)
        angle  = round(traci.vehicle.getAngle(vid), 1)
        vclass = "emergency" if vtype == "ambulance" else "normal"
        vehicles.append({
            "id":    vid,
            "x":     round(x, 1),
            "y":     round(y, 1),
            "angle": angle,
            "type":  vclass,
        })
    return {
        "simulation_time":    sim_time,
        "traffic_light_state": tls_state,
        "vehicles":           vehicles,
    }


# ---------------------------------------------------------------------------
# Run one scenario
# ---------------------------------------------------------------------------

def run_scenario(route_files: list[str], record_start: int, record_end: int,
                 sim_end: int, model: DQN, label: str) -> list[dict]:
    sumo_cmd = [
        "sumo",
        "--net-file",    NET_FILE,
        "--route-files", ",".join(route_files),
        "--no-warnings", "--no-step-log",
        "--step-length", "1",
        "--begin", "0", "--end", str(sim_end),
        "--time-to-teleport", "-1",
    ]
    traci.start(sumo_cmd)

    # Build lane lengths once
    lane_lengths = {l: traci.lane.getLength(l) for l in CONTROLLED_LANES}
    controller   = TLSController(lane_lengths)

    frames = []
    t = 0
    while t < sim_end:
        traci.simulationStep()
        t += 1
        controller.tick(model, t)

        if record_start <= t <= record_end:
            frames.append(snapshot(t))

    traci.close()
    n_amb = sum(1 for f in frames for v in f["vehicles"] if v["type"] == "emergency")
    print(f"  [{label}] {len(frames)} frames  |  "
          f"t={record_start}–{record_end}s  |  "
          f"emergency vehicle appearances: {n_amb}")
    return frames


# ---------------------------------------------------------------------------
# Geometry extraction
# ---------------------------------------------------------------------------

def extract_geometry() -> dict:
    net = sumolib.net.readNet(NET_FILE, withPrograms=True, withInternal=True)

    APPROACH_EDGES  = ["91763916#5", "963338738#0", "336112873#4", "91763930#2",
                       "963340891#3", "963340892#11"]
    DEPARTURE_EDGES = ["91763916#7", "963338738#3", "336112873#8", "91763930#6",
                       "963340891#6", "963340892#14"]

    def edge_geom(edge_id: str, role: str) -> dict | None:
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

    # --- link_lane_map: state-string index → fromLane ID ---
    tls = net.getTLS(TARGET_TLS)
    connections = tls.getConnections()  # (fromLane, toLane, linkIndex)
    link_lane_map = [
        {"link_index": int(linkIndex), "from_lane": fromLane.getID(),
         "to_lane": toLane.getID()}
        for fromLane, toLane, linkIndex in sorted(connections, key=lambda c: c[2])
    ]

    # --- stop_line_positions: last shape point (junction-facing end) per controlled lane ---
    stop_line_positions = {}
    for lid in CONTROLLED_LANES:
        lane = net.getLane(lid)
        last_pt = lane.getShape()[-1]
        stop_line_positions[lid] = [round(last_pt[0], 1), round(last_pt[1], 1)]

    return {
        "junction_id": TARGET_TLS,
        "junction_x":  round(JX, 2),
        "junction_y":  round(JY, 2),
        "bbox_half":   BBOX_HALF,
        "edges":       edges,
        "tls_phases": [
            {"sumo_phase": 0, "state": "rrrrGGGGggrrrrrGGGggr", "role": "green"},
            {"sumo_phase": 1, "state": "rrrrGyyyyyrrrrrGyyyyr", "role": "yellow"},
            {"sumo_phase": 2, "state": "GrrgGrrrrrGGrrgGrrrrG", "role": "green"},
            {"sumo_phase": 3, "state": "GrrgyrrrrryGrrgyrrrry", "role": "yellow"},
            {"sumo_phase": 4, "state": "GGggrrrrrrrGGggrrrrrr", "role": "green"},
            {"sumo_phase": 5, "state": "yyyyrrrrrrryyyyrrrrrr", "role": "yellow"},
        ],
        "controlled_lanes":    CONTROLLED_LANES,
        "link_lane_map":       link_lane_map,
        "stop_line_positions": stop_line_positions,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    model = DQN.load(str(MODEL_PATH))
    print(f"Model loaded: {MODEL_PATH.name}")

    # --- Geometry ---
    print("\n[1] Extracting geometry...")
    geom = extract_geometry()
    geom_path = RESULTS_DIR / "replay_geometry.json"
    with open(geom_path, "w") as f:
        json.dump(geom, f, indent=2)
    print(f"    Saved: {geom_path.name}  ({geom_path.stat().st_size // 1024} KB)")

    # --- Normal traffic: first 300 s ---
    print("\n[2] Recording normal traffic (t=0–300s)...")
    normal_frames = run_scenario(
        route_files  = [PASS_ROUTE],
        record_start = 1, record_end = 300,
        sim_end      = 301,
        model        = model,
        label        = "normal",
    )
    normal_path = RESULTS_DIR / "replay_normal.json"
    with open(normal_path, "w") as f:
        json.dump({"meta": {"route": "osm.passenger.rou.xml",
                            "model": MODEL_PATH.name,
                            "record_start": 1, "record_end": 300,
                            "snapshot_interval_s": 1},
                   "frames": normal_frames}, f, separators=(",", ":"))
    print(f"    Saved: {normal_path.name}  ({normal_path.stat().st_size // 1024} KB)")

    # --- Ambulance scenario: amb_h4_east_t484 departs at t=485 ---
    # Record t=425..545 (60s before → 60s after departure)
    AMB_DEPART  = 485
    WINDOW_PRE  = 60
    WINDOW_POST = 60
    rec_start   = AMB_DEPART - WINDOW_PRE
    rec_end     = AMB_DEPART + WINDOW_POST
    sim_end_amb = rec_end + 5   # small buffer

    print(f"\n[3] Recording ambulance scenario (t={rec_start}–{rec_end}s, "
          f"amb departs t={AMB_DEPART})...")
    amb_frames = run_scenario(
        route_files  = [PASS_ROUTE, AMB_ROUTE],
        record_start = rec_start, record_end = rec_end,
        sim_end      = sim_end_amb,
        model        = model,
        label        = "ambulance",
    )
    amb_path = RESULTS_DIR / "replay_ambulance.json"
    with open(amb_path, "w") as f:
        json.dump({"meta": {"route_passenger": "osm.passenger.rou.xml",
                            "route_ambulance": "osm.ambulance_hard.rou.xml",
                            "model": MODEL_PATH.name,
                            "ambulance_id": "amb_h4_east_t484",
                            "ambulance_depart_s": AMB_DEPART,
                            "record_start": rec_start, "record_end": rec_end,
                            "snapshot_interval_s": 1},
                   "frames": amb_frames}, f, separators=(",", ":"))
    print(f"    Saved: {amb_path.name}  ({amb_path.stat().st_size // 1024} KB)")

    # --- Rush-hour (2x density), no ambulance: first 300 s ---
    print("\n[4] Recording rush-hour traffic 2x (t=0–300s)...")
    rush_frames = run_scenario(
        route_files  = [RUSH2X_ROUTE],
        record_start = 1, record_end = 300,
        sim_end      = 301,
        model        = model,
        label        = "rush",
    )
    rush_path = RESULTS_DIR / "replay_rush.json"
    with open(rush_path, "w") as f:
        json.dump({"meta": {"route": "osm.passenger.rush2x.rou.xml",
                            "model": MODEL_PATH.name,
                            "record_start": 1, "record_end": 300,
                            "snapshot_interval_s": 1},
                   "frames": rush_frames}, f, separators=(",", ":"))
    print(f"    Saved: {rush_path.name}  ({rush_path.stat().st_size // 1024} KB)")

    # --- Rush-hour (2x density) + ambulance: wider window ---
    RUSH_AMB_DEPART  = 485          # same amb_h4_east_t484 depart time
    RUSH_WINDOW_PRE  = 90
    RUSH_WINDOW_POST = 90
    rush_rec_start   = RUSH_AMB_DEPART - RUSH_WINDOW_PRE
    rush_rec_end     = RUSH_AMB_DEPART + RUSH_WINDOW_POST
    rush_sim_end     = rush_rec_end + 5

    print(f"\n[5] Recording rush-hour 2x + ambulance "
          f"(t={rush_rec_start}–{rush_rec_end}s, amb departs t={RUSH_AMB_DEPART})...")
    rush_amb_frames = run_scenario(
        route_files  = [RUSH2X_ROUTE, AMB_ROUTE],
        record_start = rush_rec_start, record_end = rush_rec_end,
        sim_end      = rush_sim_end,
        model        = model,
        label        = "rush_ambulance",
    )
    rush_amb_path = RESULTS_DIR / "replay_rush_ambulance.json"
    with open(rush_amb_path, "w") as f:
        json.dump({"meta": {"route_passenger": "osm.passenger.rush2x.rou.xml",
                            "route_ambulance": "osm.ambulance_hard.rou.xml",
                            "model": MODEL_PATH.name,
                            "ambulance_id": "amb_h4_east_t484",
                            "ambulance_depart_s": RUSH_AMB_DEPART,
                            "record_start": rush_rec_start,
                            "record_end": rush_rec_end,
                            "snapshot_interval_s": 1},
                   "frames": rush_amb_frames}, f, separators=(",", ":"))
    print(f"    Saved: {rush_amb_path.name}  ({rush_amb_path.stat().st_size // 1024} KB)")

    # --- Summary ---
    all_outputs = [geom_path, normal_path, amb_path, rush_path, rush_amb_path]
    print("\n" + "="*60)
    print("OUTPUT SUMMARY")
    print("="*60)
    for p in all_outputs:
        size_kb = p.stat().st_size / 1024
        print(f"  {p.name:<36}  {size_kb:7.1f} KB")

    # Per-scenario vehicle density comparison
    print("\n--- Average vehicles per frame (within BBOX) ---")
    for label, frames in [("normal (1x)", normal_frames),
                           ("rush (2x)",   rush_frames),
                           ("amb normal",  amb_frames),
                           ("amb rush",    rush_amb_frames)]:
        avg = sum(len(fr["vehicles"]) for fr in frames) / max(1, len(frames))
        n_amb = sum(1 for fr in frames for v in fr["vehicles"] if v["type"] == "emergency")
        print(f"  {label:<16}  avg_veh={avg:5.1f}  emergency_appearances={n_amb}")

    # First ambulance appearance in rush scenario
    print("\n--- rush_ambulance: first frames with emergency vehicle ---")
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
