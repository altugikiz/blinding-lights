"""
capacity_run.py (branch real-plan-prep) — STEP 3 descriptive capacity check. ONE episode per call.
No RL, no training, no study/hypothesis; nothing existing is modified.

Controllers on the REAL-PLAN program (sumo/v2s/tls_real_plan.add.xml, programID real_plan),
driven by TraCI at 1 s resolution; yellow 3 s + all-red 3 s on every switch; decisions are only
taken in green (green_only semantics); overlay --collision.check-junctions true
--collision.action warn; SUMO options identical to sumo-rl's launch (max-depart-delay -1,
waiting-time-memory 1000, time-to-teleport -1, --no-warnings, --seed <seed>):

  fixed_max  P1 55 / P2 45 / P3 30 / P4 30, sequence P1->P2->P3->P4. Tram phase PT inserted ONLY
             when the tram 60 s rule forces it (a tram within 12 m of its stop line and stopped
             (<0.1 m/s) for >= 60 s accumulated — the existing tls_env.tram_max_stopline_wait
             definition, here sampled every 1 s), after the current green has run >= 8 s.
  fixed_min  identical, every green 8 s (lower-bound check).
  actuated   every green >= 8 s; at 8, 13, 18, ... s: extend 5 s while ANY vehicle is halting
             (<0.1 m/s) on the phase's approach lanes, up to the phase max (55/45/30/30);
             sequence P1->P2->P3->P4 (no skipping). PT is called on tram DETECTION: any tram
             within 12 m of its stop line (any speed), after the current green has run >= 8 s.
  PT rule (all three; the plan gives NO PT limits -> ASSUMED): PT green >= 8 s, ends as soon as
             no tram is within 12 m of a stop line, hard cap 30 s. After PT the sequence continues
             with the successor of the phase PT interrupted.

Reference (existing generated 3-phase plan): mp_ref = plain Max-Pressure headlink mg60 through the
existing evaluation.run_episode path (v2s, all_red_s=3, decision_mode green_only, same overlay),
exactly as eval_study_d_run.py label maxpressure_mg60; only a read-only per-second recorder is added.

Metrics: arrived/scheduled cars (tripinfo / demand-file count), gridlock = arrived < 0.9*scheduled
(canonical Definition A), car E3 and tram delay (JunctionControlDelayTracker, JCD_FREE_SPD), max
queue per approach (halting vehicles on the approach edge + its 200 m-zone upstream edges from
approach_defs, max over seconds), end-of-hour insertion backlog per approach, per-phase green
seconds / cycles / residual-queue share / discharged vehicles (for the degree-of-saturation
estimate done in summarize.py), collisions.
"""
from __future__ import annotations
import os, sys, csv, json, argparse, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[2]
RES = REPO / "rl" / "results" / "real_plan_prep"
ADD = REPO / "sumo" / "v2s" / "tls_real_plan.add.xml"
ADD_US = REPO / "sumo" / "v2s" / "tls_real_plan_uturn_sens.add.xml"   # SENSITIVITY only
DEMAND_DIR = RES / "demand"
TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
LEVELNUM = {"1x": 1.0, "1.5x": 1.5, "2x": 2.0, "2.5x": 2.5, "3x": 3.0}
OVERLAY = "--collision.check-junctions true --collision.action warn"
YELLOW_S, ALLRED_S, MIN_G = 3, 3, 8
PT_MIN, PT_MAX = 8, 30          # ASSUMED (plan gives no PT limits)
NEAR_M = 12.0                   # tls_env.tram_max_stopline_wait default
TRAM_T = 60.0                   # existing 60 s tram rule
EXT_S = 5
MAXG = {"P1": 55, "P2": 45, "P3": 30, "P4": 30}
SEQ = ["P1", "P2", "P3", "P4"]
REAL_GREEN = {"P1": [15, 16, 17, 18], "P2": [4, 5, 6, 7, 8], "P3": [11, 12, 13], "P4": [0, 1, 2],
              "PT": [4, 5, 6, 7, 10, 15, 16, 17, 20]}
REAL_GREEN_US = {"P1": REAL_GREEN["P1"] + [19], "P2": REAL_GREEN["P2"] + [9],
                 "P3": REAL_GREEN["P3"] + [14], "P4": REAL_GREEN["P4"] + [3], "PT": REAL_GREEN["PT"]}
TRAM_LANES = {"963340892#11_0": None, "963340891#3_0": None}
APPROACH_EDGE = {"north": "336112873#4", "east": "91763916#5", "south": "91763930#2",
                 "west": "963338738#0"}
UTURN_PAIRS = {("336112873#4", "91763930#6"), ("91763916#5", "963338738#3"),
               ("91763930#2", "336112873#8"), ("963338738#0", "91763916#7")}


def demand_file(density, seed):
    import make_v2_demand
    DEMAND_DIR.mkdir(parents=True, exist_ok=True)
    out = DEMAND_DIR / f"gen_{LEVELNUM[density]}_{seed}.rou.xml"
    if not out.exists():
        make_v2_demand.generate(LEVELNUM[density], seed, str(out))
    return str(out)


def tram_file(window):
    return str(REPO / "sumo" / "v2" / f"v2.tram.{window}.rou.xml")


# ── shared per-second recorder ──────────────────────────────────────────────────
class Recorder:
    """Read-only per-second recorder. phase_links: {phase: [green link idx]} used to identify the
    active green from the RYG state (a state is phase p iff its G/g set == phase_links[p])."""

    def __init__(self, sumo, phase_links, route_file):
        from approach_defs import APPROACHES
        self.s = sumo
        self.phase_links = {p: frozenset(v) for p, v in phase_links.items()}
        self.by_set = {v: p for p, v in self.phase_links.items()}
        cl = sumo.trafficlight.getControlledLinks(TLS)
        self.link_from = {i: l[0][0] for i, l in enumerate(cl)}
        self.link_to_edge = {i: l[0][1].rsplit("_", 1)[0] for i, l in enumerate(cl)}
        self.phase_lanes = {p: sorted({self.link_from[i] for i in v if i not in (10, 20)})
                            for p, v in self.phase_links.items()}
        self.app_edges = {}
        for a, e in APPROACH_EDGE.items():
            ap = [x for x in APPROACHES.values() if x.edge == e][0]
            self.app_edges[a] = [e] + list(ap.zone_upstream.keys())
        self.max_queue = {a: 0 for a in APPROACH_EDGE}
        self.lanes_all = sorted({l for v in self.phase_lanes.values() for l in v})
        self.prev_all = set()
        self.cur_phase = None; self.cur_start = None; self.occ = []   # phase occurrences
        self.cur_cross = 0
        self.states = []
        self.coll_normal = 0; self.coll_internal = 0
        # vehicle -> approach for backlog attribution
        self.veh_app = {}
        rev = {e: a for a, e in APPROACH_EDGE.items()}
        for v in ET.parse(route_file).getroot().findall("vehicle"):
            es = v.find("route").get("edges").split()
            for x, y in zip(es, es[1:]):
                if x in rev and (x, y) not in UTURN_PAIRS:
                    self.veh_app[v.get("id")] = rev[x]; break
                if x in rev:
                    self.veh_app[v.get("id")] = rev[x] + "(U-turn)"; break

    def _halting_nonuturn(self, lane):
        n = 0
        for vid in self.s.lane.getLastStepVehicleIDs(lane):
            try:
                if self.s.vehicle.getSpeed(vid) >= 0.1:
                    continue
                r = self.s.vehicle.getRoute(vid); k = self.s.vehicle.getRouteIndex(vid)
                if k + 1 < len(r) and (r[k], r[k + 1]) in UTURN_PAIRS:
                    continue
                n += 1
            except Exception:
                pass
        return n

    def step(self, t):
        s = self.s
        st = s.trafficlight.getRedYellowGreenState(TLS)
        self.states.append((int(t), st))
        gset = frozenset(i for i, c in enumerate(st) if c in "Gg")
        has_y = "y" in st or "Y" in st
        ph = self.by_set.get(gset) if not has_y else None
        # crossings: vehicles that left a phase lane since last second
        # (union over all approach lanes, so a lane change on the approach is NOT a crossing;
        #  a vehicle can only leave the approach-lane union through the junction)
        now_all = set()
        for l in self.lanes_all:
            now_all.update(s.lane.getLastStepVehicleIDs(l))
        crossed = len(self.prev_all - now_all)
        self.prev_all = now_all
        if ph is not None and ph != self.cur_phase:
            self._close(t)
            self.cur_phase, self.cur_start, self.cur_cross = ph, t, 0
        elif self.cur_phase is not None and ph is None and not has_y and gset - self.phase_links[self.cur_phase]:
            self._close(t)
        if self.cur_phase is not None:
            if ph == self.cur_phase:
                self.cur_green_end = t
            self.cur_cross += crossed
            # residual queue measured at the last green second
            if ph == self.cur_phase:
                self.cur_resid = sum(self._halting_nonuturn(l) for l in self.phase_lanes[self.cur_phase])
        for a, edges in self.app_edges.items():
            q = sum(s.edge.getLastStepHaltingNumber(e) for e in edges)
            if q > self.max_queue[a]:
                self.max_queue[a] = q
        for c in s.simulation.getCollisions():
            if getattr(c, "lane", "").startswith(":"):
                self.coll_internal += 1
            else:
                self.coll_normal += 1

    def _close(self, t):
        if self.cur_phase is not None:
            g = int(getattr(self, "cur_green_end", t) - self.cur_start + 1)
            self.occ.append({"phase": self.cur_phase, "start": self.cur_start, "green_s": g,
                             "discharged": self.cur_cross,
                             "residual_queue": getattr(self, "cur_resid", 0)})
        self.cur_phase = None

    def finish(self, t):
        self._close(t)
        try:
            pend = list(self.s.simulation.getPendingVehicles())
        except Exception:
            pend = []
        bl = {}
        for v in pend:
            a = self.veh_app.get(v, "other")
            bl[a] = bl.get(a, 0) + 1
        return bl


# ── real-plan controller ────────────────────────────────────────────────────────
class RealPlanController:
    def __init__(self, sumo, mode, phase_idx):
        self.s, self.mode, self.pi = sumo, mode, phase_idx
        self.state = "green"; self.cur = "P1"; self.el = 0; self.after_pt = None
        self.next = None; self.tram_wait = {}; self.n_pt = 0; self.n_forced = 0
        self.s.trafficlight.setPhase(TLS, self.pi["P1"])
        self.trans_t = 0

    def _trams_near(self):
        near, waiting = False, set()
        for lane in TRAM_LANES:
            L = self.s.lane.getLength(lane)
            for v in self.s.lane.getLastStepVehicleIDs(lane):
                d = L - self.s.vehicle.getLanePosition(v)
                if d <= NEAR_M:
                    near = True
                    if self.s.vehicle.getSpeed(v) < 0.1:
                        waiting.add(v)
        for v in waiting:
            self.tram_wait[v] = self.tram_wait.get(v, 0) + 1
        for v in list(self.tram_wait):
            if v not in waiting:
                del self.tram_wait[v]
        return near, (max(self.tram_wait.values()) if self.tram_wait else 0)

    def _queued(self, p, rec):
        # any halting vehicle on the phase's approach lanes (U-turn vehicles included: they are
        # physically queued on the lane, and a real loop detector would see them)
        return any(self.s.lane.getLastStepHaltingNumber(l) > 0 for l in rec.phase_lanes[p])

    def _switch(self, to):
        self.s.trafficlight.setPhase(TLS, self.pi[f"Y:{self.cur}->{to}"])
        self.state, self.next, self.trans_t = "yellow", to, 0

    def tick(self, rec):
        """Called once per simulated second AFTER simulationStep."""
        near, wmax = self._trams_near()
        if self.state == "yellow":
            self.trans_t += 1
            if self.trans_t >= YELLOW_S:
                self.s.trafficlight.setPhase(TLS, self.pi[f"AR:{self.cur}->{self.next}"])
                self.state, self.trans_t = "allred", 0
            return
        if self.state == "allred":
            self.trans_t += 1
            if self.trans_t >= ALLRED_S:
                self.cur, self.el, self.state = self.next, 0, "green"
                self.s.trafficlight.setPhase(TLS, self.pi[self.cur])
                if self.cur == "PT":
                    self.n_pt += 1
            return
        # green: decision
        self.el += 1
        self.s.trafficlight.setPhaseDuration(TLS, 1000)   # hold; only this controller ends greens
        if self.cur == "PT":
            if (self.el >= PT_MIN and not near) or self.el >= PT_MAX:
                self._switch(self.after_pt)
            return
        tram_call = (wmax >= TRAM_T) if self.mode in ("fixed_max", "fixed_min") else near
        if tram_call and self.el >= MIN_G:
            if self.mode != "actuated":
                self.n_forced += 1
            self.after_pt = SEQ[(SEQ.index(self.cur) + 1) % 4]
            self._switch("PT"); return
        nxt = SEQ[(SEQ.index(self.cur) + 1) % 4]
        if self.mode == "fixed_max":
            if self.el >= MAXG[self.cur]: self._switch(nxt)
        elif self.mode == "fixed_min":
            if self.el >= MIN_G: self._switch(nxt)
        else:  # actuated
            if self.el >= MAXG[self.cur]:
                self._switch(nxt)
            elif self.el >= MIN_G and (self.el - MIN_G) % EXT_S == 0:
                if not self._queued(self.cur, rec):
                    self._switch(nxt)


def run_real(mode, density, seed, window, tag, program="primary"):
    import traci
    from eval_v2net_c import JCD_FREE_SPD
    from junction_control_delay import JunctionControlDelayTracker
    import evaluation as ev
    route = demand_file(density, seed)
    n_sched = sum(1 for _ in ET.parse(route).getroot().findall("vehicle"))
    trip = tempfile.mktemp(suffix="_trip.xml")
    coll = str(RES / "events" / f"{tag}_coll.xml"); (RES / "events").mkdir(parents=True, exist_ok=True)
    from sumo_bin import sumo_binary      # $SUMO_HOME/bin/sumo, PATH only if SUMO_HOME is unset
    cmd = [sumo_binary("sumo"), "-n", str(REPO / "sumo" / "v2s" / "osm.net.xml.gz"), "-r", f"{route},{tram_file(window)}",
           "--max-depart-delay", "-1", "--waiting-time-memory", "1000", "--time-to-teleport", "-1",
           "--seed", str(seed), "--no-warnings", "--tripinfo-output", trip,
           "--additional-files", str(ADD if program == "primary" else ADD_US),
           "--collision-output", coll] + OVERLAY.split()
    prog_id = "real_plan" if program == "primary" else "real_plan_uturn_sens"
    traci.start(cmd, label=tag)
    s = traci.getConnection(tag)
    try:
        s.trafficlight.setProgram(TLS, prog_id)
        assert s.trafficlight.getProgram(TLS) == prog_id
        logic = [l for l in s.trafficlight.getAllProgramLogics(TLS) if l.programID == prog_id][0]
        pi = {ph.name: i for i, ph in enumerate(logic.phases)}
        ctrl = RealPlanController(s, mode, pi)
        rec = Recorder(s, REAL_GREEN if program == "primary" else REAL_GREEN_US, route)
        jcd = JunctionControlDelayTracker(s, lane_free_spd=JCD_FREE_SPD)
        t = 0.0
        while t < 3600:
            s.simulationStep()
            t = float(s.simulation.getTime())
            jcd.step(t)
            rec.step(t)
            ctrl.tick(rec)
        n_in_net = s.vehicle.getIDCount()
        bl = rec.finish(t)
        jcd.flush_active(t)
        summ = jcd.summary()
    finally:
        s.close()
    tr = ev.parse_tripinfo(trip)
    try: os.unlink(trip)
    except OSError: pass
    return finalize(mode if program == "primary" else f"{mode}_us", density, seed, window, n_sched, tr, n_in_net, summ, rec, bl,
                    extra={"n_pt": ctrl.n_pt, "n_tram_forced": ctrl.n_forced})


def run_mp_ref(density, seed, window, tag):
    import evaluation as ev
    from sumo_rl import SumoEnvironment
    from max_pressure import MaxPressureController
    from approach_defs import GREEN_PHASE_STATES
    from eval_v2net_c import V2SNET, JCD_FREE_SPD
    route = demand_file(density, seed)
    n_sched = sum(1 for _ in ET.parse(route).getroot().findall("vehicle"))
    old_links = {f"old{p}": [i for i, c in enumerate(st) if c in "Gg"] for p, st in GREEN_PHASE_STATES.items()}
    box = {"rec": None, "t": 0}
    orig = SumoEnvironment._sumo_step
    def _p(self):
        orig(self); s = getattr(self, "sumo", None)
        if s is None: return
        if box["rec"] is None:
            box["rec"] = Recorder(s, old_links, route)
        box["t"] = float(s.simulation.getTime()); box["rec"].step(box["t"])
        if box["t"] >= 3600 and "bl" not in box:
            box["bl"] = box["rec"].finish(box["t"])
    SumoEnvironment._sumo_step = _p
    (RES / "events").mkdir(parents=True, exist_ok=True)
    try:
        mp = MaxPressureController(200.0, 10, 60, 5, mode="headlink")
        r = ev.run_episode("maxpressure", density, seed, tram_file(window), mp_ctrl=mp,
                           tram_service_mask=False, max_green=60, tram_force=False,
                           net_file_override=V2SNET, route_file_override=route,
                           jcd_free_spd=JCD_FREE_SPD, extra_sumo_args=OVERLAY,
                           collision_output=str(RES / "events" / f"{tag}_coll.xml"),
                           all_red_s=3, decision_mode="green_only")
    finally:
        SumoEnvironment._sumo_step = orig
    rec = box["rec"]
    bl = box.get("bl") or rec.finish(box["t"])
    tr = {"n_arrived_cars": r["n_arrived_cars"], "n_arrived_trams": r["n_arrived_trams"]}
    summ = {"cars": {"mean": r["e3_mean"]}, "trams": {"mean": r["tram_delay_mean"], "n": r["tram_n"]}}
    return finalize("mp_ref", density, seed, window, n_sched, tr, r["n_in_net"], summ, rec, bl,
                    extra={"total_delay_s": r["total_delay_s"]})


def finalize(ctrl, density, seed, window, n_sched, tr, n_in_net, summ, rec, bl, extra):
    cars = summ.get("cars", {}); trams = summ.get("trams", {})
    # per-link checks independent of the green set: G->r without y, r->y
    a = c = 0
    for (tp, sp), (t, s_) in zip(rec.states, rec.states[1:]):
        if t - tp == 1:
            for i in range(21):
                if sp[i] in "Gg" and s_[i] == "r": a += 1
                if sp[i] == "r" and s_[i] in "yY": c += 1
    # last occurrence is cut by the 3600 s episode end -> excluded from the observed minimum
    gmin = min((o["green_s"] for o in rec.occ[:-1]), default=0)
    row = {"controller": ctrl, "density": density, "seed": seed, "window": window,
           "n_scheduled_cars": n_sched, "n_arrived_cars": tr["n_arrived_cars"],
           "arrived_frac": round(tr["n_arrived_cars"] / n_sched, 4),
           "gridlock": int(tr["n_arrived_cars"] < 0.9 * n_sched), "n_in_net_end": n_in_net,
           "car_e3": round(cars["mean"], 2) if cars.get("mean") is not None else "",
           "tram_delay": round(trams["mean"], 2) if trams.get("mean") is not None else "",
           "tram_n": trams.get("n", ""), "n_arrived_trams": tr.get("n_arrived_trams", ""),
           **{f"maxq_{k}": v for k, v in rec.max_queue.items()},
           **{f"backlog_{k}": bl.get(k, 0) for k in ("north", "east", "south", "west")},
           "backlog_uturn": sum(v for k, v in bl.items() if "U-turn" in k),
           "coll_normal": rec.coll_normal, "coll_internal": rec.coll_internal,
           "viol_G_to_r_without_y": a, "viol_r_to_y": c,
           "min_green_observed": gmin, **extra}
    return row, rec.occ


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctrl", required=True, choices=["fixed_max", "fixed_min", "actuated", "mp_ref"])
    ap.add_argument("--density", required=True, choices=list(LEVELNUM))
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--window", required=True, choices=["0809", "1700"])
    ap.add_argument("--program", default="primary", choices=["primary", "uturn_sens"])
    a = ap.parse_args()
    if a.program == "uturn_sens" and a.ctrl == "mp_ref":
        ap.error("mp_ref runs the existing 3-phase plan; --program does not apply")
    tag = f"{a.ctrl}{'' if a.program == 'primary' else '_us'}_{a.density}_{a.seed}_{a.window}"
    outd = RES / "per_episode"; outd.mkdir(parents=True, exist_ok=True)
    f = outd / f"{tag}.csv"
    if f.exists():
        print(f"skip {tag}"); return
    if a.ctrl == "mp_ref":
        row, occ = run_mp_ref(a.density, a.seed, a.window, tag)
    else:
        row, occ = run_real(a.ctrl, a.density, a.seed, a.window, tag, a.program)
    with open(outd / f"{tag}_phases.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["phase", "start", "green_s", "discharged", "residual_queue"])
        w.writeheader(); w.writerows(occ)
    with open(f, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(row.keys())); w.writeheader(); w.writerow(row)
    print(f"[{tag}] arr={row['n_arrived_cars']}/{row['n_scheduled_cars']} grid={row['gridlock']} "
          f"e3={row['car_e3']} tram={row['tram_delay']} maxq N/E/S/W={row['maxq_north']}/{row['maxq_east']}/"
          f"{row['maxq_south']}/{row['maxq_west']} backlog_uturn={row['backlog_uturn']} "
          f"coll={row['coll_normal']}/{row['coll_internal']} viol={row['viol_G_to_r_without_y']}/{row['viol_r_to_y']}")


if __name__ == "__main__":
    main()
