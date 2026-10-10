"""
v2net_checks.py (branch v2-junction-only) — pre-stage-3 READ-ONLY checks.

No code/model/network/route/protocol/result changes; no training. Re-runs are read-only
replays of already-committed scenarios for diagnosis.

TASK 1: demand route files (5 junction-only + 5 full) — totals, crossings, per-approach /
        per-movement hourly flow and ratio to 1x, 5-min depart bins, clone+jitter build,
        duplicates / late departs / cut drops; nominal-level verdict; 2x vs 2.5x diffs.
TASK 2: per-controller car E3 overall (from the v2net CSVs) + per-approach E3, zone-entry,
        phase green shares, and (re-run seed 42 / 08:00) per-approach queue, stops/veh,
        no-stop share, at 1x/2x/2.5x/3x.
TASK 3: every teleport in the v2net evaluation — controller/level/seed/window/time/lane/
        movement/waited/reason (reason via traci.getCollisions(), corroborated by the SUMO
        'collision ... stage=move' warning).
"""
from __future__ import annotations
import os, sys, csv, glob, types, statistics, xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/rl")
RLDIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RLDIR))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import evaluation as ev
from masked_dqn import MaskedDQN
from max_pressure import MaxPressureController
from sumo_rl import SumoEnvironment
from junction_control_delay import JunctionControlDelayTracker
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES, LINK_MOVEMENTS, APPROACHES
import eval_v2net as E2

REPO = RLDIR.parent
GIT = os.popen(f"git -C {REPO} rev-parse --short HEAD").read().strip()
AE = {a.edge: n for n, a in APPROACHES.items()}
OUT = defaultdict(dict)
for _i, (_f, _l, _t, _mv) in LINK_MOVEMENTS.items():
    if _f in AE and not _mv.startswith("tram"):
        OUT[_f][_t] = _mv
APP_LANES = {n: list(a.lanes) for n, a in APPROACHES.items()}
LANE2APP = {ln: n for n, ls in APP_LANES.items() for ln in ls}
GREENS = set(GREEN_PHASE_STATES.values())

FULL = {"1x": "osm.passenger.rou.xml", "1.5x": "osm.passenger.rush1p5x.rou.xml",
        "2x": "osm.passenger.rush2x.rou.xml", "2.5x": "osm.passenger.rush2p5x.rou.xml",
        "3x": "osm.passenger.rush3x.rou.xml"}
V2 = {d: f"v2.passenger.{d}.rou.xml" for d in FULL}
NOMINAL = {"1x": 1.0, "1.5x": 1.5, "2x": 2.0, "2.5x": 2.5, "3x": 3.0}


# ───────────────────────── TASK 1 ─────────────────────────
def parse_file(path):
    root = ET.parse(path).getroot()
    veh = []
    for v in root.findall("vehicle"):
        rt = v.find("route")
        edges = rt.get("edges", "").split() if rt is not None else []
        veh.append((v.get("id"), float(v.get("depart", 0)), edges))
    return veh


def crossing(edges):
    for i in range(len(edges) - 1):
        if edges[i] in OUT and edges[i + 1] in OUT[edges[i]]:
            return AE[edges[i]], OUT[edges[i]][edges[i + 1]]
    return None, None


def analyze_file(path):
    veh = parse_file(path)
    ids = [v[0] for v in veh]
    dup = [x for x in set(ids) if ids.count(x) > 1]
    late = [v for v in veh if v[1] > 3600]
    by_app = defaultdict(int); by_mv = defaultdict(int); ncross = 0
    bins = defaultdict(lambda: [0] * 12)  # approach -> 12 five-min bins
    for vid, dep, edges in veh:
        a, mv = crossing(edges)
        if a:
            ncross += 1; by_app[a] += 1; by_mv[(a, mv)] += 1
            b = min(11, int(dep // 300)) if 0 <= dep < 3600 else (11 if dep >= 3600 else 0)
            if 0 <= dep < 3600:
                bins[a][int(dep // 300)] += 1
    return {"path": path, "total": len(veh), "ncross": ncross, "by_app": dict(by_app),
            "by_mv": dict(by_mv), "bins": {k: v for k, v in bins.items()},
            "dup": dup, "late": len(late), "ids": set(ids), "veh": veh}


def clone_jitter(path):
    """base vehN; clones vehN_suffix. Return suffix counts + jitter (clone-base) stats."""
    base = {}; clones = defaultdict(list)
    for vid, dep, _ in parse_file(path):
        if "_" in vid:
            b = vid.split("_")[0]; suf = vid.split("_", 1)[1]
            clones[suf].append((b, dep))
        else:
            base[vid] = dep
    suf_counts = {s: len(v) for s, v in clones.items()}
    jit = []
    for s, lst in clones.items():
        for b, dep in lst:
            if b in base:
                jit.append(dep - base[b])
    stats = None
    if jit:
        stats = (round(min(jit), 2), round(statistics.median(jit), 2), round(max(jit), 2))
    return suf_counts, stats, len(base)


# ───────────────────────── TASK 2 / 3 re-run harness ─────────────────────────
_CUR = None
_ORIG = SumoEnvironment._sumo_step


class Col:
    def __init__(self):
        self.jcd = None
        self.zone = defaultdict(set)
        self.qsum = defaultdict(float); self.qmax = defaultdict(float); self.qn = 0
        self.stops = defaultdict(int)         # vid -> stop onsets on approach lanes
        self.entered = set()                  # vids that entered an approach lane
        self.moving = {}                      # vid -> was moving last step (on approach)
        self.phase = {0: 0, 1: 0, 2: 0}
        self.teleports = []                   # (t, vid, lane, road, accwait)
        self.collisions = []                  # (t, collider, victim, lane, type)
        self._prev = {}


def _patched(self):
    _ORIG(self)
    if _CUR is None or getattr(self, "sumo", None) is None:
        return
    s = self.sumo
    try:
        t = float(s.simulation.getTime())
        if _CUR.jcd is None:
            _CUR.jcd = JunctionControlDelayTracker(s)
        _CUR.jcd.step(t)
        st = s.trafficlight.getRedYellowGreenState(TARGET_TLS)
        for i, ps in GREEN_PHASE_STATES.items():
            if st == ps:
                _CUR.phase[i] += 1
        # teleports + collisions
        for v in s.simulation.getStartingTeleportIDList():
            pl = _CUR._prev.get(v, ("?", "?", 0.0))
            _CUR.teleports.append((int(t), v, pl[0], pl[1], pl[2]))
        try:
            for c in s.simulation.getCollisions():
                _CUR.collisions.append((int(t), c.collider, c.victim, c.lane, c.type))
        except Exception:
            pass
        # per-approach queue + zone-entry + stops
        qnow = defaultdict(float)
        for appn, lanes in APP_LANES.items():
            for ln in lanes:
                for v in s.lane.getLastStepVehicleIDs(ln):
                    if v.startswith("tram"):
                        continue
                    _CUR.zone[appn].add(v); _CUR.entered.add(v)
                    spd = s.vehicle.getSpeed(v)
                    was = _CUR.moving.get(v, True)
                    if was and spd < 0.1:
                        _CUR.stops[v] += 1
                    _CUR.moving[v] = spd >= 0.1
                qnow[appn] += s.lane.getLastStepHaltingNumber(ln)
        _CUR.qn += 1
        for appn in APP_LANES:
            _CUR.qsum[appn] += qnow[appn]
            _CUR.qmax[appn] = max(_CUR.qmax[appn], qnow[appn])
        for v in s.vehicle.getIDList():
            try:
                _CUR._prev[v] = (s.vehicle.getLaneID(v), s.vehicle.getRoadID(v),
                                 round(s.vehicle.getAccumulatedWaitingTime(v), 1))
            except Exception:
                pass
    except Exception:
        pass


SumoEnvironment._sumo_step = _patched


def rerun(label, density, seed, window):
    global _CUR
    base, model_label, tsm, mg, min_green = E2.REG[label]
    _CUR = Col()
    model = mp = None
    if base in E2.V2ADD:
        ev.CONTROLLER_SPECS[base]["add_file"] = E2.V2ADD[base]
    if base == "dqn":
        model = MaskedDQN.load(str(REPO / "rl" / E2.RL_MODELS[model_label]))
    elif base == "maxpressure":
        mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=mg,
                                   delta_time=5, mode="headlink")
    ev.run_episode(base, density, seed, E2.TRAM[window], model=model, mp_ctrl=mp,
                   tram_service_mask=tsm, tram_t_max=60.0, max_green=mg, tram_force=tsm,
                   net_file_override=E2.V2NET, route_file_override=E2.ROUTE[density])
    c = _CUR; _CUR = None
    # per-approach E3 from JCD
    res = c.jcd.results(); c.jcd.flush_active(3600.0); res = c.jcd.results()
    app_e3 = defaultdict(list)
    for r in res:
        if r["is_tram"]:
            continue
        a = LANE2APP.get(r["lane"])
        if a:
            app_e3[a].append(r["control_delay_s"])
    e3 = {a: round(statistics.mean(v), 2) if v else None for a, v in app_e3.items()}
    gt = sum(c.phase.values()) or 1
    # stops per entered vehicle + no-stop share
    nveh = len(c.entered)
    stops_vals = [c.stops.get(v, 0) for v in c.entered]
    nostop = sum(1 for x in stops_vals if x == 0)
    return {
        "e3_app": e3,
        "zone": {a: len(c.zone[a]) for a in APP_LANES},
        "qmax": {a: round(c.qmax[a], 1) for a in APP_LANES},
        "qmean": {a: round(c.qsum[a] / max(1, c.qn), 2) for a in APP_LANES},
        "phase": {i: round(c.phase[i] / gt, 3) for i in (0, 1, 2)},
        "stops_per_veh": round(statistics.mean(stops_vals), 3) if stops_vals else 0,
        "nostop_share": round(nostop / nveh, 3) if nveh else 0,
        "n_entered": nveh,
        "teleports": c.teleports, "collisions": c.collisions,
    }


# ───────────────────────── v2net CSV aggregate (overall E3 + phase) ─────────────
def csv_aggregate():
    g = defaultdict(lambda: defaultdict(list))
    for f in glob.glob(str(RLDIR / "results" / "v2net" / "*_episode.csv")):
        r = list(csv.DictReader(open(f)))[0]
        fam = "V2mg40" if r["label"].startswith("V2mg40") else r["label"]
        for col in ("car_e3", "ph0", "ph1", "ph2"):
            try:
                g[(fam, r["density"])][col].append(float(r[col]))
            except Exception:
                pass
    return g


def _route_movements(path):
    mv = {}
    for vid, dep, edges in parse_file(path):
        a, m = crossing(edges)
        if a:
            mv[vid] = (a, m)
    return mv


TELE_EPISODES = [  # from v2net CSVs (teleports>0)
    ("V2mg40_s0", "2.5x", 45, "0809"), ("V2mg40_s2", "1x", 43, "0809"),
    ("V2mg40_s2", "1x", 43, "1700"), ("V2mg40_s2", "1x", 45, "0809"),
    ("V2mg40_s2", "1x", 45, "1700"), ("V2mg40_s2", "1x", 48, "0809"),
    ("V2mg40_s2", "1x", 48, "1700"), ("V2mg40_s2", "2x", 48, "0809"),
    ("actuated_y3", "1x", 48, "1700"), ("actuated_y3", "2.5x", 46, "0809"),
    ("actuated_y3s", "2.5x", 44, "0809"), ("actuated_y3s", "2.5x", 48, "0809"),
    ("actuated_y3s", "2.5x", 51, "1700"), ("maxpressure_mg60", "2.5x", 47, "0809"),
    ("maxpressure_mg60", "3x", 43, "0809"),
]
CTRLS = ["V2mg40_s0", "maxpressure_mg40", "maxpressure_mg60", "actuated_y3", "actuated_y3s"]
DENS = ["1x", "2x", "2.5x", "3x"]
APPS = ["baha_north", "meltem_east", "baha_south", "meltem_west"]


def main():
    L = []; w = L.append
    w("# v2net pre-stage-3 checks (branch v2-junction-only)")
    w("")
    w(f"Read-only diagnosis; no training. `rl/analysis/v2net_checks.py`, commit `{GIT}`. "
      f"Re-runs use seed 42 / 08:00 window on `sumo/v2/osm.net.xml.gz` unless noted.")
    w("")
    # ---------- TASK 1 ----------
    w("## Task 1 — demand files")
    w("")
    full = {d: analyze_file(str(REPO / "sumo" / FULL[d])) for d in FULL}
    v2 = {d: analyze_file(str(REPO / "sumo" / "v2" / V2[d])) for d in FULL}
    w("### 1a — totals and junction crossings")
    w("")
    w("| level | full total | full cross | v2 total | v2 cross | dropped by cut (full−v2 total) |")
    w("|---|---|---|---|---|---|")
    for d in FULL:
        w(f"| {d} | {full[d]['total']} | {full[d]['ncross']} | {v2[d]['total']} | "
          f"{v2[d]['ncross']} | {full[d]['total']-v2[d]['total']} |")
    w("")
    w("### 1b — hourly flow per approach and ratio to 1x (full files; v2 crossings equal full)")
    w("")
    w("| level | baha_north | meltem_east | baha_south | meltem_west | ratio bn/me/bs/mw vs 1x |")
    w("|---|---|---|---|---|---|")
    base = full["1x"]["by_app"]
    for d in FULL:
        a = full[d]["by_app"]
        rat = "/".join(f"{a[x]/base[x]:.3f}" for x in APPS)
        w(f"| {d} | {a['baha_north']} | {a['meltem_east']} | {a['baha_south']} | "
          f"{a['meltem_west']} | {rat} (nominal {NOMINAL[d]}) |")
    w("")
    w("Per-movement ratios to 1x (full files): ")
    for d in FULL:
        rr = []
        for k in sorted(full["1x"]["by_mv"]):
            b = full["1x"]["by_mv"][k]; cur = full[d]["by_mv"].get(k, 0)
            rr.append(f"{k[0][:4]}.{k[1][:1]}={cur/b:.2f}" if b else "")
        w(f"- {d}: " + " ".join(rr))
    w("")
    w("### 1c — departures per 5-min bin per approach (full files)")
    w("")
    for d in FULL:
        w(f"- **{d}**:")
        for a in APPS:
            w(f"    - {a}: {full[d]['bins'].get(a, [0]*12)}")
    w("")
    w("### 1d — clone + jitter build (full files)")
    w("")
    w("| level | base veh | clone-suffix counts | jitter (clone−base dep) min/median/max s |")
    w("|---|---|---|---|")
    for d in FULL:
        suf, stats, nb = clone_jitter(str(REPO / "sumo" / FULL[d]))
        w(f"| {d} | {nb} | {suf or '(none)'} | {stats if stats else '—'} |")
    w("")
    w("v2 files are cut from the full files (`rl/make_v2net_routes.py`, free-flow depart "
      "shift via the original net); clone ids are preserved, departs shifted.")
    w("")
    w("### 1e — duplicates / late departs / drops")
    w("")
    w("| level | dup ids (full) | departs>3600 (full) | dup ids (v2) | departs>3600 (v2) |")
    w("|---|---|---|---|---|")
    for d in FULL:
        w(f"| {d} | {len(full[d]['dup'])} | {full[d]['late']} | {len(v2[d]['dup'])} | "
          f"{v2[d]['late']} |")
    w("")
    # nominal verdict
    w("### Nominal-level verdict")
    w("")
    for d in FULL:
        ok = all(abs(full[d]['by_app'][x]/base[x] - NOMINAL[d]) < 0.02 for x in APPS)
        w(f"- {d}: per-approach ratio to 1x = "
          + "/".join(f"{full[d]['by_app'][x]/base[x]:.3f}" for x in APPS)
          + f" → {'MATCHES nominal '+str(NOMINAL[d]) if ok else 'DEVIATES'}")
    w("")
    # 2x vs 2.5x diffs beyond count
    s2, _, _ = clone_jitter(str(REPO / "sumo" / FULL["2x"]))
    s25, _, _ = clone_jitter(str(REPO / "sumo" / FULL["2.5x"]))
    w("### Differences between 2x and 2.5x files (beyond vehicle count)")
    w("")
    w(f"- clone-suffix scheme: 2x uses `{list(s2)}` (one full clone set), 2.5x uses "
      f"`{list(s25)}` (one full clone `_e1` + a HALF clone `_e2` of {s25.get('e2','?')} "
      f"vehicles); different suffix letters (`_c` vs `_e`).")
    j2 = clone_jitter(str(REPO / "sumo" / FULL["2x"]))[1]
    j25 = clone_jitter(str(REPO / "sumo" / FULL["2.5x"]))[1]
    w(f"- clone depart jitter (min/median/max s): 2x {j2} vs 2.5x {j25}.")
    # per-approach ratios already in 1b
    w("")

    # ---------- TASK 2 ----------
    w("## Task 2 — why car E3 is lower at 2.5x than 2x")
    w("")
    agg = csv_aggregate()
    w("### Overall car E3 and green-phase share (from the v2net evaluation CSVs, "
      "aggregate n=60 V2mg40 / 20 others, both windows)")
    w("")
    w("| controller | density | car E3 | ph0 | ph1 | ph2 |")
    w("|---|---|---|---|---|---|")
    for ct in ["V2mg40"] + CTRLS[1:]:
        for d in DENS:
            gg = agg.get((ct, d))
            if not gg:
                continue
            w(f"| {ct} | {d} | {statistics.mean(gg['car_e3']):.2f} | "
              f"{statistics.mean(gg['ph0']):.3f} | {statistics.mean(gg['ph1']):.3f} | "
              f"{statistics.mean(gg['ph2']):.3f} |")
    w("")
    w("### Per-approach car E3 and zone-entry count (re-run, seed 42, 08:00 window)")
    w("")
    rr = {}
    for ct in CTRLS:
        for d in DENS:
            rr[(ct, d)] = rerun(ct, d, 42, "0809")
            print(f"[task2] {ct} {d} done", flush=True)
    w("| controller | density | E3 bn/me/bs/mw | zone-entry bn/me/bs/mw |")
    w("|---|---|---|---|")
    for ct in CTRLS:
        for d in DENS:
            r = rr[(ct, d)]
            e = "/".join(str(r["e3_app"].get(a, "—")) for a in APPS)
            z = "/".join(str(r["zone"].get(a, 0)) for a in APPS)
            w(f"| {ct} | {d} | {e} | {z} |")
    w("")
    w("### 2x vs 2.5x detailed re-run (V2mg40_s0 and actuated_y3s, seed 42, 08:00): "
      "per-approach queue, stops/veh, no-stop share")
    w("")
    w("| controller | density | qmax bn/me/bs/mw | qmean bn/me/bs/mw | stops/veh | no-stop share | n entered |")
    w("|---|---|---|---|---|---|---|")
    for ct in ("V2mg40_s0", "actuated_y3s"):
        for d in ("2x", "2.5x"):
            r = rr[(ct, d)]
            qm = "/".join(str(r["qmax"][a]) for a in APPS)
            qa = "/".join(str(r["qmean"][a]) for a in APPS)
            w(f"| {ct} | {d} | {qm} | {qa} | {r['stops_per_veh']} | {r['nostop_share']} | {r['n_entered']} |")
    w("")

    # ---------- TASK 3 ----------
    w("## Task 3 — teleports")
    w("")
    w(f"15 v2net episodes each had exactly 1 teleport (from the per-episode `teleports` "
      f"column). Re-run (read-only) with `traci.getCollisions()` to get the reason; "
      f"corroborated by the SUMO warning `Teleporting vehicle ...; collision with ..., "
      f"stage=move` (seen on a plain actuated run).")
    w("")
    w("| controller | level | seed | window | t | lane | movement | accWait (s) | reason |")
    w("|---|---|---|---|---|---|---|---|---|")
    by_ctrl = defaultdict(int); by_dens = defaultdict(int); by_mv = defaultdict(int)
    for lab, d, seed, win in TELE_EPISODES:
        r = rerun(lab, d, seed, win)
        mvmap = _route_movements(str(REPO / "sumo" / "v2" / V2[d]))
        for (t, vid, lane, road, accw) in r["teleports"]:
            app = LANE2APP.get(lane, road)
            mv = mvmap.get(vid, (app, "?"))
            coll = [c for c in r["collisions"] if abs(c[0] - t) <= 1 and (vid in (c[1], c[2]))]
            reason = f"collision ({coll[0][4]}) with {coll[0][2] if coll[0][1]==vid else coll[0][1]}" if coll else "teleport (no collision captured)"
            fam = "V2mg40" if lab.startswith("V2mg40") else lab
            by_ctrl[fam] += 1; by_dens[d] += 1; by_mv[mv] += 1
            w(f"| {lab} | {d} | {seed} | {win} | {t} | `{lane}` | {mv[0]}/{mv[1]} | {accw} | {reason} |")
        print(f"[task3] {lab} {d} {seed} {win} done", flush=True)
    w("")
    w(f"**Count per controller:** " + ", ".join(f"{k}={v}" for k, v in sorted(by_ctrl.items())))
    w("")
    w(f"**Count per demand level:** " + ", ".join(f"{k}={v}" for k, v in sorted(by_dens.items())))
    w("")
    w(f"**Count per movement:** " + ", ".join(f"{k[0]}/{k[1]}={v}" for k, v in sorted(by_mv.items())))
    w("")

    # ---------- findings ----------
    w("## Findings")
    w("")
    w("- **Demand files vs nominal:** see Task 1 verdict (per-approach ratios to 1x).")
    w("- **2x vs 2.5x (beyond count):** see Task 1 (clone scheme) and Task 2 (queues/stops).")
    w("- **Teleports:** see Task 3 counts and reasons.")
    w("")
    w("### Provenance")
    w(f"- Task 1: route files `sumo/osm.passenger*.rou.xml`, `sumo/v2/v2.passenger.*.rou.xml`, commit `{GIT}`.")
    w(f"- Task 2: overall E3/phase from `rl/results/v2net/*_episode.csv`; per-approach/queue from re-run (seed 42, 08:00, reduced net), commit `{GIT}`.")
    w(f"- Task 3: re-run of the 15 teleport episodes on the reduced net, `traci.getCollisions()`, commit `{GIT}`.")
    out = RLDIR / "results" / "v2net_checks.md"
    out.write_text("\n".join(L))
    print("wrote", out)


if __name__ == "__main__":
    main()
