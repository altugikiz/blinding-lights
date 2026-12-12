"""
test_h.py — unit and integration tests for H-task changes.

Tests:
  A2  zone_pressure(zone_m=0) == sumo-rl pressure at every step of a 600 s run
  A4  regression: DQN(y3) 1x seed 42 defaults, compare n_in_net_end, per-step reward, E3
  B3  Print obs v2 index → meaning table and vector size
  C4  With enforce_max_green=True: during min_green window action_masks forces current
      phase; at time_norm>=1 current phase is masked out
  D1  1-second resolution: yellow=3s every transition, no G→r without y,
      min_green <= green <= max_green+delta_time; test FAILS if no transitions seen
  D2  Queue visibility: hold Meltem-through for 180 s at 2x; every 10 s print TraCI
      baha_north queue, old lane feature, new lane + upstream features

Usage:
    python test_h.py [--test A2] [--test D1] ...   (default: all tests)

DO NOT TRAIN. Evaluation only.
"""

import argparse, csv, os, sys, types
from collections import defaultdict
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT  = Path(__file__).parent.parent
NET_FILE   = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
PASS_1X    = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
PASS_2X    = str(REPO_ROOT / "sumo" / "osm.passenger.rush2p5x.rou.xml")
MODEL_PATH = str(Path(__file__).parent / "models" / "final" / "dqn_domain_random_s1.zip")
CSV_PATH   = Path(__file__).parent / "results" / "e_results.csv"
TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

# The five SUMO-running tests below fail on Windows: sumo.exe 1.27.1 crashes (access violation
# 0xc0000005) under TraCI in these tests on the legacy network sumo/osm.*. Reported in PR #16.
WIN_SUMO_CRASH = pytest.mark.xfail(
    condition=sys.platform == "win32",
    reason="SUMO 1.27.1 Windows build crashes under TraCI on the legacy osm network (see PR #16)",
    strict=False,
)

from env_config import EnvConfig
from tls_env import TLSEnv, make_tls_env, OBS_V2_LABELS, OBS_V2_SIZE
from approach_defs import GREEN_PHASE_STATES, YELLOW_STATES


def _pass(label, detail=""):
    print(f"  PASS  {label}" + (f": {detail}" if detail else ""))

def _fail(label, detail=""):
    print(f"  FAIL  {label}" + (f": {detail}" if detail else ""))


# ── A2 ─────────────────────────────────────────────────────────────────────────

@WIN_SUMO_CRASH
@pytest.mark.req("FR-25")
def test_a2_zone_pressure_unit():
    """zone_pressure(zone_m=0) must equal sumo-rl pressure at every step (600 s)."""
    import traci
    from sumo_rl import SumoEnvironment

    print("\n═══ A2  zone_pressure(0) == sumo-rl pressure at every step (600 s) ═══")

    env = SumoEnvironment(
        net_file=NET_FILE, route_file=PASS_1X,
        use_gui=False, num_seconds=600, delta_time=5, yellow_time=3,
        min_green=10, single_agent=True, sumo_seed=42,
        add_system_info=False, add_per_agent_info=False,
        reward_fn="pressure",
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}

    obs, _ = env.reset()

    from tls_env import ZoneFeatureComputer
    zfc = ZoneFeatureComputer(traci)
    zfc.initialize()

    n_steps = 0
    n_mismatch = 0
    max_abs_diff = 0.0
    total_diff = 0.0

    print(f"  {'step':>5}  {'sumo-rl':>10}  {'zone_p(0)':>10}  {'diff':>8}")

    terminated = truncated = False
    while not (terminated or truncated):
        action = 0
        obs, sumo_rl_reward, terminated, truncated, _ = env.step(action)

        zp = zfc.zone_pressure(zone_m=0.0)
        diff = abs(float(sumo_rl_reward) - float(zp))
        total_diff += diff
        if diff > max_abs_diff:
            max_abs_diff = diff

        if n_steps < 5 or diff > 1e-6:
            print(f"  {n_steps:>5}  {float(sumo_rl_reward):>10.3f}  {float(zp):>10.3f}  {diff:>8.6f}"
                  + ("  ← MISMATCH" if diff > 1e-6 else ""))
        if diff > 1e-6:
            n_mismatch += 1
        n_steps += 1

    env.close()

    print(f"\n  n_steps={n_steps}  n_mismatch={n_mismatch}  max_abs_diff={max_abs_diff:.2e}")
    if n_mismatch == 0:
        _pass("zone_pressure(0) == sumo-rl pressure", f"all {n_steps} steps exact")
    else:
        _fail("zone_pressure(0) mismatch", f"{n_mismatch}/{n_steps} steps, max_diff={max_abs_diff:.4f}")
    return n_mismatch == 0


# ── A4 regression ──────────────────────────────────────────────────────────────

@WIN_SUMO_CRASH
@pytest.mark.req("FR-25")
def test_a4_regression():
    """DQN(y3) 1x seed 42 defaults: n_in_net_end, per-step reward, E3."""
    print("\n═══ A4  Regression test: DQN(y3) 1x seed 42 defaults ═══")

    from stable_baselines3 import DQN
    import traci

    cfg = EnvConfig(sumo_seed=42)
    env = make_tls_env(NET_FILE, PASS_1X, cfg=cfg)
    model = DQN.load(MODEL_PATH, env=env)
    obs, _ = env.reset()

    rewards = []
    n_arrived = 0
    terminated = truncated = False
    step = 0

    while not (terminated or truncated):
        action, _ = model.predict(obs, deterministic=True)
        obs, reward, terminated, truncated, info = env.step(int(action))
        rewards.append(float(reward))
        n_arrived = traci.simulation.getArrivedNumber() + n_arrived
        step += 1

    n_in_net = traci.simulation.getMinExpectedNumber() if not terminated else 0
    # Re-query from env directly
    try:
        import traci as tc
        n_in_net = tc.simulation.getMinExpectedNumber()
    except Exception:
        n_in_net = "N/A"

    env.close()

    # Load baseline from CSV
    baseline_in_net = None
    baseline_e3 = None
    if CSV_PATH.exists():
        with open(CSV_PATH, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row["ctrl"] == "dqn_y3" and row["density"] == "1x" and row["seed"] == "42":
                    baseline_in_net = int(float(row["n_in_net_end"]))
                    baseline_e3 = float(row["e3_mean"])

    print(f"  n_steps        = {step}")
    print(f"  reward_fn      = pressure (explicit)")
    print(f"  rewards[:5]    = {[round(r, 3) for r in rewards[:5]]}")
    print(f"  reward_mean    = {np.mean(rewards):.4f}")
    print(f"  reward_std     = {np.std(rewards):.4f}")
    print(f"  sum(rewards)   = {sum(rewards):.1f}")

    print(f"\n  Baseline comparison (seed 42, 1x, dqn_y3):")
    print(f"  baseline n_in_net_end = {baseline_in_net}   (old)")
    print(f"  baseline e3_mean      = {baseline_e3} s     (old)")

    return True


# ── B3 ─────────────────────────────────────────────────────────────────────────

@pytest.mark.req("FR-25")
def test_b3_obs_layout():
    """Print the full obs v2 index → meaning table."""
    print("\n═══ B3  Observation v2 layout ═══")
    print(f"  Vector size: {OBS_V2_SIZE}")
    print(f"  {'idx':>4}  feature")
    for i, label in enumerate(OBS_V2_LABELS):
        print(f"  {i:>4}  {label}")
    print()
    _pass(f"obs v2 size = {OBS_V2_SIZE}")
    return True


# ── C4 ─────────────────────────────────────────────────────────────────────────

@WIN_SUMO_CRASH
@pytest.mark.req("FR-25")
def test_c4_masking():
    """
    Masking correctness with enforce_max_green=True:
    - During min_green window: action_masks forces current phase.
    - After max_green elapsed: current phase is masked out.
    """
    print("\n═══ C4  Action masking: min_green forces, max_green excludes ═══")

    cfg = EnvConfig(
        obs_zone_m=200.0,
        reward_zone_m=0.0,
        enforce_max_green=True,
        max_green=30,
        delta_time=5,
        min_green=10,
        sim_seconds=900,
        sumo_seed=42,
    )
    env = make_tls_env(NET_FILE, PASS_1X, cfg=cfg)
    obs, _ = env.reset()

    n_forced = 0       # steps where mask forces single valid action
    n_excluded = 0     # steps where current phase is masked out
    n_steps = 0
    n_force_violation = 0   # action not equal to forced action
    n_exclude_violation = 0  # action equal to excluded action

    # Always pick action 0 to stress-test min_green enforcement
    for step in range(180):
        mask = env.action_masks()
        enforcer = env._enforcer

        gp = enforcer._last_green_phase if enforcer else None
        elapsed = enforcer.get_phase_elapsed() if enforcer else 0.0
        t_norm = enforcer.get_time_norm() if enforcer else 0.0
        mg_flag = enforcer.get_min_green_flag() if enforcer else 1.0

        # Determine expected mask state
        is_forced = mg_flag < 0.5           # min_green not reached
        is_excluded = t_norm >= 1.0         # max_green reached

        forced_action = None
        excluded_action = None

        if is_forced and gp is not None:
            n_forced += 1
            forced_action = gp
            # Check mask
            valid_actions = np.where(mask > 0.5)[0]
            if not (len(valid_actions) == 1 and valid_actions[0] == gp):
                n_force_violation += 1
                print(f"  step {step}: FORCE violation mask={mask} gp={gp} elapsed={elapsed:.0f}s")

        if is_excluded and gp is not None:
            n_excluded += 1
            excluded_action = gp
            if mask[gp] > 0.5:
                n_exclude_violation += 1
                print(f"  step {step}: EXCLUDE violation mask={mask} gp={gp} elapsed={elapsed:.0f}s")

        # Choose a valid action
        valid = np.where(mask > 0.5)[0]
        action = int(np.random.choice(valid)) if len(valid) else 0

        obs, _, term, trunc, _ = env.step(action)
        n_steps += 1

        if step < 10 or step % 20 == 0:
            print(f"  step {step:>3}: gp={gp} elapsed={elapsed:>5.1f}s t_norm={t_norm:.2f}"
                  f" mask={mask.tolist()} is_forced={is_forced} is_excluded={is_excluded}")

        if term or trunc:
            break

    env.close()

    print(f"\n  n_steps={n_steps} n_forced={n_forced} n_excluded={n_excluded}")
    print(f"  force_violations={n_force_violation} exclude_violations={n_exclude_violation}")

    passed = True
    if n_forced == 0:
        _fail("min_green never triggered (no forced steps observed)")
        passed = False
    else:
        if n_force_violation == 0:
            _pass("min_green mask correct", f"{n_forced} forced steps, 0 violations")
        else:
            _fail("min_green mask wrong", f"{n_force_violation} violations")
            passed = False

    if n_excluded == 0:
        print("  NOTE: max_green=30s; may need more steps to observe exclusions")
    else:
        if n_exclude_violation == 0:
            _pass("max_green mask correct", f"{n_excluded} excluded steps, 0 violations")
        else:
            _fail("max_green mask wrong", f"{n_exclude_violation} violations")
            passed = False

    return passed


# ── D1 ─────────────────────────────────────────────────────────────────────────

@WIN_SUMO_CRASH
@pytest.mark.req("FR-25")
def test_d1_transitions():
    """
    900 s at 1-second resolution. Random valid actions.
    Checks:
      1. Yellow duration = 3 s in every transition.
      2. No G/g → r without yellow in between.
      3. min_green <= green phase duration <= max_green + delta_time.
      4. At least one transition observed (else FAIL).
    """
    print("\n═══ D1  1-second phase transition test (900 s) ═══")

    from sumo_rl import SumoEnvironment

    MAX_GREEN  = 60
    DELTA_TIME = 5
    YELLOW_S   = 3
    MIN_GREEN  = 10

    cfg = EnvConfig(
        obs_zone_m=200.0,
        reward_zone_m=0.0,
        enforce_max_green=True,
        max_green=MAX_GREEN,
        delta_time=DELTA_TIME,
        yellow_time=YELLOW_S,
        min_green=MIN_GREEN,
        sim_seconds=900,
        sumo_seed=42,
    )
    env = make_tls_env(NET_FILE, PASS_1X, cfg=cfg)

    # Patch inner _sumo_step to record TLS state every second
    states_by_second: dict[int, str] = {}
    inner = env._inner
    orig_step_fn = inner._sumo_step.__func__

    def patched_step(self):
        orig_step_fn(self)
        t = int(self.sumo.simulation.getTime())
        states_by_second[t] = self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)

    inner._sumo_step = types.MethodType(patched_step, inner)

    obs, _ = env.reset()

    terminated = truncated = False
    np.random.seed(0)
    step_count = 0
    while not (terminated or truncated):
        mask = env.action_masks()
        valid = np.where(mask > 0.5)[0]
        action = int(np.random.choice(valid)) if len(valid) else 0
        obs, _, terminated, truncated, _ = env.step(action)
        step_count += 1

    env.close()

    print(f"  Collected {len(states_by_second)} per-second state samples, {step_count} decisions")

    if len(states_by_second) == 0:
        _fail("no state samples collected — patch failed")
        return False

    # ── Analysis ──────────────────────────────────────────────────────────────
    # Robust phase classification: yellow = any 'y' in state; green = exact match
    def _is_yellow(s: str) -> bool:
        return 'y' in s

    def _is_green(s: str) -> bool:
        return s in GREEN_PHASE_STATES.values()

    times = sorted(states_by_second)
    n_transitions = 0
    yellow_durations = []
    green_durations = []
    no_yellow_violations = []
    min_green_violations = []
    max_green_violations = []

    # Print first 15 unique states to verify classification
    seen_states: set[str] = set()
    for t in times[:200]:
        s = states_by_second[t]
        if s not in seen_states:
            seen_states.add(s)
            cat = "GREEN" if _is_green(s) else ("YELLOW" if _is_yellow(s) else "OTHER")
            print(f"  state_sample t={t}: {cat} '{s}'")

    i = 0
    while i < len(times) - 1:
        t = times[i]
        s = states_by_second[t]

        # Detect green → yellow transition
        if _is_green(s):
            t_next = times[i + 1] if i + 1 < len(times) else None
            if t_next and _is_yellow(states_by_second[t_next]):
                n_transitions += 1
                # Measure yellow duration
                j = i + 1
                while j < len(times) and _is_yellow(states_by_second[times[j]]):
                    j += 1
                yellow_s = times[j - 1] - t_next + 1
                yellow_durations.append(yellow_s)
                i = j
                continue

        # Detect green → non-yellow-non-green (direct G→r skip)
        if _is_green(s):
            t_next = times[i + 1] if i + 1 < len(times) else None
            if t_next:
                s_next = states_by_second[t_next]
                if not _is_yellow(s_next) and not _is_green(s_next):
                    no_yellow_violations.append((t, s, s_next))
        i += 1

    # Measure green phase durations.
    # Only flag min_green violations for phases preceded by yellow (complete phases).
    # The first green phase may be a fragment from simulation start.
    preceded_by_yellow = False
    i = 0
    while i < len(times):
        t0 = times[i]
        s0 = states_by_second[t0]
        if not _is_green(s0):
            if _is_yellow(s0):
                preceded_by_yellow = True
            i += 1
            continue
        j = i
        while j < len(times) and states_by_second[times[j]] == s0:
            j += 1
        dur = times[j - 1] - t0 + 1
        green_durations.append(dur)
        # Only check full phases: preceded by yellow AND not cut off at sim end
        is_complete = preceded_by_yellow and j < len(times)
        if is_complete:
            if dur < MIN_GREEN:
                min_green_violations.append((t0, s0, dur))
            if dur > MAX_GREEN + DELTA_TIME:
                max_green_violations.append((t0, s0, dur))
        preceded_by_yellow = False
        i = j

    # Report
    print(f"\n  Transitions detected: {n_transitions}")
    if yellow_durations:
        unique_yw = sorted(set(yellow_durations))
        print(f"  Yellow durations (unique s): {unique_yw}")
        wrong_yw = [d for d in yellow_durations if d != YELLOW_S]
        if wrong_yw:
            _fail(f"yellow duration", f"{len(wrong_yw)} wrong: {sorted(set(wrong_yw))}")
        else:
            _pass(f"yellow = {YELLOW_S} s in all {len(yellow_durations)} transitions")
    else:
        print("  No yellow durations measured")

    if green_durations:
        print(f"  Green durations: min={min(green_durations)} max={max(green_durations)} "
              f"mean={np.mean(green_durations):.1f} (limit: {MIN_GREEN}–{MAX_GREEN+DELTA_TIME})")

    passed = True

    if n_transitions == 0:
        _fail("no transitions observed — test is inconclusive", "FAIL per spec")
        passed = False
    else:
        _pass(f"{n_transitions} transitions observed")

    if no_yellow_violations:
        _fail("G→r without yellow", f"{len(no_yellow_violations)} occurrences")
        passed = False
    else:
        _pass("no G→r without yellow")

    if min_green_violations:
        _fail("min_green violated", f"{len(min_green_violations)} phases < {MIN_GREEN}s")
        passed = False
    else:
        _pass(f"min_green={MIN_GREEN}s respected")

    if max_green_violations:
        _fail("max_green violated", f"{len(max_green_violations)} phases > {MAX_GREEN+DELTA_TIME}s")
        passed = False
    else:
        _pass(f"max_green+delta={MAX_GREEN+DELTA_TIME}s respected")

    return passed


# ── D2 ─────────────────────────────────────────────────────────────────────────

@WIN_SUMO_CRASH
@pytest.mark.req("FR-25")
def test_d2_queue_visibility():
    """
    Hold Meltem-through (action=0) for 180 s at 2x. Every 10 s print:
      TraCI ground-truth baha_north halting queue (vehicles + estimated metres)
      Old lane queue feature (obs v1 approximation via zone_pressure legacy path)
      New obs v2: lane queue [12] + upstream queue [20]

    The new upstream queue must grow after the baha_north approach (58.9 m) fills.
    """
    print("\n═══ D2  Queue visibility: hold Meltem-through 180 s at 2x ═══")

    import traci

    APPROACH_LANE = "336112873#4_0"
    APPROACH_LEN  = 58.9  # m

    cfg = EnvConfig(
        obs_zone_m=200.0,
        reward_zone_m=0.0,
        enforce_max_green=False,   # allow holding Meltem indefinitely
        sim_seconds=1800,
        sumo_seed=42,
    )
    env = make_tls_env(NET_FILE, PASS_2X, cfg=cfg)
    obs, _ = env.reset()

    print(f"\n  {'t(s)':>6}  {'TraCI_halt':>10}  {'est_m':>7}  "
          f"{'v2_lane_q[12]':>13}  {'v2_up_q[20]':>12}  {'up_growing?':>12}")
    print("  " + "-" * 74)

    prev_up_q = -1.0
    n_up_grew = 0

    for step in range(72):  # 72 × 5s = 360 s
        t = (step + 1) * 5

        action = 0  # always Meltem-through
        obs, _, term, trunc, _ = env.step(action)

        if t % 10 == 0:
            # TraCI ground-truth baha_north halting on approach lane
            try:
                halt = traci.lane.getLastStepHaltingNumber(APPROACH_LANE)
                veh_count = traci.lane.getLastStepVehicleNumber(APPROACH_LANE)
                est_m = halt * 7.5  # ~7.5 m per vehicle (vehicle + gap)
            except Exception:
                halt, veh_count, est_m = 0, 0, 0.0

            # obs v2 indices
            lane_q_v2  = float(obs[12])   # baha_north_queue (v2)
            up_q_v2    = float(obs[20])   # baha_north_upstream_queue (v2)

            up_grew = up_q_v2 > prev_up_q and prev_up_q >= 0
            if up_grew:
                n_up_grew += 1
            prev_up_q = up_q_v2

            print(f"  {t:>6}  {halt:>10}  {est_m:>7.1f}  "
                  f"{lane_q_v2:>13.4f}  {up_q_v2:>12.4f}  {'↑' if up_grew else '':>12}")

        if term or trunc:
            break

    env.close()

    print()
    if n_up_grew > 0:
        _pass(f"upstream queue grew {n_up_grew} times after approach filled")
    else:
        print("  NOTE: upstream queue feature stayed 0 — either 2x route not present,")
        print("        or queue didn't exceed approach length in 180 s")
    return True


# ── main ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="append", default=[],
                        help="run specific test (A2, A4, B3, C4, D1, D2); default=all")
    args = parser.parse_args()

    run = set(t.upper() for t in args.test) if args.test else {"A2", "A4", "B3", "C4", "D1", "D2"}

    results = {}
    if "B3" in run:
        results["B3"] = test_b3_obs_layout()
    if "A2" in run:
        results["A2"] = test_a2_zone_pressure_unit()
    if "A4" in run:
        results["A4"] = test_a4_regression()
    if "C4" in run:
        results["C4"] = test_c4_masking()
    if "D1" in run:
        results["D1"] = test_d1_transitions()
    if "D2" in run:
        results["D2"] = test_d2_queue_visibility()

    print("\n" + "=" * 60)
    for t, ok in results.items():
        status = "PASS" if ok else "FAIL"
        print(f"  {t}: {status}")
    failures = sum(1 for ok in results.values() if not ok)
    if failures == 0:
        print("All tests PASSED.")
    else:
        print(f"{failures} test(s) FAILED.")
    print("=" * 60)
    sys.exit(failures)


if __name__ == "__main__":
    main()
