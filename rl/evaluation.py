"""
evaluation.py — single, self-checking evaluation module used by ALL eval scripts.

Design rules (consolidation after the repeated getArrivedNumber() bug):
  1. Arrivals, travel times and delay come ONLY from the SUMO tripinfo file.
     getArrivedNumber() is never used (it reports arrivals of the last SUMO
     sub-step only; env.step advances delta_time sub-steps -> ~delta_time-fold
     undercount).
  2. Controller specs carry their own additional-files (y3 / y3s programs) and
     run_episode() verifies the expected programID is active right after reset
     (fail fast if the net default program is running instead).
  3. Junction delay is measured with JunctionControlDelayTracker stepped every
     SIMULATION second (patched _sumo_step), i.e. the C5 method. flush_active()
     finalizes vehicles still blocked at sim end (e.g. trams the DQN never serves).
  4. golden_check() runs a fixed scenario at import/startup of every eval script
     and asserts against recorded golden values (fail fast).

PROVISIONAL: tram_length_m=33 is an estimate, not verified for T3 Antalya. Any
tram-dependent number is PROVISIONAL for that field only.
"""
from __future__ import annotations

import os
import sys
import types
import tempfile
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

import numpy as np

REPO_ROOT = Path(__file__).parent.parent
SUMO_DIR  = REPO_ROOT / "sumo"
NET_FILE  = str(SUMO_DIR / "osm.net.xml.gz")
ROUTE_1X  = str(SUMO_DIR / "osm.passenger.rou.xml")
ROUTE_2X  = str(SUMO_DIR / "osm.passenger.rush2x.rou.xml")
ROUTE_3X  = str(SUMO_DIR / "osm.passenger.rush3x.rou.xml")
ADD_Y3      = str(SUMO_DIR / "tls_actuated_y3.add.xml")
ADD_Y3_SKIP = str(SUMO_DIR / "tls_actuated_y3_skip.add.xml")
TIMETABLE   = str(SUMO_DIR / "tram_t3_timetable.yaml")

TARGET_TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"

# Scheduled car counts per density (for the density-aware gridlock rule).
N_SCHEDULED = {"1x": 844, "2x": 1688, "3x": 2532}
ROUTE_BY_DENSITY = {"1x": ROUTE_1X, "2x": ROUTE_2X, "3x": ROUTE_3X}

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci  # noqa: E402
from sumo_rl import SumoEnvironment  # noqa: E402

from env_config import EnvConfig  # noqa: E402
from tls_env import TLSEnv  # noqa: E402
from approach_defs import GREEN_PHASE_STATES, YELLOW_STATES  # noqa: E402
from junction_control_delay import JunctionControlDelayTracker  # noqa: E402


# ── Controller specifications ───────────────────────────────────────────────────
# kind: "fixed" (SUMO actuated program via add-file), "dqn" (MaskedDQN via TLSEnv),
#       "mp" (MaxPressureController via TLSEnv).
# obs_zone_m: env obs layout (200 -> 28-dim v2; 0 -> 22-dim sumo-rl default).
# enforce_max_green: whether the min/max-green mask is active in the env.
# masked_predict: True -> use MaskedDQN masked predict (obs-v2 layout required);
#                 False -> plain SB3 DQN predict (for the old 22-dim model).
CONTROLLER_SPECS = {
    "actuated_y3":  {"label": "actuated(y3)",      "kind": "fixed",
                     "add_file": ADD_Y3,      "program_id": "y3"},
    "actuated_y3s": {"label": "actuated(y3+skip)", "kind": "fixed",
                     "add_file": ADD_Y3_SKIP, "program_id": "y3s"},
    "maxpressure":  {"label": "Max-Pressure",      "kind": "mp",
                     "add_file": None,        "program_id": None},
    "dqn":          {"label": "pilot DQN",         "kind": "dqn",
                     "add_file": None,        "program_id": None,
                     "obs_zone_m": 200.0, "enforce_max_green": True,
                     "masked_predict": True},
    "dqn_dr_s1":    {"label": "dqn_domain_random_s1", "kind": "dqn",
                     "add_file": None,        "program_id": None,
                     "obs_zone_m": 0.0, "enforce_max_green": False,
                     "masked_predict": False},
}

# Golden regression values — actuated(y3+skip), 1x, seed 42, 08:00-09:00, w/ trams.
# Recorded from the fixed module (see golden_check). Tolerances are absolute.
# e3_mean corrected 8.75 -> 8.73: the consolidated module has deterministically
# produced 8.73 since it was introduced in commit 5c1d242 ("consolidate evaluation
# into one self-checking module"), whose own message records "car E3 8.73s (PASS)".
# The 8.75 was a stale transcription from the pre-consolidation eval scripts and
# never matched the committed module. Tolerances tightened now that the exact
# deterministic values are pinned (arrived ±0, tram ±0.05, e3 ±0.05).
GOLDEN = {
    "controller": "actuated_y3s",
    "density": "1x", "seed": 42,
    "arrived": 821,          "arrived_tol": 0,
    "tram_delay_mean": 20.65, "tram_delay_tol": 0.05,
    "e3_mean": 8.73,          "e3_tol": 0.05,
}


# ── tram route generation ───────────────────────────────────────────────────────
def generate_tram_routes(sim_start="08:00", sim_end="09:00", tram_length_m=33,
                         out_file: Optional[str] = None) -> str:
    """Generate a T3 tram route file for a fixed window. PROVISIONAL length."""
    if out_file is None:
        out_file = tempfile.mktemp(suffix="_tram.rou.xml")
    cmd = [sys.executable, str(Path(__file__).parent / "make_tram_routes.py"),
           "--sim-start", sim_start, "--sim-end", sim_end,
           "--out-file", out_file, "--provisional",
           "--tram-length", str(tram_length_m)]
    # The child prints non-ASCII text; force UTF-8 on its stdio so a non-UTF-8 locale cannot break it.
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=60,
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if r.returncode != 0:
        raise RuntimeError(f"make_tram_routes.py failed:\n{r.stderr}")
    return out_file


# ── tripinfo parsing (the ONLY source of arrivals / travel / delay) ─────────────
def parse_tripinfo(path: str) -> dict:
    """Return arrival counts and car travel/timeLoss stats from tripinfo XML."""
    empty = {"n_arrived": 0, "n_arrived_cars": 0, "n_arrived_trams": 0,
             "travel_mean": None, "travel_median": None, "travel_p95": None,
             "timeloss_sum_cars": 0.0, "car_durations": []}
    if not path or not Path(path).exists():
        return empty
    try:
        tree = ET.parse(path)
    except Exception:
        return empty
    durs, timeloss = [], 0.0
    n = ncar = ntram = 0
    for ti in tree.iter("tripinfo"):
        n += 1
        vt = (ti.get("vType", "") or "")
        vid = ti.get("id", "")
        if "tram" in vt.lower() or vid.startswith("tram"):
            ntram += 1
        else:
            ncar += 1
            durs.append(float(ti.get("duration", 0)))
            timeloss += float(ti.get("timeLoss", 0))
    return {
        "n_arrived": n, "n_arrived_cars": ncar, "n_arrived_trams": ntram,
        "travel_mean": round(float(np.mean(durs)), 2) if durs else None,
        "travel_median": round(float(np.median(durs)), 2) if durs else None,
        "travel_p95": round(float(np.percentile(durs, 95)), 2) if durs else None,
        "timeloss_sum_cars": round(timeloss, 1),
        "car_durations": durs,
    }


def _car_depart_times(route_file: str) -> dict:
    """Map car id -> scheduled depart (for backlog delay accounting)."""
    out = {}
    try:
        tree = ET.parse(route_file)
        for v in tree.getroot().findall(".//vehicle"):
            out[v.get("id")] = float(v.get("depart", 0))
    except Exception:
        pass
    return out


def verify_program(sumo, expected: str) -> str:
    """Return active programID; raise if it does not match expected."""
    active = sumo.trafficlight.getProgram(TARGET_TLS)
    if expected is not None and active != expected:
        raise RuntimeError(
            f"programID mismatch: expected '{expected}' but '{active}' is active. "
            f"Add-file not applied? (net default program is '0').")
    return active


# ── the single run_episode ──────────────────────────────────────────────────────
MW_L1_LANE = "963338738#0_1"   # meltem_west L1 (shared-lane blocking candidate)


def _install_all_red(inner, all_red_s: int, decision_mode: str = "legacy"):
    """Insert an all-red interval of all_red_s seconds after every yellow, before the next
    green, by monkeypatching the sumo-rl TrafficSignal instance (only called when all_red_s>0).
    Sequence per phase change: yellow (yellow_time) -> all-red (all_red_s, every link 'r') ->
    green. All-red counts as neither green nor yellow: the RYG is all-'r' (matches no
    GREEN_PHASE_STATES entry), so the project MaxGreenEnforcer treats it exactly like yellow
    (no green match => green timer not advanced, obs one-hot retains the last green).

    decision_mode:
      "legacy"     — the next decision lands at switch_time + delta_time; if yellow+all_red >
                     delta_time that decision is requested mid-all-red and absorbed (B behaviour).
      "green_only" — on a real phase change next_action_time is pushed to the first second of the
                     new green: switch_time + max(delta_time, yellow_time + all_red_s). sumo-rl's
                     _run_steps then runs the whole transition (yellow, all-red) with NO decision
                     requested, returning at the first green second; holds use delta_time. When
                     yellow+all_red <= delta_time (e.g. all_red=0) max()=delta_time => identical to
                     legacy (golden unaffected). Green-time accounting (enforcer min/max green,
                     tram 60 s, pTSP bound) is unchanged — counted per decision in delta_time units
                     exactly as before; only a switch step's duration is variable (semi-MDP).
                     Reward is computed at step end with the existing definition; gamma unchanged."""
    import types as _t
    ts = inner.traffic_signals[TARGET_TLS]
    ts._allred_s = int(all_red_s)
    ts._in_allred = False
    ts._allred_elapsed = 0
    ts._allred_state = "r" * len(ts.all_phases[0].state)
    ts._decision_mode = decision_mode
    _orig_update = ts.update.__func__
    def update(self):
        if getattr(self, "_in_allred", False):
            self.time_since_last_phase_change += 1
            self._allred_elapsed += 1
            if self._allred_elapsed >= self._allred_s:
                self._in_allred = False
                self.sumo.trafficlight.setRedYellowGreenState(
                    self.id, self.all_phases[self.green_phase].state)
            return
        self.time_since_last_phase_change += 1
        if self.is_yellow and self.time_since_last_phase_change == self.yellow_time:
            # begin all-red instead of green
            self.is_yellow = False
            self._in_allred = True
            self._allred_elapsed = 0
            self.sumo.trafficlight.setRedYellowGreenState(self.id, self._allred_state)
    ts.update = _t.MethodType(update, ts)
    _orig_snp = ts.set_next_phase.__func__
    def set_next_phase(self, new_phase):
        if self._decision_mode == "green_only":
            new_phase = int(new_phase)
            # mirror sumo-rl set_next_phase; a REAL switch pushes next_action_time to green onset
            if (self.green_phase == new_phase
                    or self.time_since_last_phase_change < self.yellow_time + self.min_green):
                self.sumo.trafficlight.setRedYellowGreenState(
                    self.id, self.all_phases[self.green_phase].state)
                self.next_action_time = self.env.sim_step + self.delta_time
            else:
                self.sumo.trafficlight.setRedYellowGreenState(
                    self.id, self.all_phases[self.yellow_dict[(self.green_phase, new_phase)]].state)
                self.green_phase = new_phase
                self.next_action_time = self.env.sim_step + max(
                    self.delta_time, self.yellow_time + self._allred_s)
                self.is_yellow = True
                self.time_since_last_phase_change = 0
            return
        # legacy
        if getattr(self, "_in_allred", False):
            # hold all-red; absorb the decision into the pending green phase, no early green
            self.green_phase = int(new_phase)
            self.next_action_time = self.env.sim_step + self.delta_time
            return
        return _orig_snp(self, new_phase)
    ts.set_next_phase = _t.MethodType(set_next_phase, ts)


def run_episode(controller: str, density: str, seed: int, tram_route: str,
                model=None, mp_ctrl=None, tripinfo_path: Optional[str] = None,
                sim_seconds: int = 3600,
                tram_service_mask: bool = False, tram_t_max: float = 60.0,
                max_green: int = 60, tram_force: bool = True,
                net_file_override: Optional[str] = None,
                route_file_override: Optional[str] = None,
                jcd_free_spd: Optional[dict] = None,
                obs_outgoing: bool = False,
                events_csv: Optional[str] = None,
                collision_output: Optional[str] = None,
                error_log: Optional[str] = None,
                extra_sumo_args: Optional[str] = None,
                all_red_s: int = 0,
                decision_mode: str = "legacy") -> dict:
    """Run one evaluation episode. Returns a full metrics dict (see keys below).

    tram_service_mask/tram_t_max: set True for V2 models (29-dim obs + tram mask).
    tram_force: if False, the 29-dim obs (tram-wait feature) is kept but phase 1 is NOT
    forced (the "mask off, feature on" evaluation for stage-2 models).
    max_green: masking design parameter (affects the env enforcer + obs
    time_in_phase_norm scaling for DQN; for fixed_ts controllers it has no effect —
    their maxDur lives in the add-file).
    """
    if controller not in CONTROLLER_SPECS:
        raise ValueError(f"unknown controller '{controller}'")
    spec = CONTROLLER_SPECS[controller]
    route_file = route_file_override or ROUTE_BY_DENSITY[density]
    _net = net_file_override or NET_FILE

    # tripinfo is mandatory (it is the only arrivals source). Create a temp one
    # if the caller did not ask to keep it.
    _own_trip = False
    if tripinfo_path is None:
        tripinfo_path = tempfile.mktemp(suffix="_trip.xml")
        _own_trip = True

    extra = [f"--tripinfo-output {tripinfo_path}"]
    if spec["add_file"]:
        extra.append(f"--additional-files {spec['add_file']}")
    # Output-only SUMO logging (no dynamics change): collision + error/warning log.
    if collision_output:
        extra.append(f"--collision-output {collision_output}")
    if error_log:
        extra.append(f"--error-log {error_log}")
    if extra_sumo_args:  # diagnostic/audit-only SUMO options (default None -> unchanged)
        extra.append(extra_sumo_args)
    extra_cmd = " ".join(extra)
    # Per-step event capture (collisions, teleport starts) — only when events_csv is set.
    _events: list = []

    fixed_ts = spec["kind"] == "fixed"

    if fixed_ts:
        env = SumoEnvironment(
            net_file=_net, route_file=f"{route_file},{tram_route}",
            use_gui=False, num_seconds=sim_seconds, delta_time=5,
            yellow_time=3, min_green=10, single_agent=True, sumo_seed=seed,
            sumo_warnings=False, add_system_info=True, add_per_agent_info=False,
            fixed_ts=True, additional_sumo_cmd=extra_cmd,
        )
        env.ts_ids = [TARGET_TLS]
        env.observations = {TARGET_TLS: None}
        env.rewards = {TARGET_TLS: None}
        inner = env
    else:
        ozm = float(spec.get("obs_zone_m", 200.0))
        emg = bool(spec.get("enforce_max_green", True))
        cfg = EnvConfig(
            obs_zone_m=ozm, reward_zone_m=ozm,
            enforce_max_green=emg, max_green=max_green, min_green=10,
            yellow_time=3, delta_time=5, sim_seconds=sim_seconds,
            sumo_seed=seed, use_trams=False,
            tram_service_mask=tram_service_mask, tram_t_max=tram_t_max,
            obs_outgoing=obs_outgoing,  # stage 4: 38-dim obs for outgoing-lane models
        )
        env = TLSEnv(net_file=_net, route_file=route_file, cfg=cfg,
                     tram_route_file=tram_route)
        env._inner.additional_sumo_cmd = extra_cmd
        inner = env._inner

    # Patch inner _sumo_step to step the JCD tracker + phase counter EVERY sim sec.
    jcd = None
    sim_time = 0.0
    phase_secs = {0: 0, 1: 0, 2: 0}
    yellow_secs = 0
    # meltem_west L1 shared-lane blocking: seconds phase-0 is green, and of those,
    # seconds L1 has a halting vehicle (blocked despite its serving phase being green).
    mw_l1 = {"p0_green_secs": 0, "l1_blocked_secs": 0}
    orig_step = inner._sumo_step.__func__
    def _patched(self):
        nonlocal sim_time, yellow_secs
        orig_step(self)
        sim_time = float(self.sumo.simulation.getTime())
        if jcd is not None:
            jcd.step(sim_time)
        try:
            st = self.sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
            matched = False
            for idx, pstate in GREEN_PHASE_STATES.items():
                if st == pstate:
                    phase_secs[idx] += 1
                    matched = True
                    if idx == 0:
                        mw_l1["p0_green_secs"] += 1
                        try:
                            if self.sumo.lane.getLastStepHaltingNumber(MW_L1_LANE) > 0:
                                mw_l1["l1_blocked_secs"] += 1
                        except Exception:
                            pass
                    break
            if not matched and ("y" in st or "Y" in st):
                yellow_secs += 1
        except Exception:
            pass
        # ── optional persistent event log (collisions + teleport starts) ──────────
        if events_csv is not None:
            try:
                sumo = self.sumo
                stt = sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
                ph = next((i for i, p in GREEN_PHASE_STATES.items() if stt == p), -1)
                def _vget(fn, vid, d=""):
                    try:
                        return fn(vid)
                    except Exception:
                        return d
                for c in sumo.simulation.getCollisions():
                    _events.append({
                        "time": sim_time, "event": "collision",
                        "collider": getattr(c, "collider", ""), "victim": getattr(c, "victim", ""),
                        "collider_type": _vget(sumo.vehicle.getTypeID, getattr(c, "collider", "")),
                        "victim_type": _vget(sumo.vehicle.getTypeID, getattr(c, "victim", "")),
                        "lane": getattr(c, "lane", ""), "pos": getattr(c, "pos", ""),
                        "collider_speed": _vget(sumo.vehicle.getSpeed, getattr(c, "collider", "")),
                        "victim_speed": _vget(sumo.vehicle.getSpeed, getattr(c, "victim", "")),
                        "collision_type": getattr(c, "type", getattr(c, "collisionType", "")),
                        "tls_state": stt, "phase_idx": ph,
                    })
                for vid in sumo.simulation.getStartingTeleportIDList():
                    _events.append({
                        "time": sim_time, "event": "teleport_start", "collider": vid, "victim": "",
                        "collider_type": _vget(sumo.vehicle.getTypeID, vid), "victim_type": "",
                        "lane": _vget(sumo.vehicle.getLaneID, vid), "pos": _vget(sumo.vehicle.getLanePosition, vid),
                        "collider_speed": _vget(sumo.vehicle.getSpeed, vid), "victim_speed": "",
                        "collision_type": "", "tls_state": stt, "phase_idx": ph,
                    })
            except Exception:
                pass
    inner._sumo_step = types.MethodType(_patched, inner)

    obs, info = env.reset()
    if all_red_s and not fixed_ts:
        _install_all_red(inner, all_red_s, decision_mode)
    jcd = JunctionControlDelayTracker(inner.sumo, lane_free_spd=jcd_free_spd)
    verify_program(inner.sumo, spec["program_id"])  # fail fast
    if spec["kind"] == "mp" and mp_ctrl is not None:
        mp_ctrl.reset()

    masked_steps = total_steps = invalid_actions = 0
    done = False
    while not done:
        if spec["kind"] == "dqn" and model is not None:
            if spec.get("masked_predict", True):
                action, _ = model.predict(obs, deterministic=True,
                                          apply_tram_force=tram_force)
            else:
                action, _ = model.predict(obs, deterministic=True)
            action = int(action)
            if spec.get("masked_predict", True):
                # masked models: measure masking against the env mask (obs-v2 layout)
                mask = env.action_masks()
                if mask[action] < 0.5:
                    invalid_actions += 1
                if np.any(mask < 0.5):
                    masked_steps += 1
        elif spec["kind"] == "mp" and mp_ctrl is not None:
            action = mp_ctrl.select_action()
        else:
            action = 0
        obs, _, term, trunc, info = env.step(action)
        if spec["kind"] == "mp" and mp_ctrl is not None:
            mp_ctrl.after_step()
        total_steps += 1
        done = term or trunc

    # Persist the per-episode event log (output only; empty file with header if no events).
    if events_csv is not None:
        import csv as _csv
        _cols = ["time", "event", "collider", "victim", "collider_type", "victim_type",
                 "lane", "pos", "collider_speed", "victim_speed", "collision_type",
                 "tls_state", "phase_idx"]
        with open(events_csv, "w", newline="") as _f:
            _w = _csv.DictWriter(_f, fieldnames=_cols)
            _w.writeheader()
            _w.writerows(_events)

    # End-of-episode state BEFORE close.
    try:
        n_in_net = inner.sumo.vehicle.getIDCount()
        min_expected = inner.sumo.simulation.getMinExpectedNumber()
        backlog = max(0, min_expected - n_in_net)
        # timeLoss of unfinished (in-net) cars
        innet_timeloss = 0.0
        for v in inner.sumo.vehicle.getIDList():
            try:
                if "tram" in inner.sumo.vehicle.getTypeID(v).lower() or v.startswith("tram"):
                    continue
                innet_timeloss += inner.sumo.vehicle.getTimeLoss(v)
            except Exception:
                pass
        pending_ids = list(inner.sumo.simulation.getPendingVehicles())
    except Exception:
        n_in_net, backlog, innet_timeloss, pending_ids = 0, 0, 0.0, []

    jcd.flush_active(sim_time)
    tram = jcd.summary().get("trams", {})
    cars_jcd = jcd.summary().get("cars", {})
    # S3 decomposition: junction-zone control delay of COMPLETED cars (JCD entries
    # that are not incomplete) — used to split completed-trip delay into zone vs rest.
    zone_delay_completed = 0.0
    for r_ in jcd.results():
        if (not r_.get("is_tram")) and (not r_.get("incomplete")):
            zone_delay_completed += r_.get("control_delay_s", 0.0)
    env.close()

    tr = parse_tripinfo(tripinfo_path)
    if _own_trip:
        try: os.unlink(tripinfo_path)
        except OSError: pass

    n_arrived = tr["n_arrived"]
    n_arrived_cars = tr["n_arrived_cars"]
    n_sched = N_SCHEDULED.get(density, 844)
    departed = n_arrived + n_in_net

    # total delay including unfinished (in-net timeLoss) and backlog (waited since depart)
    departs = _car_depart_times(route_file)
    backlog_delay = 0.0
    for vid in pending_ids:
        if vid.startswith("tram"):
            continue
        backlog_delay += max(0.0, sim_seconds - departs.get(vid, sim_seconds))
    total_delay = round(tr["timeloss_sum_cars"] + innet_timeloss + backlog_delay, 1)
    # S3 components (sum to total_delay): a=zone-completed, b=elsewhere-completed,
    # c=unfinished (in-net), d=insertion backlog.
    delay_zone_completed = round(zone_delay_completed, 1)
    delay_elsewhere_completed = round(max(0.0, tr["timeloss_sum_cars"] - zone_delay_completed), 1)
    delay_unfinished = round(innet_timeloss, 1)
    delay_backlog = round(backlog_delay, 1)

    # density-aware gridlock rule
    if density == "3x":
        gridlock = (n_arrived_cars < 2300) or (n_in_net > 300)
        rule = "3x: arrived_cars<2300 OR in_net>300"
    else:
        gridlock = (n_arrived_cars < 0.7 * n_sched) or (n_in_net > 300)
        rule = f"1x: arrived_cars<{0.7*n_sched:.0f} OR in_net>300"

    green_total = sum(phase_secs.values()) or 1

    def _r(x):
        return round(float(x), 2) if x is not None and x == x else None

    return {
        "controller": controller, "label": spec["label"],
        "density": density, "seed": seed,
        "n_scheduled_cars": n_sched,
        "n_departed": departed,
        "n_arrived": n_arrived, "n_arrived_cars": n_arrived_cars,
        "n_arrived_trams": tr["n_arrived_trams"],
        "n_in_net": n_in_net, "backlog": backlog,
        "gridlock": bool(gridlock), "gridlock_rule": rule,
        # E3 = junction control delay for CARS (C5 method)
        "e3_mean": _r(cars_jcd.get("mean")), "e3_median": _r(cars_jcd.get("median")),
        "e3_p95": _r(cars_jcd.get("p95")),
        "travel_mean": tr["travel_mean"], "travel_median": tr["travel_median"],
        "travel_p95": tr["travel_p95"],
        "total_delay_s": total_delay,
        "delay_zone_completed": delay_zone_completed,
        "delay_elsewhere_completed": delay_elsewhere_completed,
        "delay_unfinished": delay_unfinished,
        "delay_backlog": delay_backlog,
        # tram junction control delay
        "tram_n": tram.get("n", 0),
        "tram_delay_mean": _r(tram.get("mean")), "tram_delay_median": _r(tram.get("median")),
        "tram_delay_max": _r(tram.get("p95")), "tram_pct_stopped": _r(tram.get("pct_stopped")),
        "tram_wait_mean": _r(tram.get("mean_wait")),
        # green phase share (measured every sim second)
        "phase_0_share": round(phase_secs[0] / green_total, 3),
        "phase_1_share": round(phase_secs[1] / green_total, 3),
        "phase_2_share": round(phase_secs[2] / green_total, 3),
        "phase_secs": dict(phase_secs), "yellow_secs": yellow_secs,
        "mw_l1_blocked_frac": round(mw_l1["l1_blocked_secs"] / mw_l1["p0_green_secs"], 3)
                              if mw_l1["p0_green_secs"] else None,
        "masked_steps": masked_steps, "total_steps": total_steps,
        "invalid_actions": invalid_actions,
    }


# ── golden regression (fail fast) ───────────────────────────────────────────────
_GOLDEN_CACHE = {"ran": False, "ok": False}

def golden_check(verbose: bool = True, force: bool = False) -> dict:
    """Run the recorded golden scenario and assert. Raise on mismatch."""
    if _GOLDEN_CACHE["ran"] and not force:
        return _GOLDEN_CACHE
    g = GOLDEN
    tram = generate_tram_routes("08:00", "09:00")
    r = run_episode(g["controller"], g["density"], g["seed"], tram)
    checks = [
        ("arrived", r["n_arrived"], g["arrived"], g["arrived_tol"]),
        ("tram_delay_mean", r["tram_delay_mean"], g["tram_delay_mean"], g["tram_delay_tol"]),
        ("e3_mean", r["e3_mean"], g["e3_mean"], g["e3_tol"]),
    ]
    fails = []
    if verbose:
        print("── GOLDEN regression: actuated(y3+skip), 1x, seed 42, 08:00-09:00, w/ trams ──")
        print(f"  {'metric':<18}{'got':>10}{'golden':>10}{'tol':>7}   status")
    for name, got, exp, tol in checks:
        ok = got is not None and abs(got - exp) <= tol
        if not ok:
            fails.append((name, got, exp, tol))
        if verbose:
            print(f"  {name:<18}{str(got):>10}{exp:>10}{tol:>7}   {'PASS' if ok else 'FAIL'}")
    try: os.unlink(tram)
    except OSError: pass
    _GOLDEN_CACHE.update(ran=True, ok=(not fails))
    if fails:
        raise AssertionError(f"GOLDEN regression FAILED: {fails}")
    if verbose:
        print("  GOLDEN: PASS\n")
    return _GOLDEN_CACHE


if __name__ == "__main__":
    golden_check(verbose=True, force=True)
