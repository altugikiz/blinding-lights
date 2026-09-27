"""
Record a replay of the target junction for the Unity visualisation.

Unlike rl/record_replay.py, this recorder does NOT re-implement the signal
controller: it hooks into sumo-rl's own SumoEnvironment._sumo_step(), so every
recorded second comes from exactly the environment used in training/evaluation
(same yellow_time, min_green, delta_time, green-phase list).

Output JSON:
  meta          scenario, model, seed, controller settings
  phases        signal states the controller can produce (index, state, kind)
  vehicle_types vehicle id -> vClass
  frame_columns column names of each vehicle row in frames[].veh
  frames        one per simulated second: t, tls state string, vehicles near junction
  decisions     one per agent step (dqn only): Q-values, action, phase before/after, outcome

Usage (from blinding-lights/, venv active):
    python rl/unity_export/record_replay.py --scenario normal --out ../blinding-lights-unity/Assets/Replays/normal_dqn.json
    python rl/unity_export/record_replay.py --scenario normal --controller actuated --out .../normal_actuated.json
"""

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from stable_baselines3 import DQN

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dqn_shared import MODELS_DIR, REPO_ROOT, TARGET_TLS, make_env  # noqa: E402

SUMO_DIR = REPO_ROOT / "sumo"
SCENARIOS = {
    "normal":           ["osm.passenger.rou.xml"],
    "rush":             ["osm.passenger.rush2x.rou.xml"],
    "ambulance":        ["osm.passenger.rou.xml", "osm.ambulance_hard.rou.xml"],
    "rush_ambulance":   ["osm.passenger.rush2x.rou.xml", "osm.ambulance_hard.rou.xml"],
}
DEFAULT_MODEL = "dqn_domain_random_s1.zip"
DEFAULT_RADIUS_M = 250.0
DEFAULT_SEED = 42
FRAME_COLUMNS = ["id", "lane", "pos", "speed", "x", "y", "angle"]
DECIMALS = 2


# ---------------------------------------------------------------------------
# Decision classification
# ---------------------------------------------------------------------------
def classify_decision(requested: int, phase_before: int, phase_after: int) -> str:
    """
    What did sumo-rl do with the agent's request?

    requested    : green phase the agent asked for (0, 1 or 2)
    phase_before : green phase active before env.step()
    phase_after  : green phase active after env.step()

    Returns one of:
      "keep"    - agent asked for the phase that was already green
      "switch"  - agent asked for a different phase and sumo-rl started the change
      "ignored" - agent asked for a different phase but sumo-rl refused (min_green lock)
    """

    if requested == phase_before:
        return "keep"
    elif requested == phase_after:
        return "switch"
    else:
        return "ignored"


# ---------------------------------------------------------------------------
# Frame capture
# ---------------------------------------------------------------------------
class FrameRecorder:
    """Collects one snapshot per simulated second of vehicles near the junction."""

    def __init__(self, center: tuple[float, float], radius: float):
        self._cx, self._cy = center
        self._radius = radius
        self.frames: list[dict] = []
        self.vehicle_types: dict[str, str] = {}

    def capture(self, sumo) -> None:
        rows = []
        for vid in sumo.vehicle.getIDList():
            x, y = sumo.vehicle.getPosition(vid)
            if math.hypot(x - self._cx, y - self._cy) > self._radius:
                continue
            if vid not in self.vehicle_types:
                self.vehicle_types[vid] = sumo.vehicle.getVehicleClass(vid)
            rows.append([
                vid,
                sumo.vehicle.getLaneID(vid),
                round(sumo.vehicle.getLanePosition(vid), DECIMALS),
                round(sumo.vehicle.getSpeed(vid), DECIMALS),
                round(x, DECIMALS),
                round(y, DECIMALS),
                round(sumo.vehicle.getAngle(vid), 1),
            ])
        self.frames.append({
            "t": round(sumo.simulation.getTime(), DECIMALS),
            "tls": sumo.trafficlight.getRedYellowGreenState(TARGET_TLS),
            "veh": rows,
        })


def hook_frame_capture(env, recorder: FrameRecorder) -> None:
    """Wrap sumo-rl's single simulation-step function so every second is captured."""
    original_step = env._sumo_step

    def step_and_capture():
        original_step()
        recorder.capture(env.sumo)

    env._sumo_step = step_and_capture


# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------
def build_env(scenario: str, controller: str, seed: int, duration: int):
    env = make_env(fixed_ts=(controller == "actuated"))
    env._route = ",".join(str(SUMO_DIR / f) for f in SCENARIOS[scenario])
    env.sumo_seed = seed
    env.sim_max_time = env.begin_time + duration
    env.additional_sumo_cmd = "--no-step-log"
    return env


def phase_table(env, controller: str) -> list[dict]:
    ts = env.traffic_signals[TARGET_TLS]
    if controller == "dqn":
        n_green = ts.num_green_phases
        return [{"index": i, "state": p.state, "kind": "green" if i < n_green else "yellow"}
                for i, p in enumerate(ts.all_phases)]
    logic = env.sumo.trafficlight.getAllProgramLogics(TARGET_TLS)[0]
    return [{"index": i, "state": p.state, "kind": "yellow" if "y" in p.state else "green"}
            for i, p in enumerate(logic.phases)]


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
def run(scenario: str, controller: str, model_name: str, seed: int,
        duration: int, radius: float) -> dict:
    env = build_env(scenario, controller, seed, duration)
    model = DQN.load(str(MODELS_DIR / model_name)) if controller == "dqn" else None

    obs, _ = env.reset()
    ts = env.traffic_signals[TARGET_TLS]
    center = env.sumo.junction.getPosition(TARGET_TLS)
    recorder = FrameRecorder(center, radius)
    hook_frame_capture(env, recorder)

    decisions = []
    done = False
    while not done:
        if controller == "dqn":
            t = env.sim_step
            phase_before = ts.green_phase
            since_change = ts.time_since_last_phase_change
            with torch.no_grad():
                q = model.q_net(torch.as_tensor(obs).unsqueeze(0)).numpy()[0]
            action = int(np.argmax(q))
            obs, reward, term, trunc, _ = env.step(action)  # pyright: ignore[reportAssignmentType]
            decisions.append({
                "t": t,
                "q": [round(float(v), 3) for v in q],
                "action": action,
                "phase_before": phase_before,
                "phase_after": ts.green_phase,
                "since_change": since_change,
                "outcome": classify_decision(action, phase_before, ts.green_phase),
                "reward": round(float(reward), 3),
            })
        else:
            obs, _, term, trunc, _ = env.step(None)  # pyright: ignore[reportAssignmentType]
        done = term or trunc

    phases = phase_table(env, controller)
    env.close()

    return {
        "meta": {
            "scenario": scenario,
            "route_files": SCENARIOS[scenario],
            "controller": controller,
            "model": model_name if controller == "dqn" else None,
            "sumo_seed": seed,
            "duration_s": duration,
            "radius_m": radius,
            "tls_id": TARGET_TLS,
            "delta_time": env.delta_time,
            "yellow_time": env.yellow_time,
            "min_green": env.min_green,
        },
        "phases": phases,
        "vehicle_types": recorder.vehicle_types,
        "frame_columns": FRAME_COLUMNS,
        "frames": recorder.frames,
        "decisions": decisions,
    }


# ---------------------------------------------------------------------------
# Validation: does the recording match what sumo-rl can produce?
# ---------------------------------------------------------------------------
def validate(data: dict) -> bool:
    known = {p["state"]: p for p in data["phases"]}
    states = Counter(f["tls"] for f in data["frames"])
    unknown = {s: n for s, n in states.items() if s not in known}

    print(f"\nframes: {len(data['frames'])} | vehicles seen: {len(data['vehicle_types'])} | "
          f"decisions: {len(data['decisions'])}")
    print("time share per signal state:")
    for p in data["phases"]:
        n = states.get(p["state"], 0)
        print(f"  [{p['index']}] {p['kind']:<6} {p['state']}  {n:5d} s  "
              f"{100 * n / len(data['frames']):5.1f}%")
    if data["decisions"]:
        outcomes = Counter(d["outcome"] for d in data["decisions"])
        actions = Counter(d["action"] for d in data["decisions"])
        print("decision outcomes:", dict(outcomes))
        print("requested phases :", {f"F{k}": v for k, v in sorted(actions.items())})

    if unknown:
        print(f"FAIL  {sum(unknown.values())} frames with states the controller cannot produce:")
        for s, n in unknown.items():
            print(f"      {s}  x{n}")
        return False
    print("OK    every recorded signal state belongs to the controller's phase table")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--scenario", choices=SCENARIOS, default="normal")
    parser.add_argument("--controller", choices=["dqn", "actuated"], default="dqn")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="file name in rl/models/")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--duration", type=int, default=3600, help="simulated seconds")
    parser.add_argument("--radius", type=float, default=DEFAULT_RADIUS_M)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    data = run(args.scenario, args.controller, args.model, args.seed,
               args.duration, args.radius)
    ok = validate(data)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, separators=(",", ":")))
    print(f"wrote {args.out.stat().st_size / 1024 / 1024:.1f} MB -> {args.out}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
