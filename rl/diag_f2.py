"""
diag_f2.py — F2 per-seed 3x diagnosis.

Tasks:
  1. Per-seed E3 delay + arrived/stuck counts from existing e_results.csv.
     How many seeds gridlock (arrived < mean − 1 std)?
  2. Phase split per seed: share of time in each green phase for DQN(y3) and
     act(y3+skip) at 3x density.  Requires running short diagnostic simulations.
  3. Shared-lane blocking test: at baha_north, baha_south, meltem_west_L1 — what
     fraction of green-phase time is the head vehicle a left-/U-turn (or yielding-left)
     vehicle stopped at the stop line?

DO NOT TRAIN.  All simulation runs are evaluation-only.

Usage:
    python diag_f2.py [--seeds 42-44] [--no-sim]

    --seeds N-M : only run seeds N through M (default 42-44, 3 seeds for speed)
    --no-sim    : skip simulation runs; print CSV analysis only
"""

import argparse, csv, os, sys
from pathlib import Path
from collections import defaultdict
import numpy as np

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

REPO_ROOT  = Path(__file__).parent.parent
CSV_PATH   = Path(__file__).parent / "results" / "e_results.csv"
NET_FILE   = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
PASS_3X    = str(REPO_ROOT / "sumo" / "osm.passenger.rush3x.rou.xml")
ADD_Y3S    = str(REPO_ROOT / "sumo" / "tls_actuated_y3_skip.add.xml")
MODEL_PATH = str(Path(__file__).parent / "models" / "dqn_domain_random_s1.zip")
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECS   = 3600

from approach_defs import GREEN_PHASE_STATES, YELLOW_STATES, SHARED_LANE_CANDIDATES


# ── 1. CSV analysis ────────────────────────────────────────────────────────────

def analyse_csv() -> None:
    if not CSV_PATH.exists():
        print(f"[diag_f2] CSV not found: {CSV_PATH}")
        return

    rows = []
    with open(CSV_PATH) as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)

    print("\n=== F2.1  Per-seed E3 delay + arrived / stuck at 3x ===\n")
    print(f"{'ctrl':<14} {'seed':>4} {'n_arr':>6} {'n_in_net':>8} {'n_pend':>7} "
          f"{'e3_mean':>8} {'e3_p95':>8}")
    print("-" * 65)

    for ctrl in ("dqn_y3", "act_y3skip"):
        subset = [r for r in rows if r["ctrl"] == ctrl and r["density"] == "3x"]
        arrived = [float(r["n_arrived"]) for r in subset]
        in_net  = [float(r["n_in_net_end"]) for r in subset]
        pending = [float(r["n_pending_end"]) for r in subset]
        e3_mean = [float(r["e3_mean"]) for r in subset]
        e3_p95  = [float(r["e3_p95"]) for r in subset]
        seeds   = [int(r["seed"]) for r in subset]

        gridlock_thresh = np.mean(arrived) - np.std(arrived)
        n_gridlock = sum(1 for a in arrived if a < gridlock_thresh)

        for i, row in enumerate(subset):
            flag = " ← GRIDLOCK?" if float(row["n_arrived"]) < gridlock_thresh else ""
            print(f"{ctrl:<14} {seeds[i]:>4} {int(arrived[i]):>6} {int(in_net[i]):>8} "
                  f"{int(pending[i]):>7} {e3_mean[i]:>8.2f} {e3_p95[i]:>8.2f}{flag}")
        print(f"{'  mean':<14} {'':>4} {np.mean(arrived):>6.0f} {np.mean(in_net):>8.0f} "
              f"{np.mean(pending):>7.0f} {np.mean(e3_mean):>8.2f} {np.mean(e3_p95):>8.2f}")
        print(f"  Seeds with arrived < (mean−1σ): {n_gridlock}/{len(subset)}")
        print()


# ── 2. Phase split via simulation ──────────────────────────────────────────────

def _state_to_phase(state: str) -> str:
    for idx, s in GREEN_PHASE_STATES.items():
        if state == s:
            return f"green_{idx}"
    if state in YELLOW_STATES:
        return "yellow"
    return "other"


def _run_phase_split(ctrl: str, seed: int) -> dict[str, float]:
    """
    Run a 3x simulation for one seed and return phase fraction dict.
    Returns {phase_name: fraction_of_total_steps}.
    """
    import traci as tc
    from stable_baselines3 import DQN
    from sumo_rl import SumoEnvironment

    sumo_args = ["--no-warnings", "--no-step-log"]
    is_dqn = (ctrl == "dqn_y3")
    add_files = [] if is_dqn else [ADD_Y3S]

    # Build SUMO command directly (no SumoEnvironment for phase inspection)
    sumo_cmd = [
        os.path.join(os.environ["SUMO_HOME"], "bin", "sumo"),
        "-n", NET_FILE,
        "-r", PASS_3X,
        "--seed", str(seed),
        "--no-warnings",
        "--no-step-log",
    ]
    if add_files:
        sumo_cmd.extend(["-a", ",".join(add_files)])

    model = None
    if is_dqn:
        env = SumoEnvironment(
            net_file=NET_FILE,
            route_file=PASS_3X,
            use_gui=False,
            num_seconds=SIM_SECS,
            delta_time=5,
            yellow_time=3,
            min_green=10,
            single_agent=True,
            sumo_seed=seed,
            add_system_info=False,
            add_per_agent_info=False,
        )
        env.ts_ids = [TARGET_TLS]
        env.observations = {TARGET_TLS: None}
        env.rewards = {TARGET_TLS: None}
        model = DQN.load(MODEL_PATH, env=env)
        obs, _ = env.reset()

    phase_counts: dict[str, int] = defaultdict(int)
    total = 0

    if is_dqn:
        terminated = truncated = False
        while not (terminated or truncated):
            action, _ = model.predict(obs, deterministic=True)
            obs, _, terminated, truncated, _ = env.step(int(action))
            state = env.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
            p = _state_to_phase(state)
            phase_counts[p] += 1
            total += 1
        env.close()
    else:
        # actuated: step SUMO directly, no RL action
        tc.start(sumo_cmd)
        for _ in range(SIM_SECS):
            tc.simulationStep()
            state = tc.trafficlight.getRedYellowGreenState(TARGET_TLS)
            p = _state_to_phase(state)
            phase_counts[p] += 1
            total += 1
        tc.close()

    return {k: v / max(total, 1) for k, v in phase_counts.items()}


def run_phase_splits(seeds: list[int]) -> None:
    print("\n=== F2.2  Phase split at 3x ===\n")
    print(f"{'ctrl':<14} {'seed':>4}  {'green_0 (Meltem)':>16}  "
          f"{'green_1 (Tram+r)':>16}  {'green_2 (Baha)':>16}  {'yellow':>8}")
    print("-" * 80)

    for ctrl in ("dqn_y3", "act_y3skip"):
        for seed in seeds:
            print(f"  running {ctrl} seed={seed} ...", flush=True)
            splits = _run_phase_split(ctrl, seed)
            g0 = splits.get("green_0", 0.0)
            g1 = splits.get("green_1", 0.0)
            g2 = splits.get("green_2", 0.0)
            yw = splits.get("yellow", 0.0)
            print(f"{ctrl:<14} {seed:>4}  {g0:>16.3f}  {g1:>16.3f}  {g2:>16.3f}  {yw:>8.3f}")
        print()


# ── 3. Shared-lane blocking ────────────────────────────────────────────────────

def _run_shared_lane(ctrl: str, seed: int) -> dict[str, float]:
    """
    Run a 3x simulation and, at each sim step where a candidate lane is in a
    relevant green phase, check whether the head vehicle has speed ≈ 0 and is
    awaiting a gap ('g' link) or is blocked by a non-green movement.
    Returns per-lane blocking fraction.
    """
    import traci as tc
    from stable_baselines3 import DQN
    from sumo_rl import SumoEnvironment

    is_dqn = (ctrl == "dqn_y3")
    add_files = [] if is_dqn else [ADD_Y3S]

    sumo_cmd = [
        os.path.join(os.environ["SUMO_HOME"], "bin", "sumo"),
        "-n", NET_FILE,
        "-r", PASS_3X,
        "--seed", str(seed),
        "--no-warnings",
        "--no-step-log",
    ]
    if add_files:
        sumo_cmd.extend(["-a", ",".join(add_files)])

    model = None
    if is_dqn:
        env = SumoEnvironment(
            net_file=NET_FILE,
            route_file=PASS_3X,
            use_gui=False,
            num_seconds=SIM_SECS,
            delta_time=5,
            yellow_time=3,
            min_green=10,
            single_agent=True,
            sumo_seed=seed,
            add_system_info=False,
            add_per_agent_info=False,
        )
        env.ts_ids = [TARGET_TLS]
        env.observations = {TARGET_TLS: None}
        env.rewards = {TARGET_TLS: None}
        model = DQN.load(MODEL_PATH, env=env)
        obs, _ = env.reset()

    # {lane_id: [n_steps_in_relevant_phase, n_steps_head_blocked]}
    lane_stats: dict[str, list[int]] = {
        c["lane"]: [0, 0] for c in SHARED_LANE_CANDIDATES
    }

    def _check_step(sumo):
        """Check shared-lane blocking using the provided traci handle."""
        state = sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
        phase = _state_to_phase(state)
        if phase == "yellow" or phase == "other":
            return
        phase_idx = int(phase.split("_")[1])

        for cand in SHARED_LANE_CANDIDATES:
            lane = cand["lane"]
            if phase_idx != cand["phase_with_blocking"]:
                continue
            lane_stats[lane][0] += 1
            veh_ids = sumo.lane.getLastStepVehicleIDs(lane)
            if not veh_ids:
                continue
            front_v = max(veh_ids, key=lambda v: sumo.vehicle.getLanePosition(v))
            speed = sumo.vehicle.getSpeed(front_v)
            lane_len = sumo.lane.getLength(lane)
            pos = sumo.vehicle.getLanePosition(front_v)
            # At/near stop line = within 5 m of lane end
            if pos < lane_len - 5.0:
                continue
            if speed > 0.5:
                continue
            # Check via getNextLinks: state char 'g' = yielding (must wait for gap)
            try:
                links = sumo.vehicle.getNextLinks(front_v)
                if not links:
                    continue
                # NextLinkInfo tuple: (approachingLane, via, priority, isOpen,
                #                      hasFoe, approachingWidth, state, direction, length)
                link_state = links[0][6] if len(links[0]) > 6 else ""
                if link_state.lower() in ("g", "r"):
                    # 'g' = yielding gap-wait, 'r' = red (blocked by signal in Phase 1)
                    lane_stats[lane][1] += 1
            except Exception:
                lane_stats[lane][1] += 1

    if is_dqn:
        terminated = truncated = False
        while not (terminated or truncated):
            action, _ = model.predict(obs, deterministic=True)
            obs, _, terminated, truncated, _ = env.step(int(action))
            _check_step(env.sumo)
        env.close()
    else:
        tc.start(sumo_cmd)
        for _ in range(SIM_SECS):
            tc.simulationStep()
            _check_step(tc)
        tc.close()

    result = {}
    for cand in SHARED_LANE_CANDIDATES:
        lane = cand["lane"]
        total_in_phase, blocked = lane_stats[lane]
        result[lane] = blocked / max(total_in_phase, 1)
    return result


def run_shared_lane(seeds: list[int]) -> None:
    print("\n=== F2.3  Shared-lane blocking (actuated y3+skip, 3x) ===\n")
    print("(Fraction of relevant-phase steps where head vehicle is stopped near")
    print(" stop line with a 'g' (yielding) or blocked link.)\n")
    print(f"{'lane':<22} {'approach':<14} {'note':<35} {'seed':>4}  {'frac_blocked':>12}")
    print("-" * 100)

    for seed in seeds:
        fracs = _run_shared_lane("act_y3skip", seed)
        for cand in SHARED_LANE_CANDIDATES:
            lane = cand["lane"]
            f = fracs.get(lane, 0.0)
            print(f"{lane:<22} {cand['approach']:<14} {cand['note'][:34]:<35} "
                  f"{seed:>4}  {f:>12.3f}")
    print()


# ── main ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", default="42-44",
                        help="seed range N-M (default 42-44)")
    parser.add_argument("--no-sim", action="store_true",
                        help="skip simulation; print CSV analysis only")
    args = parser.parse_args()

    lo, hi = (int(x) for x in args.seeds.split("-"))
    seeds = list(range(lo, hi + 1))

    analyse_csv()

    if not args.no_sim:
        run_phase_splits(seeds)
        run_shared_lane(seeds)
    else:
        print("[diag_f2] --no-sim: skipping simulation runs.")


if __name__ == "__main__":
    main()
