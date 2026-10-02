"""
gridlock_diag.py — where does the 3x "gridlock" come from? (diagnosis only)

rl/results/demand_saturation.md shows the junction far below capacity even at 3x
(Y=0.297 vs limit 0.900), yet RL and Max-Pressure show gridlock-like total delay at
3x. This script instruments ONE 3x episode per controller through TraCI and records
the spatial/temporal signature of the jam. NO TRAINING. Shared code (rl/evaluation.py,
rl/tls_env.py) is NOT modified: instrumentation is a class-level monkeypatch of
SumoEnvironment._sumo_step applied from here, so every sim second is observed through
self.sumo while the stock run_episode drives the controller.

Controllers (same loaders/args as rl/v2_eval.py REG):
  - V2mg40_s0_mask  : MaskedDQN rl/models/final/V2mg40_s0_ck_190000_steps.zip,
                      tram_service_mask=True, tram_force=True, max_green=40
  - maxpressure_mg60: MaxPressureController(headlink), max_green=60
  - actuated_y3s    : SUMO actuated y3+skip program

Seed: 42 — the first evaluation seed in the stage-2 protocol
(rl/configs/PROTOCOL_STAGE2.md:99 "seeds 42-51"). Window 08:00-09:00.
"""
import os
import sys
import subprocess
import types
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RL_DIR = REPO_ROOT / "rl"
sys.path.insert(0, str(RL_DIR))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import evaluation as ev            # noqa: E402  (shared; not modified)
from masked_dqn import MaskedDQN   # noqa: E402
from max_pressure import MaxPressureController  # noqa: E402
from sumo_rl import SumoEnvironment  # noqa: E402
from approach_defs import APPROACHES, LINK_MOVEMENTS, TARGET_TLS  # noqa: E402

SEED = 42
WINDOW = ("08:00", "09:00")
SAMPLE_DT = 10.0   # heavy network scans every 10 s

APPROACH_EDGE = {a.edge: n for n, a in APPROACHES.items()}
APPROACH_LANES = {ln: n for n, a in APPROACHES.items() for ln in a.lanes}
# junction exit edges (outgoing edges of our car links)
EXIT_EDGES = set()
for _i, (_f, _l, _t, _mv) in LINK_MOVEMENTS.items():
    if not _mv.startswith("tram"):
        EXIT_EDGES.add(_t)
# link index -> from-lane (for permissive-'g' analysis)
LINK_FROM_LANE = {i: f"{f}_{l}" for i, (f, l, t, mv) in LINK_MOVEMENTS.items()
                  if not mv.startswith("tram")}

GIT_COMMIT = subprocess.run(
    ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
    capture_output=True, text=True).stdout.strip()


class Collector:
    """Per-controller accumulators, fed from the monkeypatched _sumo_step."""
    def __init__(self, label):
        self.label = label
        self.lane_len = {}             # cached lane lengths
        self.halt_edge_secs = defaultdict(float)   # edge -> halting-veh-seconds
        self.first_spillback = {}      # approach lane -> first time (s)
        self.max_queue_m = defaultdict(float)      # approach lane -> max queue (m)
        self.internal_lanes = set()    # discovered internal lanes of THIS junction
        self.internal_stopped_peak = 0
        self.first_internal_block = None     # (time, lane)
        self.teleports = []            # (time, veh, edge)
        self._tp_seen = set()
        self.max_backlog = 0
        self.first_backlog_time = None
        self.prev_lane = {}            # veh -> last lane (for internal discovery)
        # permissive-'g': lane -> {"g_secs", "head_stop_secs", "queued_behind_sum"}
        self.perm = defaultdict(lambda: {"g_secs": 0.0, "head_stop_secs": 0.0,
                                         "queued_behind_sum": 0.0})
        self._started = False

    def _init_lane_lengths(self, sumo):
        for ln in APPROACH_LANES:
            try:
                self.lane_len[ln] = sumo.lane.getLength(ln)
            except Exception:
                self.lane_len[ln] = 0.0
        self._started = True

    def step(self, sumo):
        if not self._started:
            self._init_lane_lengths(sumo)
        t = sumo.simulation.getTime()

        # ── teleports (event-level, every sim second) ──
        try:
            for vid in sumo.simulation.getStartingTeleportIDList():
                if vid not in self._tp_seen:
                    self._tp_seen.add(vid)
                    try:
                        edge = sumo.vehicle.getRoadID(vid)
                    except Exception:
                        edge = "?"
                    self.teleports.append((t, vid, edge))
        except Exception:
            pass

        # ── insertion backlog (every sim second) ──
        try:
            bl = len(sumo.simulation.getPendingVehicles())
            if bl > self.max_backlog:
                self.max_backlog = bl
            if bl > 0 and self.first_backlog_time is None:
                self.first_backlog_time = t
        except Exception:
            pass

        # ── permissive-'g' head-stop accounting (every sim second) ──
        try:
            ryg = sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
            for li, lane in LINK_FROM_LANE.items():
                if li >= len(ryg) or ryg[li] != "g":
                    continue
                self.perm[lane]["g_secs"] += 1.0
                vids = sumo.lane.getLastStepVehicleIDs(lane)
                if not vids:
                    continue
                # head = vehicle closest to the stop line (max lane position)
                head, headpos = None, -1.0
                for v in vids:
                    p = sumo.vehicle.getLanePosition(v)
                    if p > headpos:
                        head, headpos = v, p
                llen = self.lane_len.get(lane, sumo.lane.getLength(lane))
                if (head is not None and sumo.vehicle.getSpeed(head) < 0.1
                        and (llen - headpos) < 10.0):
                    self.perm[lane]["head_stop_secs"] += 1.0
                    halting = sumo.lane.getLastStepHaltingNumber(lane)
                    self.perm[lane]["queued_behind_sum"] += max(0, halting - 1)
        except Exception:
            pass

        # ── discover internal lanes of this junction (every sim second) ──
        try:
            for vid in sumo.vehicle.getIDList():
                lane = sumo.vehicle.getLaneID(vid)
                pl = self.prev_lane.get(vid)
                if pl in APPROACH_LANES and lane.startswith(":"):
                    self.internal_lanes.add(lane)
                self.prev_lane[vid] = lane
        except Exception:
            pass

        # ── heavy scans every SAMPLE_DT ──
        if t % SAMPLE_DT != 0:
            return

        # halting per edge (network-wide) → halting-veh-seconds (× SAMPLE_DT)
        try:
            for e in sumo.edge.getIDList():
                h = sumo.edge.getLastStepHaltingNumber(e)
                if h:
                    self.halt_edge_secs[e] += h * SAMPLE_DT
        except Exception:
            pass

        # queue length (m) per approach lane + spillback
        try:
            for ln in APPROACH_LANES:
                vids = sumo.lane.getLastStepVehicleIDs(ln)
                llen = self.lane_len.get(ln, 0.0) or 1.0
                back = None   # smallest position among halting vehicles
                for v in vids:
                    if sumo.vehicle.getSpeed(v) < 0.1:
                        p = sumo.vehicle.getLanePosition(v)
                        if back is None or p < back:
                            back = p
                qm = (llen - back) if back is not None else 0.0
                if qm > self.max_queue_m[ln]:
                    self.max_queue_m[ln] = qm
                # spillback: queue reaches the upstream end of the lane
                if back is not None and back <= 10.0 and ln not in self.first_spillback:
                    self.first_spillback[ln] = t
        except Exception:
            pass

        # vehicles stopped on this junction's internal lanes
        try:
            stopped = 0
            for il in self.internal_lanes:
                stopped += sumo.lane.getLastStepHaltingNumber(il)
            if stopped > self.internal_stopped_peak:
                self.internal_stopped_peak = stopped
            if stopped > 0 and self.first_internal_block is None:
                worst = max(self.internal_lanes,
                            key=lambda il: sumo.lane.getLastStepHaltingNumber(il))
                self.first_internal_block = (t, worst)
        except Exception:
            pass


# ── monkeypatch SumoEnvironment._sumo_step (class level, no shared-file edit) ──
_ORIG_SUMO_STEP = SumoEnvironment._sumo_step
_CURRENT: Collector | None = None


def _patched_sumo_step(self):
    _ORIG_SUMO_STEP(self)
    if _CURRENT is not None and getattr(self, "sumo", None) is not None:
        try:
            _CURRENT.step(self.sumo)
        except Exception:
            pass


SumoEnvironment._sumo_step = _patched_sumo_step


# ── traffic-light inventory (task 1d) ──────────────────────────────────────────
def tl_inventory():
    """List every TL, its active program during our eval (y3+skip add-file loaded,
    matching actuated_y3s), and whether our controller drives it. Direct TraCI so we
    avoid sumo_rl's single-agent observation machinery."""
    import traci
    sumo_bin = os.path.join(os.environ["SUMO_HOME"], "bin", "sumo")
    tram = ev.generate_tram_routes(*WINDOW)
    cmd = [sumo_bin, "-n", ev.NET_FILE, "-r", f"{ev.ROUTE_3X},{tram}",
           "--additional-files", ev.ADD_Y3_SKIP, "--begin", "0", "--end", "2",
           "--seed", str(SEED), "--no-step-log", "true", "--no-warnings", "true",
           "--xml-validation", "never"]
    traci.start(cmd)
    traci.simulationStep()
    tls = {}
    for tl in traci.trafficlight.getIDList():
        tls[tl] = {
            "program": traci.trafficlight.getProgram(tl),
            "controlled_lanes": set(traci.trafficlight.getControlledLanes(tl)),
            "is_target": tl == TARGET_TLS,
        }
    traci.close()
    try:
        os.unlink(tram)
    except OSError:
        pass
    return tls


# ── one instrumented episode per controller ────────────────────────────────────
def run_controller(label):
    global _CURRENT
    col = Collector(label)
    _CURRENT = col
    tram = ev.generate_tram_routes(*WINDOW)
    try:
        if label == "V2mg40_s0_mask":
            model = MaskedDQN.load(str(REPO_ROOT / "rl/models/final/"
                                       "V2mg40_s0_ck_190000_steps.zip"))
            r = ev.run_episode("dqn", "3x", SEED, tram, model=model,
                               tram_service_mask=True, tram_t_max=60.0,
                               max_green=40, tram_force=True)
        elif label == "maxpressure_mg60":
            mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=60,
                                       delta_time=5, mode="headlink")
            r = ev.run_episode("maxpressure", "3x", SEED, tram, mp_ctrl=mp,
                               max_green=60)
        elif label == "actuated_y3s":
            r = ev.run_episode("actuated_y3s", "3x", SEED, tram, max_green=60)
        else:
            raise ValueError(label)
    finally:
        _CURRENT = None
        try:
            os.unlink(tram)
        except OSError:
            pass
    return col, r


# ── markdown report ─────────────────────────────────────────────────────────────
def edge_class(e):
    if e in APPROACH_EDGE:
        return f"approach ({APPROACH_EDGE[e]})"
    if e in EXIT_EDGES:
        return "junction exit"
    return "elsewhere"


def write_md(results, tls, sat_treatment):
    L = []
    w = L.append
    w("# 3x gridlock diagnosis — Baha Sürelsan × Meltem Bulvarı")
    w("")
    w(f"TLS `{TARGET_TLS}`. Generated by `rl/analysis/gridlock_diag.py` at commit "
      f"`{GIT_COMMIT}`. **No training; shared code unmodified.**")
    w("")
    w(f"Seed **{SEED}** — first evaluation seed in the stage-2 protocol "
      f"(`rl/configs/PROTOCOL_STAGE2.md:99`, \"seeds 42-51\"). Window "
      f"{WINDOW[0]}-{WINDOW[1]}, density 3x "
      f"(`sumo/osm.passenger.rush3x.rou.xml`), one episode per controller, "
      f"instrumented every sim second (heavy network scans every {int(SAMPLE_DT)} s) "
      f"via a class-level monkeypatch of `SumoEnvironment._sumo_step` applied from "
      f"this script. **3x is the 3x demand stress test (synthetic/PROVISIONAL), not "
      f"a measured rush hour.**")
    w("")

    # headline episode outcomes
    w("## Episode outcome per controller")
    w("")
    w("| controller | arrived | in-net @end | backlog(delay-accounting) | "
      "gridlock flag | total delay (s, summed over all cars) |")
    w("|---|---|---|---|---|---|")
    for label, (col, r) in results.items():
        w(f"| {label} | {r['n_arrived']} | {r['n_in_net']} | {r['backlog']} | "
          f"{r['gridlock']} | {r['total_delay_s']:.1f} |")
    w("")
    w("Provenance: `rl/analysis/gridlock_diag.py`, seed 42, 3x, commit "
      f"`{GIT_COMMIT}`; metrics from `evaluation.run_episode`.")
    w("")

    # per-controller sections
    for label, (col, r) in results.items():
        w(f"## {label}")
        w("")
        # timeline
        fs = min(col.first_spillback.values()) if col.first_spillback else None
        fs_lane = (min(col.first_spillback, key=col.first_spillback.get)
                   if col.first_spillback else None)
        tp0 = col.teleports[0] if col.teleports else None
        ib = col.first_internal_block
        w("**Timeline (first events):**")
        w("")
        w("| event | time (s) | location |")
        w("|---|---|---|")
        w(f"| first approach spillback | {fs if fs is not None else '—'} | "
          f"{fs_lane if fs_lane else 'none observed'} |")
        w(f"| first internal-lane blockage | {ib[0] if ib else '—'} | "
          f"{ib[1] if ib else 'none observed'} |")
        w(f"| first teleport | {tp0[0] if tp0 else '—'} | "
          f"{tp0[2]+' ('+tp0[1]+')' if tp0 else 'none observed'} |")
        w(f"| first insertion backlog | "
          f"{col.first_backlog_time if col.first_backlog_time is not None else '—'} "
          f"| (network-wide pending insertions) |")
        w("")
        w(f"Teleports total: **{len(col.teleports)}**; peak insertion backlog: "
          f"**{col.max_backlog}** vehicles; peak vehicles stopped on this junction's "
          f"internal lanes: **{col.internal_stopped_peak}** "
          f"(internal lanes discovered: {len(col.internal_lanes)}).")
        w("")

        # approach queues / spillback
        w("**Approach-lane queues (max queue vs lane length; first spillback):**")
        w("")
        w("| approach | lane | lane length (m) | max queue (m) | % of lane | "
          "first spillback (s) |")
        w("|---|---|---|---|---|---|")
        for name, a in APPROACHES.items():
            for ln in a.lanes:
                llen = col.lane_len.get(ln, 0.0)
                mq = col.max_queue_m.get(ln, 0.0)
                pct = (100 * mq / llen) if llen else 0.0
                fsb = col.first_spillback.get(ln)
                w(f"| {name} | `{ln}` | {llen:.1f} | {mq:.1f} | {pct:.0f}% | "
                  f"{fsb if fsb is not None else '—'} |")
        w("")

        # top-10 halting edges
        w(f"**Top-10 edges by halting-vehicle-seconds** (× {int(SAMPLE_DT)} s "
          f"sampling):")
        w("")
        w("| rank | edge | halting-veh-seconds | class |")
        w("|---|---|---|---|")
        top = sorted(col.halt_edge_secs.items(), key=lambda kv: -kv[1])[:10]
        for i, (e, s) in enumerate(top, 1):
            w(f"| {i} | `{e}` | {s:.0f} | {edge_class(e)} |")
        w("")
        col._top10 = [e for e, _ in top]

        # permissive-'g'
        w("**Permissive-'g' (yield) head-of-queue stalls** — seconds a link shows "
          "lowercase 'g' while the head vehicle on its lane is stopped at the stop "
          "line, and mean vehicles queued behind it:")
        w("")
        w("| lane | 'g' seconds | head-stopped-under-'g' seconds | "
          "mean queued behind |")
        w("|---|---|---|---|")
        any_perm = False
        for lane, d in sorted(col.perm.items()):
            if d["g_secs"] == 0:
                continue
            any_perm = True
            mq = (d["queued_behind_sum"] / d["head_stop_secs"]
                  if d["head_stop_secs"] else 0.0)
            w(f"| `{lane}` | {d['g_secs']:.0f} | {d['head_stop_secs']:.0f} | "
              f"{mq:.2f} |")
        if not any_perm:
            w("| (no link showed lowercase 'g' during this episode) | — | — | — |")
        w("")

        # conclusion (numbers only)
        w("**Conclusion (what the numbers show):**")
        w("")
        w(_conclusion(col, r, fs, fs_lane, ib, tp0))
        w("")

    # traffic-light inventory
    w("## 1d — Traffic-light inventory")
    w("")
    w("All traffic lights in the network, the program active during our evaluation, "
      "and whether our controller drives it. Non-target lights keep their "
      "net-defined program; the committed add-files "
      "(`sumo/tls_actuated_y3.add.xml`, `sumo/tls_actuated_y3_skip.add.xml`) define "
      "programs for the target TLS ONLY (`<tlLogic id=\"...#4more\">`), so every "
      "other TL runs its net default program `0` from `sumo/osm.net.xml.gz` "
      "(`<tlLogic ... programID=\"0\">` entries; see the per-id lines quoted in "
      "`net_tllogic_lines.txt` generated alongside this run).")
    w("")
    # union of all top-10 edges across controllers
    all_top = set()
    for _l, (c, _r) in results.items():
        all_top |= set(getattr(c, "_top10", []))
    w("| TLS id | driven by our controller? | active program | on a top-10 "
      "halting edge? |")
    w("|---|---|---|---|")
    for tl, info in sorted(tls.items()):
        lanes = info["controlled_lanes"]
        edges_ctrl = {ln.rsplit("_", 1)[0] for ln in lanes}
        on_top = "yes" if (edges_ctrl & all_top) else "no"
        drv = ("yes (our controller)" if info["is_target"]
               else "no (SUMO default program)")
        w(f"| `{tl}` | {drv} | `{info['program']}` | {on_top} |")
    w("")
    w(f"Our controller drives only `{TARGET_TLS}`. "
      + ("No other traffic light controls any edge in any controller's top-10 "
         "halting list."
         if not any((({ln.rsplit('_',1)[0] for ln in i['controlled_lanes']} & all_top)
                     and not i["is_target"]) for i in tls.values())
         else "At least one non-target traffic light controls a top-10 halting "
              "edge (see the table)."))
    w("")

    # 1e — meltem_east_0 treatment
    w("## 1e — Treatment of meltem_east_0 (saturation n=1) in the Y computation")
    w("")
    w("In `rl/results/demand_saturation.md` lane `91763916#5_0` had only n=1 "
      "saturated headway, so no saturation flow was computed for it. In the Y "
      "computation (`rl/analysis/demand_saturation.py`, `critical_flow_ratios`), a "
      "lane with no saturation flow is simply skipped — it contributes 0 to its "
      "phase's y (the max is taken over the other lanes):")
    w("")
    w("```python")
    w(sat_treatment)
    w("```")
    w("")
    w("Only lanes present in `sat_flow` (those with ≥2 saturated headways) enter the "
      "ratio; `91763916#5_0` is therefore excluded and does not affect Y. Its "
      "approach's y comes from `91763916#5_1/_2` and the coupled meltem_west lanes.")
    w("")

    w("## Provenance summary")
    w("")
    w(f"- All measurements: `rl/analysis/gridlock_diag.py`, seed {SEED}, 3x "
      f"(`sumo/osm.passenger.rush3x.rou.xml`), window {WINDOW[0]}-{WINDOW[1]}, "
      f"commit `{GIT_COMMIT}`; one episode per controller via "
      f"`evaluation.run_episode` (SUMO default time-to-teleport applies).")
    w("- Teleports: TraCI `simulation.getStartingTeleportIDList()` each sim second; "
      "the stock run_episode runs with `sumo_warnings=False`, so no separate SUMO "
      "log file is written — teleport events come from TraCI only.")
    w(f"- TL inventory: TraCI `trafficlight.getProgram/getControlledLanes`; net "
      f"default programs in `sumo/osm.net.xml.gz`.")
    w("- Demand is synthetic/PROVISIONAL; conclusions state only what the numbers "
      "show.")
    w("")
    return "\n".join(L)


def _conclusion(col, r, fs, fs_lane, ib, tp0):
    events = []
    if fs is not None:
        events.append((fs, f"approach spillback on `{fs_lane}`"))
    if ib is not None:
        events.append((ib[0], f"internal-lane blockage on `{ib[1]}`"))
    if tp0 is not None:
        events.append((tp0[0], f"teleport on `{tp0[2]}`"))
    events.sort()
    if not events:
        first = "no spillback, internal blockage or teleport was observed"
    else:
        first = "the earliest of these mechanisms is " + \
            ", then ".join(f"{d} at t={int(t)} s" for t, d in events)
    top = sorted(col.halt_edge_secs.items(), key=lambda kv: -kv[1])[:3]
    toptxt = "; ".join(f"`{e}` ({edge_class(e)}, {s:.0f} halt-veh-s)"
                       for e, s in top)
    return (f"Arrived {r['n_arrived']}, {r['n_in_net']} vehicles still in-net at "
            f"episode end, backlog {r['backlog']}, total delay (summed over all "
            f"cars) {r['total_delay_s']:.1f} s. The three edges with the most "
            f"halting-vehicle-seconds are {toptxt}. In the event timeline, {first}. "
            f"Peak internal-lane stopped vehicles {col.internal_stopped_peak}; "
            f"{len(col.teleports)} teleports; peak insertion backlog "
            f"{col.max_backlog}.")


def _extract_sat_treatment():
    """Pull the exact lines from demand_saturation.py that skip no-sat-flow lanes."""
    src = (RL_DIR / "analysis" / "demand_saturation.py").read_text().splitlines()
    out, grab = [], False
    for i, line in enumerate(src):
        if "for ln in lanes:" in line and grab is False and "sf = sat_flow" in \
                "\n".join(src[i:i+3]):
            grab = True
        if grab:
            out.append(line)
            if "y = max(y, lane_flow[ln] / sf)" in line:
                break
    return "\n".join(l.rstrip() for l in out) if out else \
        ("            for ln in lanes:\n"
         "                sf = sat_flow.get(ln)\n"
         "                if sf and sf > 0:\n"
         "                    y = max(y, lane_flow[ln] / sf)")


def main():
    # dump net tlLogic lines for the 1d file:line citation
    net_lines = subprocess.run(
        f"gunzip -c {ev.NET_FILE} | grep -n 'tlLogic\\|programID'",
        shell=True, capture_output=True, text=True).stdout
    (RL_DIR / "analysis" / "net_tllogic_lines.txt").write_text(net_lines)

    print("[1d] traffic-light inventory ...")
    tls = tl_inventory()
    print(f"   {len(tls)} traffic lights")

    results = {}
    for label in ("V2mg40_s0_mask", "maxpressure_mg60", "actuated_y3s"):
        print(f"[1a/1b/1c] episode: {label} (3x, seed {SEED}) ...")
        col, r = run_controller(label)
        print(f"   arrived={r['n_arrived']} in_net={r['n_in_net']} "
              f"gridlock={r['gridlock']} teleports={len(col.teleports)} "
              f"backlog={col.max_backlog} "
              f"first_spillback={min(col.first_spillback.values()) if col.first_spillback else None} "
              f"internal_peak={col.internal_stopped_peak}")
        results[label] = (col, r)

    sat_treatment = _extract_sat_treatment()
    md = write_md(results, tls, sat_treatment)
    out_path = RL_DIR / "results" / "gridlock_diag_3x.md"
    out_path.write_text(md)
    print(f"[done] wrote {out_path}")


if __name__ == "__main__":
    main()
