"""
eval_e.py — E1 spillback check, E2 unserved demand, E3 robust 200m zone delay.

Three controllers: DQN(y3), act(y3+skip), act(y3)
Densities: 1x / 2x / 3x
Seeds: 42–51 (10 seeds)

E1  Per approach lane: max queue length (m), p95 queue length (m), fraction of
    sim time queue reached the upstream end of the lane.

E2  At episode end: insertion backlog (pending), vehicles still in network,
    vehicles that teleported during the episode.

E3  Robust 200 m zone delay: per-vehicle time from zone entry (200 m upstream
    of stop line, tracked across edge boundaries) to stop-line crossing.
    Includes vehicles still in zone at episode end (flagged incomplete).
    Reports mean / median / p95 (s), incomplete count and fraction, paired
    DQN−act+skip with 95% CI and p-values at each density.

Results saved to rl/results/e_results.csv.
"""

import os, sys, types, tempfile, csv, xml.etree.ElementTree as ET
from pathlib import Path
from dataclasses import dataclass, field
import numpy as np
from scipy import stats as spstats

sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
from stable_baselines3 import DQN
from sumo_rl import SumoEnvironment

REPO_ROOT   = Path(__file__).parent.parent
NET_FILE    = str(REPO_ROOT / "sumo" / "osm.net.xml.gz")
ADD_Y3      = str(REPO_ROOT / "sumo" / "tls_actuated_y3.add.xml")
ADD_Y3S     = str(REPO_ROOT / "sumo" / "tls_actuated_y3_skip.add.xml")
PASS_ROUTE  = str(REPO_ROOT / "sumo" / "osm.passenger.rou.xml")
PASS_2X     = str(REPO_ROOT / "sumo" / "osm.passenger.rush2x.rou.xml")
PASS_3X     = str(REPO_ROOT / "sumo" / "osm.passenger.rush3x.rou.xml")
MODEL_PATH  = str(Path(__file__).parent / "models" / "dqn_domain_random_s1.zip")
CSV_OUT     = Path(__file__).parent / "results" / "e_results.csv"
TARGET_TLS  = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
SIM_SECS    = 3600

DENSITY_ROUTES = {"1x": PASS_ROUTE, "2x": PASS_2X, "3x": PASS_3X}
ALL_SEEDS = list(range(42, 52))

CONTROLLERS = {
    "dqn_y3":    {"fixed_ts": False, "yellow_time": 3, "add_file": None},
    "act_y3skip":{"fixed_ts": True,  "yellow_time": 3, "add_file": ADD_Y3S},
    "act_y3":    {"fixed_ts": True,  "yellow_time": 3, "add_file": ADD_Y3},
}

# ── E1: approach lane metadata ─────────────────────────────────────────────────
# Canonical names from approach_defs.py (F1 rename: A_baha_w→baha_north,
# B_meltem→meltem_east, C_baha_e→baha_south, D_akdeniz→meltem_west).
# Lengths from sumolib (verified).
APPROACH_LANES_E1 = {
    "baha_north":  {"lanes": ["336112873#4_0"],                           "length": 58.9},
    "meltem_east": {"lanes": ["91763916#5_0","91763916#5_1","91763916#5_2"], "length": 145.5},
    "baha_south":  {"lanes": ["91763930#2_0"],                            "length": 130.1},
    "meltem_west": {"lanes": ["963338738#0_0","963338738#0_1"],           "length": 208.2},
}

# ── E3: 200 m zone definitions ──────────────────────────────────────────────────
# For each approach group:
#   approach_lanes: set of lane ids (stop-line crossing detected when vehicle leaves these)
#   approach_edge: the edge id (used for route checks)
#   approach_length: length in m
#   speed: m/s (free-flow)
#   upstream: {edge_id: min_position}  vehicle on edge is in zone if pos >= min_position
# Free-flow time across the 200 m zone = 200 / speed = 7.194 s for all car approaches.

_FF200 = 200.0 / 27.8  # 7.194 s

ZONE_DEFS = {
    "baha_north": {
        "approach_lanes": {"336112873#4_0"},
        "approach_edge":  "336112873#4",
        "approach_length": 58.9,
        "speed": 27.8,
        "upstream": {
            "336112873#3": 0.0,                         # 109.64 m, all in zone
            "91763900#0":  max(0.0, 196.15 - 141.1),   # 55.05 m
            "91763930#6":  0.0,                         # 58.68 m, all in zone
        },
    },
    "meltem_east": {
        "approach_lanes": {"91763916#5_0","91763916#5_1","91763916#5_2"},
        "approach_edge":  "91763916#5",
        "approach_length": 145.5,
        "speed": 27.8,
        "upstream": {
            "662641801#3": max(0.0, 185.33 - 54.5),    # 130.83 m
            "91763916#3":  max(0.0, 165.49 - 54.5),    # 110.99 m
        },
    },
    "baha_south": {
        "approach_lanes": {"91763930#2_0"},
        "approach_edge":  "91763930#2",
        "approach_length": 130.1,
        "speed": 27.8,
        "upstream": {
            "336128150":   max(0.0, 112.43 - 69.9),    # 42.53 m
            "91763930#1":  0.0,                         # 2.43 m, all in zone
        },
    },
    "meltem_west": {
        "approach_lanes": {"963338738#0_0","963338738#0_1"},
        "approach_edge":  "963338738#0",
        "approach_length": 208.2,
        "speed": 27.8,
        "upstream": {},   # zone starts at pos 8.2 m within approach lane
        "approach_zone_start_pos": 208.2 - 200.0,     # 8.2 m
    },
}


# ── E1 Queue Tracker ────────────────────────────────────────────────────────────

class QueueTracker:
    """Per-step queue length for each approach lane."""

    def __init__(self, sumo_client):
        self._sumo = sumo_client
        # per lane: list of per-step queue lengths in metres
        self._queues: dict[str, list[float]] = {}
        for grp, meta in APPROACH_LANES_E1.items():
            for lane in meta["lanes"]:
                self._queues[lane] = []

    def step(self) -> None:
        for lane_id, q_list in self._queues.items():
            vids = self._sumo.lane.getLastStepVehicleIDs(lane_id)
            stopped = []
            for vid in vids:
                try:
                    if self._sumo.vehicle.getSpeed(vid) < 0.3:
                        stopped.append(self._sumo.vehicle.getLanePosition(vid))
                except Exception:
                    pass
            if stopped:
                lane_len = APPROACH_LANES_E1[next(
                    g for g, m in APPROACH_LANES_E1.items() if lane_id in m["lanes"]
                )]["length"]
                q_list.append(lane_len - min(stopped))
            else:
                q_list.append(0.0)

    def summary(self) -> dict:
        out = {}
        for grp, meta in APPROACH_LANES_E1.items():
            lane_len = meta["length"]
            # aggregate across lanes within group (per-step max across lanes)
            n_steps = max((len(self._queues[l]) for l in meta["lanes"]), default=0)
            if n_steps == 0:
                out[grp] = {"max_m": 0.0, "p95_m": 0.0, "pct_full": 0.0}
                continue
            step_max = []
            for s in range(n_steps):
                lane_qs = [self._queues[l][s] for l in meta["lanes"]
                           if s < len(self._queues[l])]
                step_max.append(max(lane_qs) if lane_qs else 0.0)
            arr = np.array(step_max)
            p95 = float(np.percentile(arr, 95))
            pct_full = float(np.mean(arr >= lane_len * 0.9))
            out[grp] = {
                "max_m": float(np.max(arr)),
                "p95_m": p95,
                "pct_full": round(pct_full * 100, 2),
            }
        return out


# ── E3 Robust 200 m Delay Tracker ───────────────────────────────────────────────

@dataclass
class _ZoneEntry:
    approach: str
    entry_time: float
    on_approach: bool = False   # True once vehicle reached the approach lane

class RobustDelayTracker:
    """
    Track per-vehicle delay from 200 m upstream of each stop line to stop-line crossing.

    Zone entry:
      - Vehicle appears on an upstream edge at position >= min_position → in zone
      - Vehicle appears on the approach lane → in zone (from position 0 for short
        approaches, from position approach_zone_start_pos for long ones)

    Zone exit: vehicle leaves the approach lane heading toward the junction.

    Partial: vehicle still on approach lane at end of simulation.
    """

    def __init__(self, sumo_client):
        self._sumo = sumo_client
        # vid -> list of _ZoneEntry (one per approach group the vehicle is tracking)
        self._active: dict[str, _ZoneEntry] = {}
        self._results: list[dict] = []
        # cache: vid -> set of edge ids in route
        self._route_cache: dict[str, set[str]] = {}
        # all upstream edges across all zones
        self._upstream_edges: dict[str, str] = {}   # edge_id -> approach name
        for approach, zdef in ZONE_DEFS.items():
            for eid in zdef["upstream"]:
                self._upstream_edges[eid] = approach
        self._approach_to_zone: dict[str, str] = {
            zdef["approach_edge"]: approach
            for approach, zdef in ZONE_DEFS.items()
        }

    def _get_route_edges(self, vid: str) -> set[str]:
        if vid not in self._route_cache:
            try:
                self._route_cache[vid] = set(self._sumo.vehicle.getRoute(vid))
            except Exception:
                self._route_cache[vid] = set()
        return self._route_cache[vid]

    def step(self, t: float) -> None:
        currently_on_approach: dict[str, set[str]] = {a: set() for a in ZONE_DEFS}

        # Check approach lanes
        for approach, zdef in ZONE_DEFS.items():
            zone_start = zdef.get("approach_zone_start_pos", 0.0)
            for lane_id in zdef["approach_lanes"]:
                for vid in self._sumo.lane.getLastStepVehicleIDs(lane_id):
                    try:
                        pos = self._sumo.vehicle.getLanePosition(vid)
                    except Exception:
                        pos = 0.0
                    if pos >= zone_start:
                        currently_on_approach[approach].add(vid)
                        if vid not in self._active:
                            self._active[vid] = _ZoneEntry(
                                approach=approach, entry_time=t, on_approach=True
                            )
                        else:
                            self._active[vid].on_approach = True

        # Check upstream edges
        for edge_id, approach in self._upstream_edges.items():
            zdef = ZONE_DEFS[approach]
            min_pos = zdef["upstream"][edge_id]
            try:
                lane_id = edge_id + "_0"
                vids = self._sumo.lane.getLastStepVehicleIDs(lane_id)
            except Exception:
                continue
            for vid in vids:
                if vid in self._active:
                    continue   # already in zone
                try:
                    pos = self._sumo.vehicle.getLanePosition(vid)
                except Exception:
                    continue
                if pos < min_pos:
                    continue
                # Check the vehicle is actually heading toward this approach
                route_edges = self._get_route_edges(vid)
                if zdef["approach_edge"] not in route_edges:
                    continue
                self._active[vid] = _ZoneEntry(
                    approach=approach, entry_time=t, on_approach=False
                )

        # Detect vehicles that left the approach lane (crossed stop line)
        on_approach_all: set[str] = set()
        for s in currently_on_approach.values():
            on_approach_all |= s

        crossed = [vid for vid, entry in self._active.items()
                   if entry.on_approach and vid not in on_approach_all]
        for vid in crossed:
            entry = self._active.pop(vid)
            time_in_zone = t - entry.entry_time
            delay = max(0.0, time_in_zone - _FF200)
            self._results.append({
                "approach": entry.approach,
                "vid": vid,
                "time_in_zone_s": round(time_in_zone, 1),
                "delay_s": round(delay, 1),
                "incomplete": False,
            })

    def flush_incomplete(self, t_end: float) -> None:
        """Call at episode end to record vehicles still in zone."""
        for vid, entry in list(self._active.items()):
            if not entry.on_approach:
                continue   # still on upstream edge, don't know if they'll make it
            time_in_zone = t_end - entry.entry_time
            delay = max(0.0, time_in_zone - _FF200)
            self._results.append({
                "approach": entry.approach,
                "vid": vid,
                "time_in_zone_s": round(time_in_zone, 1),
                "delay_s": round(delay, 1),
                "incomplete": True,
            })

    def summary_by_approach(self) -> dict:
        out = {}
        for approach in ZONE_DEFS:
            rows = [r for r in self._results if r["approach"] == approach]
            if not rows:
                out[approach] = {"n": 0, "n_incomplete": 0, "mean": float("nan"),
                                 "median": float("nan"), "p95": float("nan")}
                continue
            delays = [r["delay_s"] for r in rows]
            n_inc = sum(1 for r in rows if r["incomplete"])
            srt = sorted(delays)
            out[approach] = {
                "n": len(rows),
                "n_incomplete": n_inc,
                "mean": round(float(np.mean(delays)), 2),
                "median": round(float(np.median(delays)), 2),
                "p95": round(float(np.percentile(delays, 95)), 2),
            }
        return out

    def summary_overall(self) -> dict:
        """Aggregate across all car approaches."""
        rows = [r for r in self._results]
        if not rows:
            return {"n": 0, "n_incomplete": 0, "mean": float("nan"),
                    "median": float("nan"), "p95": float("nan")}
        delays = [r["delay_s"] for r in rows]
        n_inc = sum(1 for r in rows if r["incomplete"])
        srt = sorted(delays)
        return {
            "n": len(rows),
            "n_incomplete": n_inc,
            "pct_incomplete": round(100 * n_inc / len(rows), 1),
            "mean": round(float(np.mean(delays)), 2),
            "median": round(float(np.median(delays)), 2),
            "p95": round(float(np.percentile(delays, 95)), 2),
        }


# ── Environment builder ──────────────────────────────────────────────────────────

def _build_env(cfg, route_file, sumo_seed, trip_file):
    extra = f"--tripinfo-output {trip_file}"
    if cfg["add_file"]:
        extra += f" --additional-files {cfg['add_file']}"
    env = SumoEnvironment(
        net_file=NET_FILE, route_file=route_file,
        use_gui=False, num_seconds=SIM_SECS, delta_time=5,
        single_agent=True, fixed_ts=cfg["fixed_ts"], reward_fn="pressure",
        min_green=10, sumo_warnings=False,
        add_system_info=True, add_per_agent_info=False,
        sumo_seed=sumo_seed, yellow_time=cfg["yellow_time"],
        additional_sumo_cmd=extra,
    )
    env.ts_ids = [TARGET_TLS]
    env.observations = {TARGET_TLS: None}
    env.rewards = {TARGET_TLS: None}
    return env


# ── Single run ───────────────────────────────────────────────────────────────────

def run_one(ctrl: str, cfg: dict, route_file: str, sumo_seed: int, model) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tf:
        trip_file = tf.name

    env = _build_env(cfg, route_file, sumo_seed, trip_file)

    queue_tracker   = None
    robust_tracker  = None
    n_teleports     = 0
    t_now           = 0.0

    orig = env._sumo_step.__func__
    def patched_step(self):
        nonlocal n_teleports, t_now
        orig(self)
        t_now = float(self.sumo.simulation.getTime())
        n_teleports += int(self.sumo.simulation.getStartingTeleportNumber())
        if queue_tracker is not None:
            queue_tracker.step()
        if robust_tracker is not None:
            robust_tracker.step(t_now)
    env._sumo_step = types.MethodType(patched_step, env)

    obs, _ = env.reset()
    queue_tracker  = QueueTracker(env.sumo)
    robust_tracker = RobustDelayTracker(env.sumo)

    done = False
    while not done:
        if cfg["fixed_ts"] or model is None:
            action = 0
        else:
            action, _ = model.predict(obs, deterministic=True)
            action = int(action)
        obs, _, term, trunc, _ = env.step(action)
        done = term or trunc

    # E2: query at episode end
    try:
        n_in_net  = env.sumo.vehicle.getIDCount()
        n_pending = max(0, env.sumo.simulation.getMinExpectedNumber() - n_in_net)
    except Exception:
        n_in_net, n_pending = 0, 0

    robust_tracker.flush_incomplete(t_now)
    env.close()

    # E1 summary
    e1 = queue_tracker.summary()

    # E3 summary
    e3_overall = robust_tracker.summary_overall()
    e3_by_appr = robust_tracker.summary_by_approach()

    # E2: parse tripinfo
    n_arrived = 0
    n_trip_teleport = 0
    try:
        tree = ET.parse(trip_file)
        for trip in tree.getroot().iter("tripinfo"):
            n_arrived += 1
            if int(trip.attrib.get("rerouteNo", 0)) > 0:
                n_trip_teleport += 1
    except Exception:
        pass
    try:
        os.unlink(trip_file)
    except OSError:
        pass

    return {
        "ctrl": ctrl, "seed": sumo_seed,
        # E1
        "e1": e1,
        # E2
        "n_arrived": n_arrived,
        "n_teleport_events": n_teleports,
        "n_trip_teleport": n_trip_teleport,
        "n_in_net_end": n_in_net,
        "n_pending_end": n_pending,
        # E3
        "e3": e3_overall,
        "e3_by_appr": e3_by_appr,
    }


# ── Statistics helpers ───────────────────────────────────────────────────────────

def _ci(a: np.ndarray, b: np.ndarray):
    diffs = a - b
    n = len(diffs)
    mean_d = float(np.mean(diffs))
    se = float(np.std(diffs, ddof=1) / np.sqrt(n))
    lo, hi = mean_d - 1.96 * se, mean_d + 1.96 * se
    _, tp = spstats.ttest_rel(a, b)
    _, wp = spstats.wilcoxon(diffs) if n >= 10 else (None, float("nan"))
    return mean_d, lo, hi, tp, wp


# ── Main ─────────────────────────────────────────────────────────────────────────

def main():
    model = DQN.load(MODEL_PATH) if Path(MODEL_PATH).exists() else None
    if model is None:
        print(f"ERROR: model not found: {MODEL_PATH}"); sys.exit(1)

    # Resume from existing CSV
    existing: dict[tuple, dict] = {}
    if CSV_OUT.exists():
        with open(CSV_OUT) as f:
            for row in csv.DictReader(f):
                key = (row["ctrl"], row["density"], int(row["seed"]))
                existing[key] = row
        print(f"Resuming: loaded {len(existing)} existing rows")

    all_results: dict[tuple, dict] = {}
    new_rows: list[dict] = []

    for density, route in DENSITY_ROUTES.items():
        for ctrl, cfg in CONTROLLERS.items():
            for seed in ALL_SEEDS:
                key = (ctrl, density, seed)
                if key in existing:
                    all_results[key] = existing[key]
                    continue
                m = model if not cfg["fixed_ts"] else None
                print(f"  {ctrl}/{density}/seed{seed}...", end=" ", flush=True)
                r = run_one(ctrl, cfg, route, seed, m)
                r["density"] = density
                all_results[key] = r
                new_rows.append(r)
                e3 = r["e3"]
                print(f"n={e3['n']}  mean={e3['mean']:.1f}s  inc={e3['n_incomplete']}  "
                      f"tel={r['n_teleport_events']}  end_net={r['n_in_net_end']}")

    _save_csv(new_rows)

    # ── Print results ──────────────────────────────────────────────────────────────

    print("\n" + "="*78)
    print("E1 — Approach lane spillback (mean over 10 seeds)")
    print("="*78)
    print(f"  {'Approach':<12} {'Density':<8} {'Controller':<14} "
          f"{'max Q (m)':>9} {'p95 Q (m)':>9} {'%time full':>10}")
    print("  " + "-"*63)
    for density in ["1x","2x","3x"]:
        for approach in ["A_baha_w","B_meltem","C_baha_e","D_akdeniz"]:
            lane_len = APPROACH_LANES_E1[approach]["length"]
            for ctrl in ["dqn_y3","act_y3skip","act_y3"]:
                rows = [all_results[(ctrl, density, s)] for s in ALL_SEEDS
                        if (ctrl, density, s) in all_results]
                if not rows:
                    continue
                # rows may be original dicts or loaded strings
                def _e1v(r, k):
                    if isinstance(r.get("e1"), dict):
                        return r["e1"].get(approach, {}).get(k, float("nan"))
                    # loaded from CSV string
                    col = f"e1_{approach}_{k}"
                    v = r.get(col, "nan")
                    return float(v) if v not in ("nan","") else float("nan")
                max_q  = np.nanmean([_e1v(r,"max_m")   for r in rows])
                p95_q  = np.nanmean([_e1v(r,"p95_m")   for r in rows])
                pct_f  = np.nanmean([_e1v(r,"pct_full") for r in rows])
                print(f"  {approach:<12} {density:<8} {ctrl:<14} "
                      f"{max_q:>9.1f} {p95_q:>9.1f} {pct_f:>9.1f}%  (lane={lane_len:.0f}m)")

    print("\n" + "="*78)
    print("E2 — Unserved demand at episode end (mean over 10 seeds)")
    print("="*78)
    print(f"  {'Ctrl':<14} {'Density':<8} {'Arrived':>8} {'Teleport':>9} "
          f"{'In net end':>11} {'Pending':>8}")
    print("  " + "-"*60)
    for density in ["1x","2x","3x"]:
        for ctrl in ["dqn_y3","act_y3skip","act_y3"]:
            rows = [all_results[(ctrl, density, s)] for s in ALL_SEEDS
                    if (ctrl, density, s) in all_results]
            if not rows:
                continue
            def _v(r, k):
                v = r.get(k, float("nan"))
                return float(v) if str(v) not in ("nan","") else float("nan")
            arr = np.nanmean([_v(r,"n_arrived")       for r in rows])
            tel = np.nanmean([_v(r,"n_teleport_events") for r in rows])
            ine = np.nanmean([_v(r,"n_in_net_end")    for r in rows])
            pen = np.nanmean([_v(r,"n_pending_end")   for r in rows])
            print(f"  {ctrl:<14} {density:<8} {arr:>8.0f} {tel:>9.1f} "
                  f"{ine:>11.0f} {pen:>8.0f}")

    print("\n" + "="*78)
    print("E3 — Robust 200 m zone delay (mean over 10 seeds), all car approaches combined")
    print("="*78)
    print(f"  {'Ctrl':<14} {'Den':<4} {'n':>5} {'%inc':>5} "
          f"{'mean(s)':>8} {'med(s)':>7} {'p95(s)':>7}")
    print("  " + "-"*55)
    for density in ["1x","2x","3x"]:
        for ctrl in ["dqn_y3","act_y3skip","act_y3"]:
            rows = [all_results[(ctrl, density, s)] for s in ALL_SEEDS
                    if (ctrl, density, s) in all_results]
            if not rows:
                continue
            def _e3v(r, k):
                if isinstance(r.get("e3"), dict):
                    return r["e3"].get(k, float("nan"))
                col = f"e3_{k}"
                v = r.get(col, "nan")
                return float(v) if str(v) not in ("nan","") else float("nan")
            n     = np.nanmean([_e3v(r,"n")            for r in rows])
            pinc  = np.nanmean([_e3v(r,"pct_incomplete") for r in rows])
            mean_ = np.nanmean([_e3v(r,"mean")          for r in rows])
            med_  = np.nanmean([_e3v(r,"median")        for r in rows])
            p95_  = np.nanmean([_e3v(r,"p95")           for r in rows])
            print(f"  {ctrl:<14} {density:<4} {n:>5.0f} {pinc:>4.1f}% "
                  f"{mean_:>8.2f} {med_:>7.2f} {p95_:>7.1f}")

    print("\n" + "="*78)
    print("E3 — Paired differences DQN(y3) − act(y3+skip), 95% CI, p-values")
    print("="*78)
    for density in ["1x","2x","3x"]:
        dqn_means  = np.array([
            all_results[(c,density,s)]["e3"]["mean"]
            if isinstance(all_results.get((c,density,s),{}).get("e3"),dict)
            else float(all_results.get((c,density,s),{}).get("e3_mean","nan"))
            for c in ["dqn_y3"] for s in ALL_SEEDS
            if (c, density, s) in all_results
        ])
        skip_means = np.array([
            all_results[(c,density,s)]["e3"]["mean"]
            if isinstance(all_results.get((c,density,s),{}).get("e3"),dict)
            else float(all_results.get((c,density,s),{}).get("e3_mean","nan"))
            for c in ["act_y3skip"] for s in ALL_SEEDS
            if (c, density, s) in all_results
        ])
        if len(dqn_means) >= 2 and len(skip_means) >= 2:
            n = min(len(dqn_means), len(skip_means))
            md, lo, hi, tp, wp = _ci(dqn_means[:n], skip_means[:n])
            pct = 100 * md / np.mean(skip_means[:n]) if np.mean(skip_means[:n]) else float("nan")
            print(f"  {density}: {md:+.2f}s ({pct:+.1f}%)  "
                  f"95%CI [{lo:+.2f},{hi:+.2f}]  t-p={tp:.4f}  W-p={wp:.4f}")


def _save_csv(rows: list[dict]):
    if not rows:
        return
    fieldnames = [
        "ctrl","density","seed",
        "n_arrived","n_teleport_events","n_trip_teleport","n_in_net_end","n_pending_end",
        # E1 per approach
        "e1_A_baha_w_max_m","e1_A_baha_w_p95_m","e1_A_baha_w_pct_full",
        "e1_B_meltem_max_m","e1_B_meltem_p95_m","e1_B_meltem_pct_full",
        "e1_C_baha_e_max_m","e1_C_baha_e_p95_m","e1_C_baha_e_pct_full",
        "e1_D_akdeniz_max_m","e1_D_akdeniz_p95_m","e1_D_akdeniz_pct_full",
        # E3 overall
        "e3_n","e3_n_incomplete","e3_pct_incomplete","e3_mean","e3_median","e3_p95",
    ]
    write_header = not CSV_OUT.exists()
    with open(CSV_OUT, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        if write_header:
            w.writeheader()
        for r in rows:
            flat = {
                "ctrl": r["ctrl"], "density": r["density"], "seed": r["seed"],
                "n_arrived": r["n_arrived"],
                "n_teleport_events": r["n_teleport_events"],
                "n_trip_teleport": r["n_trip_teleport"],
                "n_in_net_end": r["n_in_net_end"],
                "n_pending_end": r["n_pending_end"],
            }
            for approach in ["A_baha_w","B_meltem","C_baha_e","D_akdeniz"]:
                e1g = r["e1"].get(approach, {}) if isinstance(r.get("e1"), dict) else {}
                flat[f"e1_{approach}_max_m"]   = e1g.get("max_m",   float("nan"))
                flat[f"e1_{approach}_p95_m"]   = e1g.get("p95_m",   float("nan"))
                flat[f"e1_{approach}_pct_full"] = e1g.get("pct_full", float("nan"))
            e3 = r.get("e3", {}) if isinstance(r.get("e3"), dict) else {}
            flat["e3_n"]             = e3.get("n", float("nan"))
            flat["e3_n_incomplete"]  = e3.get("n_incomplete", float("nan"))
            flat["e3_pct_incomplete"]= e3.get("pct_incomplete", float("nan"))
            flat["e3_mean"]          = e3.get("mean", float("nan"))
            flat["e3_median"]        = e3.get("median", float("nan"))
            flat["e3_p95"]           = e3.get("p95", float("nan"))
            w.writerow(flat)
    print(f"Saved {len(rows)} rows → {CSV_OUT}")


if __name__ == "__main__":
    main()
