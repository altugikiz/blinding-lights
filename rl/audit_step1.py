"""
Step-1 checks for equal-yellow analysis.

1a — DQN min-green = 2 s at 3x: confirm it is a terminal-segment truncation,
     not a real min_green violation.  Logs the positions (in simulation time)
     of every green segment shorter than min_green=10 across three seeds.

1b — SUMO actuated phase-2 zero-demand: for native actuated (fixed_ts=True),
     seed 42, 1x density, log every phase-2 cycle and whether any vehicle was
     halting on phase-2's green approach lanes at phase-2 activation.
     Reports the fraction of phase-2 cycles with zero halting demand.
"""

import os, sys, types
from pathlib import Path
import numpy as np

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT    = Path(__file__).parent.parent
NET_FILE     = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
PASS_ROUTE   = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
RUSH3X_ROUTE = str(REPO_ROOT / "sumo" / "osm.passenger.rush3x.rou.xml")
MODELS_DIR   = Path(__file__).parent / "models"
MODEL_PATH   = MODELS_DIR / "dqn_domain_random_s1.zip"
TARGET_TLS   = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECONDS  = 3600

# Phase-2 approach lanes (links with G/g in phase 2 state)
PHASE2_LANES = [
    "336112873#4_0",   # link 0,3
    "91763916#5_0",    # link 4
    "963340892#11_0",  # link 10
    "91763930#2_0",    # link 11,14
    "963338738#0_0",   # link 15
    "963340891#3_0",   # link 20
]


def _build_env(route_file: str, fixed_ts: bool, sumo_seed: int,
               yellow_time: int = 2) -> SumoEnvironment:
    env = SumoEnvironment(
        net_file=NET_FILE,
        route_file=route_file,
        use_gui=False, num_seconds=SIM_SECONDS, delta_time=5,
        single_agent=True, fixed_ts=fixed_ts, reward_fn="pressure",
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=sumo_seed,
        yellow_time=yellow_time,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


# ---------------------------------------------------------------------------
# 1a: DQN green-segment truncation check
# ---------------------------------------------------------------------------

def check_1a_dqn_min_green():
    print("\n" + "=" * 70)
    print("1a  DQN min-green < 10 s  —  where do short segments occur?")
    print("=" * 70)
    model = DQN.load(str(MODEL_PATH))

    for seed in [42, 43, 44]:
        states_ts: dict[int, str] = {}
        env = _build_env(RUSH3X_ROUTE, fixed_ts=False, sumo_seed=seed)
        orig = env._sumo_step.__func__

        def patch(self, _s=states_ts):
            orig(self)
            t = int(self.sumo.simulation.getTime())
            _s[t] = self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)

        env._sumo_step = types.MethodType(patch, env)
        obs, _ = env.reset()
        done = False
        while not done:
            a, _ = model.predict(obs, deterministic=True)
            obs, _, term, trunc, _ = env.step(int(a))
            done = term or trunc
        env.close()

        # classify seconds
        times = sorted(states_ts)
        sc = {}
        for t in times:
            sl = states_ts[t].lower()
            sc[t] = "yellow" if "y" in sl else ("green" if "g" in sl else "red")

        # find green segments shorter than min_green=10
        short = []
        g_start = None
        for i, t in enumerate(times):
            if sc[t] == "green":
                if g_start is None:
                    g_start = t
            else:
                if g_start is not None:
                    dur = t - g_start
                    if dur < 10:
                        short.append((g_start, t - 1, dur))
                    g_start = None
        # handle trailing green
        if g_start is not None:
            dur = times[-1] - g_start + 1  # last captured second inclusive
            if dur < 10:
                short.append((g_start, times[-1], dur))

        sim_end = max(times)
        print(f"\n  seed {seed}  sim_end={sim_end}  short_green_segments={len(short)}")
        for g0, g1, d in short:
            boundary = "EPISODE_START" if g0 <= 5 else ("EPISODE_END" if g1 >= sim_end - 5 else "INTERIOR")
            print(f"    t={g0}–{g1}  dur={d}s  [{boundary}]")
        if not short:
            print("    (none — all green segments >= 10 s)")


# ---------------------------------------------------------------------------
# 1b: Actuated phase-2 zero-demand audit
# ---------------------------------------------------------------------------

def check_1b_actuated_phase2():
    print("\n" + "=" * 70)
    print("1b  Actuated phase-2 zero-demand  —  seed 42, 1x density, 3600 s")
    print("=" * 70)

    states_ts: dict[int, str] = {}
    env = _build_env(PASS_ROUTE, fixed_ts=True, sumo_seed=42)
    orig = env._sumo_step.__func__

    def patch(self, _s=states_ts):
        orig(self)
        t = int(self.sumo.simulation.getTime())
        _s[t] = self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)

    env._sumo_step = types.MethodType(patch, env)
    obs, _ = env.reset()
    done = False

    # Per-second halting count on phase-2 lanes at every second
    ph2_halting: dict[int, int] = {}
    while not done:
        _, _, term, trunc, _ = env.step(0)  # action ignored for fixed_ts
        done = term or trunc
        # capture halting on phase-2 lanes for current steps
        t_now = int(env.sumo.simulation.getTime())
        # Check every second that was just simulated (last delta_time steps)
        # We get the halting AFTER env.step returns (covers last 5 seconds)
        for t in range(max(1, t_now - 4), t_now + 1):
            if t in states_ts and states_ts[t].lower().startswith("g") or \
               (t in states_ts and "g" in states_ts[t][:5].lower()):
                # approximate: check halting at current TraCI time (not per-second accurate)
                pass
        halting = sum(env.sumo.lane.getLastStepHaltingNumber(l) for l in PHASE2_LANES)
        # Store for current sim time
        if t_now <= SIM_SECONDS:
            ph2_halting[t_now] = halting

    env.close()

    # Identify phase-2 seconds (state has "GrrgGrrrrrGGrrgGrrrrG" pattern — first char is G)
    PHASE2_STATE = "GrrgGrrrrrGGrrgGrrrrG"
    ph2_seconds = [t for t, s in states_ts.items() if s == PHASE2_STATE]

    # Group consecutive phase-2 seconds into cycles
    ph2_cycles = []
    if ph2_seconds:
        ph2_seconds.sort()
        start = ph2_seconds[0]
        prev  = ph2_seconds[0]
        for t in ph2_seconds[1:]:
            if t - prev > 1:
                ph2_cycles.append((start, prev))
                start = t
            prev = t
        ph2_cycles.append((start, prev))

    # For each cycle, check if phase-2 halting was zero at cycle start
    # (use halting dict — sampled every 5s, so use nearest available)
    zero_demand_cycles = 0
    total_cycles = len(ph2_cycles)
    for (c_start, c_end) in ph2_cycles:
        # Find nearest halting sample
        candidates = [abs(t - c_start) for t in sorted(ph2_halting)]
        if not candidates:
            continue
        nearest_t = sorted(ph2_halting)[np.argmin(candidates)]
        halt = ph2_halting[nearest_t]
        if halt == 0:
            zero_demand_cycles += 1

    print(f"\n  Total phase-2 activations (cycles): {total_cycles}")
    print(f"  Phase-2 total green seconds: {len(ph2_seconds)}")
    if total_cycles > 0:
        pct = zero_demand_cycles / total_cycles * 100
        print(f"  Cycles with zero halting on phase-2 lanes at activation: "
              f"{zero_demand_cycles}/{total_cycles}  ({pct:.1f}%)")
    else:
        print("  WARNING: phase-2 never detected in state samples")

    # Also report phase distribution
    from collections import Counter
    state_counts: Counter = Counter()
    for s in states_ts.values():
        sl = s.lower()
        if "y" in sl:
            state_counts["yellow"] += 1
        elif s == PHASE2_STATE:
            state_counts["phase_2_green"] += 1
        elif "g" in sl:
            state_counts["other_green"] += 1
        else:
            state_counts["red"] += 1

    print(f"\n  State distribution over {len(states_ts)} sampled seconds:")
    for k, v in sorted(state_counts.items(), key=lambda x: -x[1]):
        pct = v / max(1, len(states_ts)) * 100
        print(f"    {k:<20} {v:5d} s  ({pct:.1f}%)")


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    check_1a_dqn_min_green()
    check_1b_actuated_phase2()
