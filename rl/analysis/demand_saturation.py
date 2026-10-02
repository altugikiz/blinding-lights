"""
demand_saturation.py — demand vs. capacity analysis for the target junction.

NO TRAINING. Read-only over the committed net + route files, plus two short SUMO
runs (one 3x for saturation flow, one 1x for lane usage). Writes
`rl/results/demand_saturation.md`.

Target junction: Baha Sürelsan Caddesi × Meltem Bulvarı, Antalya
TLS: cluster_1066429535_1066429547_3431898807_3431898808_#4more

Phases (existing state strings, from approach_defs.GREEN_PHASE_STATES):
  phase 0 = "Meltem through"            state rrrrGGGGggrrrrrGGGggr
  phase 1 = "Tram + right turns"        state GrrgGrrrrrGGrrgGrrrrG
  phase 2 = "Baha Surelsan through"     state GGggrrrrrrrGGggrrrrrr

Approaches analysed (edge → junction):
  baha_north  336112873#4 (1 lane)
  meltem_east 91763916#5  (3 lanes)
  baha_south  91763930#2  (1 lane)
  meltem_west 963338738#0 (2 lanes)

Provenance: everything that is a measurement carries its source. The HCM base
saturation flow (1900 pc/h/ln) is cited ONLY as a literature comparison, never as
an input.  "3x" is the 3x demand stress test (synthetic, PROVISIONAL — see
CLAUDE.md "Demand provenance"), not a measured rush hour.
"""
import os
import sys
import subprocess
import statistics
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SUMO_DIR = REPO_ROOT / "sumo"
RL_DIR = REPO_ROOT / "rl"
sys.path.insert(0, str(RL_DIR))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci  # noqa: E402
from approach_defs import (  # noqa: E402
    APPROACHES, LINK_MOVEMENTS, GREEN_PHASE_STATES, TARGET_TLS,
)

NET_FILE = str(SUMO_DIR / "osm.net.xml.gz")
ADD_Y3_SKIP = str(SUMO_DIR / "tls_actuated_y3_skip.add.xml")
TRAM_ROUTE = str(SUMO_DIR / "tram_t3_routes.rou.xml")

DEMAND_FILES = {
    "1x":   SUMO_DIR / "osm.passenger.rou.xml",
    "1.5x": SUMO_DIR / "osm.passenger.rush1p5x.rou.xml",
    "2x":   SUMO_DIR / "osm.passenger.rush2x.rou.xml",
    "2.5x": SUMO_DIR / "osm.passenger.rush2p5x.rou.xml",
    "3x":   SUMO_DIR / "osm.passenger.rush3x.rou.xml",
}

# The four junction outgoing edges (from LINK_MOVEMENTS to_edge for car links).
# Approach edge → {outgoing_edge: movement label}
APPROACH_EDGES = {a.edge: name for name, a in APPROACHES.items()}
OUT_MOVEMENT = defaultdict(dict)  # approach_edge -> {out_edge: movement}
for _idx, (_from, _lane, _to, _mv) in LINK_MOVEMENTS.items():
    if _from in APPROACH_EDGES and not _mv.startswith("tram"):
        OUT_MOVEMENT[_from][_to] = _mv

# lane_id -> list of RYG link indices (for green detection), built from LINK_MOVEMENTS
LANE_LINKS = defaultdict(list)
for _idx, (_from, _lane, _to, _mv) in LINK_MOVEMENTS.items():
    if _from in APPROACH_EDGES and not _mv.startswith("tram"):
        LANE_LINKS[f"{_from}_{_lane}"].append(_idx)

ALL_INCOMING_LANES = sorted(LANE_LINKS.keys())

SIM_SEED = 42

GIT_COMMIT = subprocess.run(
    ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
    capture_output=True, text=True).stdout.strip()


# ────────────────────────────────────────────────────────────────────────────
# 2a — offered demand from the route files (no simulation)
# ────────────────────────────────────────────────────────────────────────────
def offered_demand():
    """Count, per demand file, vehicles crossing the junction split by approach
    and movement (outgoing edge after the junction). Returns:
      per_level[level] = {
        "total_vehicles": int,              # all vehicles in the file
        "crossing": int,                    # vehicles that cross this junction
        "by_mv": {(approach, movement): count},
        "by_approach": {approach: count},
        "peak15_x4": {approach: flow veh/h (peak 900s window * 4)},
      }
    """
    out = {}
    for level, path in DEMAND_FILES.items():
        tree = ET.parse(path)
        root = tree.getroot()
        total = 0
        crossing = 0
        by_mv = defaultdict(int)
        by_approach = defaultdict(int)
        # per-approach depart times (for peak 15-min)
        departs = defaultdict(list)
        for veh in root.findall("vehicle"):
            total += 1
            depart = float(veh.get("depart"))
            rt = veh.find("route")
            if rt is None:
                continue
            edges = rt.get("edges", "").split()
            crossed_here = False
            # scan consecutive edge pairs for approach_edge -> outgoing_edge
            for i in range(len(edges) - 1):
                e, nxt = edges[i], edges[i + 1]
                if e in OUT_MOVEMENT and nxt in OUT_MOVEMENT[e]:
                    approach = APPROACH_EDGES[e]
                    mv = OUT_MOVEMENT[e][nxt]
                    by_mv[(approach, mv)] += 1
                    by_approach[approach] += 1
                    departs[approach].append(depart)
                    crossed_here = True
            if crossed_here:
                crossing += 1
        # peak 15-min (900 s window) flow x4, per approach, over t in [0,3600)
        peak15 = {}
        for approach, ts in departs.items():
            bins = [0, 0, 0, 0]
            for t in ts:
                b = int(t // 900)
                if 0 <= b <= 3:
                    bins[b] += 1
            peak15[approach] = max(bins) * 4
        out[level] = {
            "total_vehicles": total,
            "crossing": crossing,
            "by_mv": dict(by_mv),
            "by_approach": dict(by_approach),
            "peak15_x4": peak15,
        }
    return out


# ────────────────────────────────────────────────────────────────────────────
# SUMO run helper — start TraCI with a given route file + the y3+skip program
# ────────────────────────────────────────────────────────────────────────────
def _start_sumo(route_file, sim_seconds, step_length):
    sumo_bin = os.path.join(os.environ["SUMO_HOME"], "bin", "sumo")
    cmd = [
        sumo_bin, "-n", NET_FILE,
        "-r", f"{route_file},{TRAM_ROUTE}",
        "--additional-files", ADD_Y3_SKIP,
        "--begin", "0", "--end", str(sim_seconds),
        "--step-length", str(step_length),
        "--seed", str(SIM_SEED),
        "--no-step-log", "true",
        "--no-warnings", "true",
        "--time-to-teleport", "-1",       # keep gridlock honest; no teleports
        "--xml-validation", "never",
    ]
    traci.start(cmd)
    # make the actuated y3+skip program active
    traci.trafficlight.setProgram(TARGET_TLS, "y3s")


def _lane_is_green(ryg, lane):
    """A lane counts as green (for discharge) only if at least one of its links is
    a PROTECTED green 'G' in the current state string."""
    return any(ryg[i] == "G" for i in LANE_LINKS[lane])


# ────────────────────────────────────────────────────────────────────────────
# 2b — saturation flow measured in SUMO (3x, actuated y3+skip, one seed)
# 2c helper — lane each vehicle used at the stop line (also run for 1x)
# ────────────────────────────────────────────────────────────────────────────
def run_crossing_sim(route_file, sim_seconds, step_length, measure_saturation):
    """Step the sim; detect each vehicle crossing the stop line (incoming lane →
    internal junction lane). Returns:
      lane_usage[lane] = count of vehicles that crossed from that lane
    and, if measure_saturation:
      sat_headways[lane] = [saturated discharge headways in s]
    Saturated headways: a green is counted only if a standing queue is present on the
    lane at green onset (getLastStepHaltingNumber > 0). Within such a green, past the
    first 4 crossings (start-up lost time), the headway between consecutive stop-line
    crossings is recorded while discharge stays saturated — a gap > SAT_GAP s means the
    standing queue has cleared (free arrivals), so that interval is excluded. This
    onset-queue + gap test is the "standing queue present during green" criterion
    (checking halting at the exact crossing instant is unreliable: a discharging
    vehicle is rolling, not halting, so the instantaneous halting count is often 0).
    """
    SAT_GAP = 4.0
    _start_sumo(route_file, sim_seconds, step_length)
    incoming = set(ALL_INCOMING_LANES)
    prev_lane = {}                      # veh -> last lane id
    lane_usage = defaultdict(int)
    # saturation bookkeeping (per incoming lane)
    sat_headways = defaultdict(list)
    green_prev = {ln: False for ln in incoming}
    n_since_green = defaultdict(int)    # crossings counted since this green onset
    last_cross_t = {}                   # lane -> time of previous recorded crossing
    onset_queue = {}                    # lane -> standing queue present at green onset?
    try:
        while traci.simulation.getTime() < sim_seconds:
            traci.simulationStep()
            t = traci.simulation.getTime()
            ryg = traci.trafficlight.getRedYellowGreenState(TARGET_TLS)
            # green onset bookkeeping
            if measure_saturation:
                for ln in incoming:
                    g = _lane_is_green(ryg, ln)
                    if g and not green_prev[ln]:
                        n_since_green[ln] = 0        # reset start-up counter
                        last_cross_t.pop(ln, None)
                        onset_queue[ln] = (
                            traci.lane.getLastStepHaltingNumber(ln) > 0)
                    green_prev[ln] = g
            # detect crossings via lane transitions
            for vid in traci.vehicle.getIDList():
                try:
                    lane = traci.vehicle.getLaneID(vid)
                except traci.TraCIException:
                    continue
                pl = prev_lane.get(vid)
                if pl in incoming and lane != pl:
                    # vehicle left an incoming lane this step → stop-line crossing
                    lane_usage[pl] += 1
                    if (measure_saturation and green_prev.get(pl, False)
                            and onset_queue.get(pl, False)):
                        n_since_green[pl] += 1
                        if n_since_green[pl] > 4:
                            if pl in last_cross_t and (t - last_cross_t[pl]) <= SAT_GAP:
                                sat_headways[pl].append(t - last_cross_t[pl])
                            last_cross_t[pl] = t
                        else:
                            last_cross_t[pl] = t   # within start-up, still track time
                prev_lane[vid] = lane
    finally:
        traci.close()
    return dict(lane_usage), {k: v for k, v in sat_headways.items()}


# ────────────────────────────────────────────────────────────────────────────
# 2c — critical flow ratios
# ────────────────────────────────────────────────────────────────────────────
# Phase → approaches whose THROUGH movement it serves (protected green).
PHASE_APPROACHES = {
    0: ("Meltem through", ["meltem_east", "meltem_west"]),
    1: ("Tram + right turns", []),     # tram + unprotected rights; no car through
    2: ("Baha Surelsan through", ["baha_north", "baha_south"]),
}


def critical_flow_ratios(offered, lane_usage_1x, sat_flow):
    """For each demand level and phase, y = max over served lanes of
    (lane flow / lane saturation flow). Lane flow = approach offered flow (veh/h)
    split across lanes by the 1x stop-line lane-usage proportions. Y = sum of the
    three phase y-values.  Shared lanes: all vehicles using the lane are counted.
    """
    # per-approach lane-usage proportions from the 1x sim
    prop = {}
    for name, a in APPROACHES.items():
        tot = sum(lane_usage_1x.get(ln, 0) for ln in a.lanes)
        if tot == 0:
            prop[name] = {ln: 1.0 / len(a.lanes) for ln in a.lanes}
        else:
            prop[name] = {ln: lane_usage_1x.get(ln, 0) / tot for ln in a.lanes}

    # Effective per-lane saturation flow. A lane with no measured saturation flow
    # (n<2 saturated headways, so absent from sat_flow) is NOT dropped: it is given a
    # FLAGGED fallback = mean of the measured saturation flows of the OTHER lanes of
    # the same approach. (Task-4 fix: previously such a lane was skipped, excluding it
    # from its phase's y.)
    sat_flow_eff = dict(sat_flow)
    fallback_lanes = {}   # lane -> (fallback_value, [sibling lanes used])
    for name, a in APPROACHES.items():
        measured_siblings = [ln for ln in a.lanes if ln in sat_flow and sat_flow[ln] > 0]
        for ln in a.lanes:
            if ln not in sat_flow or sat_flow[ln] <= 0:
                sibs = [s for s in measured_siblings if s != ln]
                if sibs:
                    fb = sum(sat_flow[s] for s in sibs) / len(sibs)
                    sat_flow_eff[ln] = fb
                    fallback_lanes[ln] = (fb, sibs)

    result = {}
    per_lane_flow = {}
    for level in offered:
        by_approach = offered[level]["by_approach"]
        lane_flow = {}
        for name, a in APPROACHES.items():
            app_flow = by_approach.get(name, 0)      # veh/h (1 h sim)
            for ln in a.lanes:
                lane_flow[ln] = app_flow * prop[name][ln]
        per_lane_flow[level] = lane_flow
        # y per phase (uses the effective sat flow, incl. flagged fallbacks)
        ys = {}
        for ph, (label, approaches) in PHASE_APPROACHES.items():
            lanes = []
            for name in approaches:
                lanes.extend(APPROACHES[name].lanes)
            y = 0.0
            for ln in lanes:
                sf = sat_flow_eff.get(ln)
                if sf and sf > 0:
                    y = max(y, lane_flow[ln] / sf)
            ys[ph] = y
        Y = sum(ys.values())
        result[level] = {"y_per_phase": ys, "Y": Y}
    return result, per_lane_flow, prop, sat_flow_eff, fallback_lanes


# ────────────────────────────────────────────────────────────────────────────
# Markdown report
# ────────────────────────────────────────────────────────────────────────────
HCM_BASE = 1900  # pc/h/ln — HCM literature value, COMPARISON ONLY, never an input

MOVEMENT_ORDER = ["straight", "left", "right", "U-turn"]


def interpret(Y, limit_c90):
    if Y < 0.85 * limit_c90:
        return "undersaturated"
    if Y <= limit_c90:
        return "near capacity"
    return "oversaturated"


def write_md(offered, sat_flow, sat_head, cfr, per_lane_flow, prop,
             lane_usage_1x, sat_flow_eff, fallback_lanes,
             sat_seconds, sat_step, usage_seconds):
    L = 3 * 3  # total yellow per cycle = 3 phases × 3 s (lower bound on lost time)
    limits = {C: 1 - L / C for C in (60, 90, 120)}
    lines = []
    w = lines.append
    w("# Demand saturation analysis — Baha Sürelsan × Meltem Bulvarı")
    w("")
    w(f"TLS `{TARGET_TLS}`. Generated by `rl/analysis/demand_saturation.py` "
      f"at commit `{GIT_COMMIT}`. **No training.**")
    w("")
    w("Phases use the existing state strings in the repo "
      "(`approach_defs.GREEN_PHASE_STATES`):")
    w("")
    w("| phase | name | state string |")
    w("|---|---|---|")
    w(f"| 0 | Meltem through | `{GREEN_PHASE_STATES[0]}` |")
    w(f"| 1 | Tram + right turns | `{GREEN_PHASE_STATES[1]}` |")
    w(f"| 2 | Baha Surelsan through | `{GREEN_PHASE_STATES[2]}` |")
    w("")
    w("> **PROVISIONAL.** Base passenger demand is synthetic osmWebWizard demand, "
      "not measured counts (CLAUDE.md \"Demand provenance\"). \"3x\" is the "
      "**3x demand stress test**, not a measured rush hour. Every number below "
      "carries its source.")
    w("")

    # ── headline Y table ──
    w("## Summary — demand level vs. sum of critical flow ratios Y")
    w("")
    w(f"Feasibility limits 1 − L/C with L = {L} s (3 × 3 s yellow per cycle, a "
      f"**lower bound** on lost time — real lost time is larger, and green used for "
      f"tram service is not included): "
      f"C=60 → {limits[60]:.3f}, C=90 → {limits[90]:.3f}, C=120 → {limits[120]:.3f}.")
    w("")
    w("| demand level | Y | interpretation (vs C=90 limit) |")
    w("|---|---|---|")
    for level in DEMAND_FILES:
        Y = cfr[level]["Y"]
        w(f"| {level if level != '3x' else '3x demand stress test'} | "
          f"{Y:.3f} | {interpret(Y, limits[90])} |")
    w("")
    w(f"Interpretation rule (stated, not a standard): undersaturated if "
      f"Y < 0.85·(1−L/C₉₀)={0.85*limits[90]:.3f}; near capacity if "
      f"≤ {limits[90]:.3f}; oversaturated above. Provenance: Y computed from the "
      f"offered flows (route files) and per-lane saturation flows (3x SUMO run) "
      f"below.")
    w("")

    # ── 2a offered demand ──
    w("## 2a — Offered demand from the route files (no simulation)")
    w("")
    w("Method: parse each committed route file, scan every vehicle's `route edges` "
      "for a consecutive pair (approach edge → junction outgoing edge); count the "
      "vehicle on that approach and movement. Full-hour count = veh/h (each file "
      "spans one 3600 s hour). Peak-15-min flow = max over the four 900 s depart "
      "windows × 4.")
    w("")
    w("Provenance: route files under `sumo/` at commit "
      f"`{GIT_COMMIT}`: " + ", ".join(f"{k}=`{v.name}`" for k, v in DEMAND_FILES.items())
      + ".")
    w("")
    w("### Vehicles crossing this junction at all")
    w("")
    w("| demand level | all vehicles in file | cross this junction | share |")
    w("|---|---|---|---|")
    for level in DEMAND_FILES:
        o = offered[level]
        lab = level if level != "3x" else "3x (stress test)"
        w(f"| {lab} | {o['total_vehicles']} | {o['crossing']} | "
          f"{100*o['crossing']/o['total_vehicles']:.1f}% |")
    w("")
    w("### Per-approach flow (veh/h full hour) and peak-15-min flow ×4")
    w("")
    w("| demand level | approach | veh/h (full hour) | peak-15-min ×4 (veh/h) |")
    w("|---|---|---|---|")
    for level in DEMAND_FILES:
        o = offered[level]
        for name in APPROACHES:
            fh = o["by_approach"].get(name, 0)
            pk = o["peak15_x4"].get(name, 0)
            w(f"| {level} | {name} | {fh} | {pk} |")
    w("")
    w("### Per-movement flow (veh/h full hour), by approach and outgoing edge")
    w("")
    w("| demand level | approach | movement | outgoing edge | veh/h |")
    w("|---|---|---|---|---|")
    # invert OUT_MOVEMENT for the outgoing-edge column
    mv_to_edge = {}
    for e, d in OUT_MOVEMENT.items():
        for out_e, mv in d.items():
            mv_to_edge[(APPROACH_EDGES[e], mv)] = out_e
    for level in DEMAND_FILES:
        o = offered[level]
        for name in APPROACHES:
            rows = [(mv, cnt) for (ap, mv), cnt in o["by_mv"].items() if ap == name]
            rows.sort(key=lambda r: (MOVEMENT_ORDER.index(r[0])
                                     if r[0] in MOVEMENT_ORDER else 9))
            for mv, cnt in rows:
                w(f"| {level} | {name} | {mv} | "
                  f"`{mv_to_edge.get((name, mv), '?')}` | {cnt} |")
    w("")

    # ── 2b saturation flow ──
    w("## 2b — Saturation flow measured in SUMO")
    w("")
    w(f"Method: one SUMO run — net `osm.net.xml.gz`, 3x demand "
      f"(`{DEMAND_FILES['3x'].name}`), actuated **y3+skip** program "
      f"(`tls_actuated_y3_skip.add.xml`), seed {SIM_SEED}, "
      f"{sat_seconds} s, step-length {sat_step} s, `--time-to-teleport -1`. "
      f"For each incoming lane, record stop-line crossings (incoming lane → "
      f"internal junction lane) during a PROTECTED green ('G') while a standing "
      f"queue is present at green onset (`getLastStepHaltingNumber > 0`); EXCLUDE the "
      f"first 4 crossings of each green (start-up lost time). Discharge headway = "
      f"time between consecutive crossings while discharge stays saturated (a gap "
      f">4 s means the standing queue cleared, so that interval is excluded). "
      f"Saturation flow = 3600 / mean headway. (Instantaneous halting count at the "
      f"crossing moment is not used: a discharging vehicle is rolling, not halting.)")
    w("")
    w("| approach | lane | n headways | mean headway (s) | SD (s) | "
      "sat flow (veh/h/ln) |")
    w("|---|---|---|---|---|---|")
    for name, a in APPROACHES.items():
        for ln in a.lanes:
            hs = sat_head.get(ln, [])
            if len(hs) >= 2:
                m = statistics.mean(hs)
                sd = statistics.stdev(hs)
                sf = sat_flow.get(ln, 0)
                w(f"| {name} | `{ln}` | {len(hs)} | {m:.2f} | {sd:.2f} | {sf:.0f} |")
            else:
                w(f"| {name} | `{ln}` | {len(hs)} | — | — | "
                  f"insufficient saturated discharge |")
    w("")
    if fallback_lanes:
        for ln, (fb, sibs) in sorted(fallback_lanes.items()):
            w(f"> **Flagged fallback:** lane `{ln}` had too few saturated headways "
              f"(n<2), so its saturation flow is set to the mean of its measured "
              f"same-approach sibling lane(s) "
              f"({', '.join('`'+s+'`' for s in sibs)}) = **{fb:.0f} veh/h/ln**. "
              f"This is a fallback, not a direct measurement, and is used only in the "
              f"2c Y computation below.")
        w("")
    w(f"Literature comparison only (not an input): HCM base saturation flow is "
      f"{HCM_BASE} pc/h/ln (HCM). The measured lane values above come entirely from "
      f"the SUMO run described; HCM is cited for context, never used in any "
      f"calculation.")
    w("")

    # ── 2c critical flow ratios ──
    w("## 2c — Critical flow ratios")
    w("")
    w(f"Method: offered approach flows (2a) are split across lanes using the "
      f"proportion of vehicles that used each lane at the stop line in a **1x** "
      f"SUMO run (net + 1x demand + y3+skip, seed {SIM_SEED}, {usage_seconds} s). "
      f"Lane flow = approach veh/h × that lane's 1x usage share. For each phase, "
      f"y = max over the lanes it serves of (lane flow ÷ lane saturation flow); "
      f"for shared lanes all vehicles using the lane are counted. "
      f"Y = Σ y over the three phases. Lanes with too few measured headways use the "
      f"flagged same-approach sibling-mean fallback saturation flow (see 2b note).")
    w("")
    w("1x stop-line lane-usage shares (per approach, from the 1x run):")
    w("")
    w("| approach | lane | 1x crossings | share |")
    w("|---|---|---|---|")
    for name, a in APPROACHES.items():
        for ln in a.lanes:
            w(f"| {name} | `{ln}` | {lane_usage_1x.get(ln, 0)} | "
              f"{prop[name][ln]:.3f} |")
    w("")
    w("Per-lane flow (veh/h) and y-contribution by phase:")
    w("")
    w("| demand level | phase | served lanes | critical lane | lane flow (veh/h) "
      "| sat flow | y |")
    w("|---|---|---|---|---|---|---|")
    for level in DEMAND_FILES:
        lane_flow = per_lane_flow[level]
        for ph, (label, approaches) in PHASE_APPROACHES.items():
            lanes = []
            for nm in approaches:
                lanes.extend(APPROACHES[nm].lanes)
            if not lanes:
                w(f"| {level} | {ph} {label} | (tram + unprotected rights) | — | "
                  f"— | — | 0.000 |")
                continue
            # critical lane = argmax ratio (uses effective sat flow incl. fallback)
            crit, crit_y = None, -1
            for ln in lanes:
                sf = sat_flow_eff.get(ln, 0)
                r = lane_flow[ln] / sf if sf else 0
                if r > crit_y:
                    crit, crit_y = ln, r
            sf = sat_flow_eff.get(crit, 0)
            flag = " (fallback)" if crit in fallback_lanes else ""
            w(f"| {level} | {ph} {label} | {','.join(l.split('_')[-1] for l in lanes)} "
              f"| `{crit}`{flag} | {lane_flow[crit]:.0f} | {sf:.0f} | {crit_y:.3f} |")
    w("")
    w("Y and feasibility, per demand level:")
    w("")
    w("| demand level | y(Meltem) | y(Tram+rights) | y(Baha) | Y | "
      f"1−L/C₆₀={limits[60]:.3f} | 1−L/C₉₀={limits[90]:.3f} | "
      f"1−L/C₁₂₀={limits[120]:.3f} |")
    w("|---|---|---|---|---|---|---|---|")
    for level in DEMAND_FILES:
        ys = cfr[level]["y_per_phase"]
        Y = cfr[level]["Y"]
        def fb(lim):
            return "feasible" if Y <= lim else "INFEASIBLE"
        w(f"| {level} | {ys[0]:.3f} | {ys[1]:.3f} | {ys[2]:.3f} | **{Y:.3f}** | "
          f"{fb(limits[60])} | {fb(limits[90])} | {fb(limits[120])} |")
    w("")
    w(f"L = {L} s is 3 × 3 s yellow per cycle, a **lower bound** on total lost "
      f"time; real lost time (start-up + clearance + all-red) is larger, so the "
      f"true feasible Y is lower than shown. Green time used for the tram-service "
      f"phase is **not** included in L and not charged to any car phase.")
    w("")
    w("## Provenance summary")
    w("")
    w(f"- Offered demand: route files under `sumo/`, commit `{GIT_COMMIT}` "
      f"(2a table lists each file).")
    w(f"- Saturation flow: SUMO {sat_seconds} s run, 3x demand, y3+skip, "
      f"seed {SIM_SEED}, step {sat_step} s, commit `{GIT_COMMIT}`.")
    w(f"- Lane usage for flow→lane assignment: SUMO {usage_seconds} s run, 1x "
      f"demand, y3+skip, seed {SIM_SEED}, commit `{GIT_COMMIT}`.")
    w(f"- HCM 1900 pc/h/ln: literature (HCM), comparison only, not an input.")
    w("- Demand is synthetic/PROVISIONAL; no interpretation beyond the numbers.")
    w("")
    return "\n".join(lines)


def main():
    print("[2a] offered demand from route files ...")
    offered = offered_demand()
    for level in DEMAND_FILES:
        o = offered[level]
        print(f"   {level}: total={o['total_vehicles']} crossing={o['crossing']} "
              f"by_approach={o['by_approach']}")

    print("[2c-prep] 1x lane-usage sim (3600 s, seed 42) ...")
    lane_usage_1x, _ = run_crossing_sim(
        str(DEMAND_FILES["1x"]), sim_seconds=3600, step_length=1.0,
        measure_saturation=False)
    print(f"   1x lane usage: {lane_usage_1x}")

    SAT_SECONDS = 3600
    SAT_STEP = 0.25
    print(f"[2b] 3x saturation-flow sim ({SAT_SECONDS} s, step {SAT_STEP}, "
          f"seed 42) ...")
    _, sat_head = run_crossing_sim(
        str(DEMAND_FILES["3x"]), sim_seconds=SAT_SECONDS, step_length=SAT_STEP,
        measure_saturation=True)
    sat_flow = {}
    for ln, hs in sat_head.items():
        if len(hs) >= 2:
            sat_flow[ln] = 3600.0 / statistics.mean(hs)
    print(f"   sat flow (veh/h/ln): "
          f"{ {k: round(v) for k, v in sat_flow.items()} }")

    print("[2c] critical flow ratios ...")
    cfr, per_lane_flow, prop, sat_flow_eff, fallback_lanes = critical_flow_ratios(
        offered, lane_usage_1x, sat_flow)
    if fallback_lanes:
        for ln, (fb, sibs) in fallback_lanes.items():
            print(f"   fallback: {ln} -> {fb:.0f} veh/h/ln (mean of {sibs})")
    for level in DEMAND_FILES:
        print(f"   {level}: Y={cfr[level]['Y']:.3f} "
              f"y_per_phase={ {k: round(v,3) for k,v in cfr[level]['y_per_phase'].items()} }")

    md = write_md(offered, sat_flow, sat_head, cfr, per_lane_flow, prop,
                  lane_usage_1x, sat_flow_eff, fallback_lanes,
                  SAT_SECONDS, SAT_STEP, 3600)
    out_path = RL_DIR / "results" / "demand_saturation.md"
    out_path.write_text(md)
    print(f"[done] wrote {out_path}")


if __name__ == "__main__":
    main()
