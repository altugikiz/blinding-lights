"""
diag_h_e.py — E-task diagnostics on the existing model (old env, no changes).

E1  Shared-lane test with traci.vehicle.getNextTLS():
    Count seconds where front vehicle of baha_north / baha_south / meltem_west lane 1
    has dist < 5 m, speed < 0.1, state == 'g'.
    Sanity: must be > 0 at 1x. Then 3x, seeds 42-51, DQN(y3) and actuated(y3+skip).

E2  Gridlock rule: arrived < 2300 OR in_network > 300 (at 3x).
    Per seed: arrived, in_network, throughput, total delay
    (JCD for completed trips + accumulated waiting for in-network + pending count).

E3  Seed 47 DQN: log every decision where action = phase 1 (Tram+rights).
    Print time, obs, Q-values. Compare obs ranges with normal seeds.

DO NOT TRAIN. All runs are evaluation-only.
"""

import argparse, csv, os, sys
from collections import defaultdict
from pathlib import Path

import numpy as np

REPO_ROOT  = Path(__file__).parent.parent
NET_FILE   = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
PASS_1X    = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
PASS_3X    = str(REPO_ROOT / "sumo" / "osm.passenger.rush3x.rou.xml")
ADD_Y3S    = str(REPO_ROOT / "sumo" / "tls_actuated_y3_skip.add.xml")
MODEL_PATH = str(Path(__file__).parent / "models" / "dqn_domain_random_s1.zip")
CSV_PATH   = Path(__file__).parent / "results" / "e_results.csv"
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECS   = 3600

CANDIDATE_LANES = [
    {"lane": "336112873#4_0", "approach": "baha_north",     "phase_when_green": 2},
    {"lane": "91763930#2_0",  "approach": "baha_south",     "phase_when_green": 2},
    {"lane": "963338738#0_1", "approach": "meltem_west_L1", "phase_when_green": 0},
]

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci as tc

from approach_defs import GREEN_PHASE_STATES, YELLOW_STATES


def _state_to_phase(state: str) -> str:
    for idx, s in GREEN_PHASE_STATES.items():
        if state == s:
            return f"green_{idx}"
    if state in YELLOW_STATES:
        return "yellow"
    return "other"


def _build_sumo_cmd(route_file: str, seed: int, add_files: list[str]) -> list[str]:
    cmd = [
        os.path.join(os.environ["SUMO_HOME"], "bin", "sumo"),
        "-n", NET_FILE, "-r", route_file,
        "--seed", str(seed), "--no-warnings", "--no-step-log",
    ]
    if add_files:
        cmd.extend(["-a", ",".join(add_files)])
    return cmd


# ── E1 ─────────────────────────────────────────────────────────────────────────

def _run_e1(ctrl: str, seed: int, route_file: str) -> dict[str, float]:
    """
    Run one simulation at 1 s granularity. At every second, for each candidate lane:
      - Check TLS state for that lane's approach phase
      - Find the front vehicle (highest lane position)
      - If dist_to_tls < 5 m AND speed < 0.1 m/s AND getNextTLS state == 'g': count

    Returns {lane_id: fraction_of_seconds_blocked}.
    """
    from stable_baselines3 import DQN
    from sumo_rl import SumoEnvironment

    is_dqn = (ctrl == "dqn_y3")

    lane_counts = {c["lane"]: [0, 0] for c in CANDIDATE_LANES}  # [in_phase, blocked_g]

    if is_dqn:
        env = SumoEnvironment(
            net_file=NET_FILE, route_file=route_file,
            use_gui=False, num_seconds=SIM_SECS, delta_time=5, yellow_time=3,
            min_green=10, single_agent=True, sumo_seed=seed,
            add_system_info=False, add_per_agent_info=False,
        )
        env.ts_ids = [TARGET_TLS]
        env.observations = {TARGET_TLS: None}
        env.rewards = {TARGET_TLS: None}
        model = DQN.load(MODEL_PATH, env=env)

        import types
        orig = env._sumo_step.__func__

        def patched(self):
            orig(self)
            _check_second(self.sumo, lane_counts)

        env._sumo_step = types.MethodType(patched, env)
        obs, _ = env.reset()
        done = False
        while not done:
            action, _ = model.predict(obs, deterministic=True)
            obs, _, term, trunc, _ = env.step(int(action))
            done = term or trunc
        env.close()

    else:
        sumo_cmd = _build_sumo_cmd(route_file, seed, [ADD_Y3S])
        tc.start(sumo_cmd)
        for _ in range(SIM_SECS):
            tc.simulationStep()
            _check_second(tc, lane_counts)
        tc.close()

    return {
        c["lane"]: lane_counts[c["lane"]][1] / max(lane_counts[c["lane"]][0], 1)
        for c in CANDIDATE_LANES
    }


def _check_second(sumo, lane_counts: dict):
    """Query TLS and candidate lanes at this second."""
    try:
        tls_state = sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
    except Exception:
        return
    phase_label = _state_to_phase(tls_state)

    for cand in CANDIDATE_LANES:
        lane = cand["lane"]
        phase_needed = cand["phase_when_green"]
        if phase_label != f"green_{phase_needed}":
            continue

        lane_counts[lane][0] += 1

        try:
            veh_ids = sumo.lane.getLastStepVehicleIDs(lane)
        except Exception:
            continue
        if not veh_ids:
            continue
        front_v = max(veh_ids, key=lambda v: sumo.vehicle.getLanePosition(v))

        speed = sumo.vehicle.getSpeed(front_v)
        if speed >= 0.1:
            continue

        # Check distance to next TLS using getNextTLS
        try:
            next_tls_list = sumo.vehicle.getNextTLS(front_v)
        except Exception:
            continue
        if not next_tls_list:
            continue

        # next_tls_list: list of (tls_id, link_index, distance, state_char)
        for tls_id, link_idx, dist, state_char in next_tls_list:
            if tls_id == TARGET_TLS and dist < 5.0:
                if state_char.lower() == 'g':
                    lane_counts[lane][1] += 1
                break


def run_e1(seeds: list[int]):
    print("\n═══ E1  Shared-lane test (getNextTLS, 1 s resolution) ═══")
    print()
    print("─── E1.1  Sanity check: 1x, seed 42, actuated ───")
    frac = _run_e1("act_y3skip", 42, PASS_1X)
    for cand in CANDIDATE_LANES:
        lane = cand["lane"]
        f = frac.get(lane, 0.0)
        print(f"  {lane:<22}  {cand['approach']:<18}  frac_blocked={f:.4f}")
    sanity_ok = any(v > 0 for v in frac.values())
    if sanity_ok:
        print("  PASS  at least one lane shows blocking > 0 at 1x (sanity)")
    else:
        print("  NOTE  all fractions = 0 at 1x sanity check")

    print()
    print(f"{'ctrl':<14} {'seed':>4}  {'baha_north':>12}  {'baha_south':>12}  {'mw_L1':>12}")
    print("-" * 64)

    for ctrl in ("dqn_y3", "act_y3skip"):
        route = PASS_3X
        for seed in seeds:
            print(f"  running {ctrl} seed={seed} ...", flush=True)
            frac = _run_e1(ctrl, seed, route)
            bn = frac.get("336112873#4_0", 0.0)
            bs = frac.get("91763930#2_0", 0.0)
            mw = frac.get("963338738#0_1", 0.0)
            print(f"{ctrl:<14} {seed:>4}  {bn:>12.4f}  {bs:>12.4f}  {mw:>12.4f}")
        print()


# ── E2 ─────────────────────────────────────────────────────────────────────────

def run_e2():
    """
    Load e_results.csv and apply unified gridlock rule:
      gridlock if n_arrived < 2300 OR n_in_net_end > 300  (at 3x)
    Print throughput, total delay (JCD for completed trips), pending count.
    """
    print("\n═══ E2  Unified gridlock rule (arrived<2300 OR in_net>300) at 3x ═══")

    rows_3x = []
    with open(CSV_PATH) as f:
        for row in csv.DictReader(f):
            if row["density"] == "3x" and row["ctrl"] in ("dqn_y3", "act_y3skip"):
                rows_3x.append(row)

    RULE = lambda r: int(r["n_arrived"]) < 2300 or int(r["n_in_net_end"]) > 300

    print(f"\n  {'ctrl':<14} {'seed':>4}  {'arrived':>8}  {'in_net':>7}  "
          f"{'pending':>8}  {'e3_mean':>8}  {'e3_p95':>8}  {'gridlock?':>10}  {'rule':>12}")
    print("  " + "-" * 96)

    for ctrl in ("dqn_y3", "act_y3skip"):
        subset = [r for r in rows_3x if r["ctrl"] == ctrl]
        n_gridlock = 0
        for row in subset:
            arrived  = int(row["n_arrived"])
            in_net   = int(row["n_in_net_end"])
            pending  = int(row["n_pending_end"])
            e3_mean  = float(row["e3_mean"])
            e3_p95   = float(row["e3_p95"])
            seed     = int(row["seed"])
            is_gl    = RULE(row)
            n_gridlock += int(is_gl)
            rule_str = "arr<2300" if arrived < 2300 else ("net>300" if in_net > 300 else "OK")
            print(f"  {ctrl:<14} {seed:>4}  {arrived:>8}  {in_net:>7}  "
                  f"{pending:>8}  {e3_mean:>8.2f}  {e3_p95:>8.1f}  "
                  f"{'GRIDLOCK' if is_gl else 'OK':>10}  {rule_str:>12}")

        # E3-style total delay estimate including in-network vehicles
        # Total delay = sum(e3_mean × e3_n) + in_net × avg_wait_in_net_estimate
        # We don't have per-vehicle in-net waiting time from CSV; use e3_mean as proxy
        avg_e3 = np.mean([float(r["e3_mean"]) for r in subset])
        avg_in_net = np.mean([int(r["n_in_net_end"]) for r in subset])
        avg_pend = np.mean([int(r["n_pending_end"]) for r in subset])
        avg_arrived = np.mean([int(r["n_arrived"]) for r in subset])
        print(f"\n  {ctrl} mean: arrived={avg_arrived:.0f} in_net={avg_in_net:.0f} "
              f"pending={avg_pend:.0f} e3_mean={avg_e3:.2f}s  gridlock={n_gridlock}/10\n"
              f"  NOTE: total delay for in-network vehicles requires fresh run (not in CSV).")
        print()


# ── E3 ─────────────────────────────────────────────────────────────────────────

def run_e3():
    """
    Seed 47: log every DQN decision where action = 1 (Tram+rights).
    Print (time, obs[:10], Q-values). Compare obs statistics with seeds 42-46.
    """
    print("\n═══ E3  Seed 47: DQN phase-1 decisions and OOD analysis ═══")

    import torch as th
    from stable_baselines3 import DQN
    from sumo_rl import SumoEnvironment

    def _run_seed(seed: int, collect_phase1: bool):
        env = SumoEnvironment(
            net_file=NET_FILE, route_file=PASS_3X,
            use_gui=False, num_seconds=SIM_SECS, delta_time=5, yellow_time=3,
            min_green=10, single_agent=True, sumo_seed=seed,
            add_system_info=False, add_per_agent_info=False,
        )
        env.ts_ids = [TARGET_TLS]
        env.observations = {TARGET_TLS: None}
        env.rewards = {TARGET_TLS: None}
        model = DQN.load(MODEL_PATH, env=env)
        obs, _ = env.reset()

        phase1_decisions = []
        all_obs = []

        done = False
        t = 0
        while not done:
            obs_t = th.tensor(obs, dtype=th.float32).unsqueeze(0)
            with th.no_grad():
                q_vals = model.q_net(obs_t).squeeze(0).numpy()
            action, _ = model.predict(obs, deterministic=True)
            action = int(action)

            all_obs.append(obs.copy())

            if collect_phase1 and action == 1:
                phase1_decisions.append({
                    "t": t * 5,
                    "obs": obs[:10].tolist(),
                    "q": q_vals.tolist(),
                    "action": action,
                })

            obs, _, term, trunc, _ = env.step(action)
            done = term or trunc
            t += 1

        env.close()
        return phase1_decisions, np.array(all_obs)

    # Run seed 47 (gridlock seed)
    print("  Running seed 47 (gridlock)...")
    phase1_47, obs_arr_47 = _run_seed(47, collect_phase1=True)

    # Run seeds 42-46 for comparison
    obs_arrs_normal = []
    for s in range(42, 47):
        print(f"  Running seed {s} (normal)...")
        _, obs_arr = _run_seed(s, collect_phase1=False)
        obs_arrs_normal.append(obs_arr)

    obs_normal_all = np.vstack(obs_arrs_normal)

    print(f"\n  Seed 47: {len(phase1_47)} phase-1 decisions found")

    if phase1_47:
        print(f"\n  Phase-1 decisions (time, obs[0:10], Q-values):")
        print(f"  {'t(s)':>6}  {'obs[0:10]':<70}  {'Q[0,1,2]'}")
        for d in phase1_47:
            obs_str = "[" + " ".join(f"{v:.3f}" for v in d["obs"]) + "]"
            q_str   = "[" + " ".join(f"{v:.3f}" for v in d["q"]) + "]"
            print(f"  {d['t']:>6}  {obs_str:<70}  {q_str}")

    # OOD analysis: compare obs distributions
    print(f"\n  Obs statistics comparison (seed 47 vs seeds 42-46):")
    n_features = min(obs_arr_47.shape[1], 22)
    print(f"  {'idx':>4}  {'norm_mean':>10}  {'norm_std':>9}  {'s47_mean':>9}  {'s47_std':>9}  {'ood?':>6}")
    ood_features = []
    for i in range(n_features):
        nm = float(np.mean(obs_normal_all[:, i]))
        ns = float(np.std(obs_normal_all[:, i]))
        s47m = float(np.mean(obs_arr_47[:, i]))
        s47s = float(np.std(obs_arr_47[:, i]))
        # OOD: seed 47 mean is > 2σ away from normal mean
        ood = abs(s47m - nm) > 2 * ns if ns > 1e-6 else False
        if ood:
            ood_features.append(i)
        flag = " ← OOD" if ood else ""
        print(f"  {i:>4}  {nm:>10.4f}  {ns:>9.4f}  {s47m:>9.4f}  {s47s:>9.4f}  {str(ood):>6}{flag}")

    print(f"\n  OOD features (seed 47 mean > 2σ from normal): {ood_features}")
    if phase1_47:
        print(f"  Seed 47 used phase 1 at {len(phase1_47)} decisions — unusual policy trigger.")
        print(f"  Phase-1 Q-values:")
        for d in phase1_47:
            print(f"    t={d['t']:>5}s  Q={[round(v,3) for v in d['q']]}  "
                  f"max_Q_idx={np.argmax(d['q'])}  action={d['action']}")
    else:
        print("  No phase-1 decisions recorded (check phase-split results from G1)")


# ── main ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="append", default=[],
                        help="E1, E2, E3 (default: all)")
    parser.add_argument("--seeds", default="42-51",
                        help="seed range for E1 (default 42-51)")
    args = parser.parse_args()

    run = set(t.upper() for t in args.test) if args.test else {"E1", "E2", "E3"}

    lo, hi = (int(x) for x in args.seeds.split("-"))
    seeds = list(range(lo, hi + 1))

    if "E2" in run:
        run_e2()
    if "E1" in run:
        run_e1(seeds)
    if "E3" in run:
        run_e3()


if __name__ == "__main__":
    main()
