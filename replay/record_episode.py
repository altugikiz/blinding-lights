"""
record_episode.py (branch replay-export) — record ONE deterministic episode of the final reference
configuration into a Unity replay folder (contract v1.0). Runs the EXISTING evaluation path
(evaluation.run_episode for non-ambulance scenarios = the Study D test path; eval_ambulance_final
.run_one for ambulance scenarios = the ambulance-study path) with a read-only recording hook on the
sumo-rl inner step. Metrics come from the existing evaluation code (and, for demo cells, are
cross-checked against the stored per-episode CSV). NOTHING is written back into rl/results.

CLI:
  python record_episode.py --controller {RL,MPpTSP} --scenario NAME --seed N --window 0809
         --density {1x,2x,3x} --ambulance {none,off,on} [--approach baha_north] [--depart S]
         --out replay/demo/<scenario>_<controller>

Built-in validation (export fails): speed > lane limit +1 m/s; transition not yellow3+allred3;
conflicting green (check_states b/c); file/schema mismatch; manifest sha256 mismatch.
"""
from __future__ import annotations
import os, sys, csv, gzip, json, types, hashlib, argparse, subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO/"rl"))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import evaluation as ev
import eval_v2net as E2
from eval_v2net_c import V2SNET, JCD_FREE_SPD
from masked_dqn import MaskedDQN
from mp_ptsp import MPPTSPController
from sumo_rl import SumoEnvironment
from approach_defs import TARGET_TLS, GREEN_PHASE_STATES
from signal_safety import check_states
from analysis.safety_audit import build_imap as _build_imap, GREEN as _GREEN
import make_v2_demand
import eval_ambulance_final as AF
import schema_check as SC  # local lightweight schema validator

NETDIR = REPO/"replay"/"network"
GREENS = set(GREEN_PHASE_STATES.values())
INV = {s: p for p, s in GREEN_PHASE_STATES.items()}
ALLRED = "r" * len(GREEN_PHASE_STATES[0])
OVERLAY = "--collision.check-junctions true --collision.action warn"
RLMODEL = REPO/"rl"/"models"/"final"/"V3bD_w30_mg60_s0.zip"
LEVELNUM = {"1x": 1.0, "2x": 2.0, "3x": 3.0}
RECORDER_VERSION = "replay-export/1.1 (live metrics + stored_comparison)"
TRAM_STOPLINES = {  # tram approach lane -> stop-line distance (lane end)
    "963340892#11_0": None, "963340891#3_0": None,
}


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(p):
    return sha256_bytes(Path(p).read_bytes())


def git_commit():
    return subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()


def sumo_version():
    from sumo_bin import sumo_binary      # the same binary the episode runs ($SUMO_HOME/bin first)
    return subprocess.run([sumo_binary("sumo"), "--version"], capture_output=True, text=True).stdout.splitlines()[0]


# ───────────────────────── recorder (read-only hook) ─────────────────────────
class Recorder:
    """Read-only per-second recorder. Collisions/teleports/not-cleared/phase-switch collection
    replicates eval_study_d_run.py's live hook (analysis.safety_audit build_imap + GREEN), i.e. the
    existing safety code running IN this same recorded simulation (contract A1)."""
    def __init__(self, lane_speed):
        self.veh = []          # per-step vehicle rows
        self.sig = []          # per-second (t, state)
        self.collisions_live = []   # (t, collider, victim, lane, is_internal)
        self.teleports = set()
        self.lane_speed = lane_speed
        self.speedfac = {}     # vid -> SUMO individual speed factor (constant per vehicle)
        self._seen_t = set()
        # live safety accumulators (same semantics as eval_study_d_run / SAFETY_AUDIT.md)
        self.imap = None
        self.int_coll = []      # internal-lane collision warnings (link-pair records)
        self.norm_coll = 0      # normal-lane collision warnings
        self.last_green = None
        self.notclear_onsets = 0
        self.notclear_veh = 0
        self.switches = 0

    def record(self, sumo):
        try:
            t = int(round(sumo.simulation.getTime()))
        except Exception:
            return
        if t in self._seen_t:
            return
        self._seen_t.add(t)
        if self.imap is None:
            try:
                self.imap = _build_imap(sumo)
            except Exception:
                self.imap = {}
        # signals
        st = None
        try:
            st = sumo.trafficlight.getRedYellowGreenState(TARGET_TLS)
            self.sig.append((t, st))
        except Exception:
            pass
        # teleports (read-only, same calls the existing safety collector uses)
        try:
            for v in sumo.simulation.getStartingTeleportIDList():
                self.teleports.add(v)
        except Exception:
            pass
        # collisions split internal vs normal (SAFETY_AUDIT.md definition)
        try:
            for c in sumo.simulation.getCollisions():
                lane = getattr(c, "lane", "")
                is_int = lane.startswith(":")
                self.collisions_live.append((t, getattr(c, "collider", ""), getattr(c, "victim", ""),
                                             lane, is_int))
                if is_int:
                    def kof(vid):
                        try:
                            return self.imap.get(sumo.vehicle.getLaneID(vid))
                        except Exception:
                            return None
                    ka = kof(getattr(c, "collider", "")) or self.imap.get(lane)
                    kb = kof(getattr(c, "victim", ""))
                    self.int_coll.append((ka, kb))
                else:
                    self.norm_coll += 1
        except Exception:
            pass
        # not-cleared-at-green-onset + phase switches (on green->green change)
        if st is not None:
            cur = next((p for p, g in GREEN_PHASE_STATES.items() if st == g), None)
            if cur is not None and self.last_green is not None and cur != self.last_green:
                self.switches += 1
                red_now = set(_GREEN[self.last_green]) - set(_GREEN[cur])
                if red_now:
                    try:
                        n = sum(sumo.lane.getLastStepVehicleNumber(ln)
                                for ln, k in self.imap.items() if k in red_now)
                    except Exception:
                        n = 0
                    if n > 0:
                        self.notclear_onsets += 1
                        self.notclear_veh += n
            if cur is not None:
                self.last_green = cur
        # vehicles
        try:
            ids = sumo.vehicle.getIDList()
        except Exception:
            ids = []
        for vid in ids:
            try:
                if vid not in self.speedfac:
                    try:
                        self.speedfac[vid] = float(sumo.vehicle.getSpeedFactor(vid))
                    except Exception:
                        self.speedfac[vid] = 1.0
                vclass = sumo.vehicle.getVehicleClass(vid)
                typ = "tram" if vclass == "tram" else ("emergency" if vclass == "emergency" else "passenger")
                x, y = sumo.vehicle.getPosition(vid)
                try:
                    sig = int(sumo.vehicle.getSignals(vid))
                except Exception:
                    sig = -1
                self.veh.append((t, vid, typ,
                                 round(sumo.vehicle.getLength(vid), 2), round(sumo.vehicle.getWidth(vid), 2),
                                 round(x, 2), round(y, 2), round(sumo.vehicle.getAngle(vid), 1),
                                 round(sumo.vehicle.getSpeed(vid), 3), sumo.vehicle.getLaneID(vid),
                                 round(sumo.vehicle.getLanePosition(vid), 2), sumo.vehicle.getRoadID(vid), sig))
            except Exception:
                pass


def lane_speed_map():
    net = json.load(open(NETDIR/"network.json", encoding="utf-8"))
    return {l["id"]: l["speed_limit_ms"] for l in net["lanes"]}, {l["id"] for l in net["lanes"]}


# ───────────────────────── run with recorder ─────────────────────────
def run_non_ambulance(controller, density, seed, window, rec):
    route = _demand(density, seed)
    tram = E2.TRAM[window]
    common = dict(net_file_override=V2SNET, route_file_override=route, jcd_free_spd=JCD_FREE_SPD,
                  all_red_s=3, decision_mode="green_only", extra_sumo_args=OVERLAY)
    if controller == "RL":
        mdl = MaskedDQN.load(str(RLMODEL))
        r = ev.run_episode("dqn", density, seed, tram, model=mdl, tram_service_mask=True,
                           tram_t_max=60.0, max_green=60, tram_force=True, obs_outgoing=False, **common)
    else:
        mp = MPPTSPController(200.0, 10, 60, 5, mode="headlink", D=100.0)
        r = ev.run_episode("maxpressure", density, seed, tram, mp_ctrl=mp, tram_service_mask=False,
                           max_green=60, tram_force=False, **common)
    return r


def _demand(density, seed):
    out = Path(os.environ.get("REPLAY_TMP", "/tmp"))/"replay_demand"; out.mkdir(parents=True, exist_ok=True)
    f = out/f"gen_{LEVELNUM[density]}_{seed}.rou.xml"
    if not f.exists():
        make_v2_demand.generate(LEVELNUM[density], seed, str(f))
    return str(f)


# ───────────────────────── events ─────────────────────────
def build_events(rec, amb_rows, amb_depart, approach):
    ev_rows = []
    # ambulance events from amb_rows (precise, from the rule)
    if amb_rows:
        for r in amb_rows:
            vid = r["vid"]
            if amb_depart is not None:
                ev_rows.append((int(amb_depart), "ambulance_insert", vid, f"approach={approach}"))
            if r.get("detection_time") is not None:
                ev_rows.append((int(r["detection_time"]), "ambulance_request", vid,
                                f"req_phase={r.get('req_phase')}"))
            if r.get("hold_clock_start") is not None:
                ev_rows.append((int(r["hold_clock_start"]), "ambulance_served", vid,
                                "required green active"))
            if r.get("cleared_time") is not None:
                ev_rows.append((int(r["cleared_time"]), "ambulance_exit", vid, "cleared junction"))
    # tram events from kinematics
    tram_ids = sorted({row[1] for row in rec.veh if row[2] == "tram"})
    by_vt = {}
    for row in rec.veh:
        if row[2] == "tram":
            by_vt.setdefault(row[1], []).append(row)
    for vid, rows in by_vt.items():
        rows.sort()
        ev_rows.append((rows[0][0], "tram_detected", vid, f"lane={rows[0][9]}"))
        stopped = [r for r in rows if r[8] < 0.1]
        if stopped:
            ev_rows.append((stopped[0][0], "tram_stopline", vid, f"lane={stopped[0][9]} pos={stopped[0][10]}"))
            # served = first time after a stop that it moves again / last record
            last = rows[-1]
            ev_rows.append((last[0], "tram_served", vid, "last recorded / departed stop"))
    # tram_force: seconds phase 1 begins while any tram is stopped
    sig_sorted = sorted(rec.sig)
    tram_stopped_t = {r[0] for r in rec.veh if r[2] == "tram" and r[8] < 0.1}
    prev = None
    for t, st in sig_sorted:
        ph = INV.get(st)
        if ph == 1 and prev != 1 and (t in tram_stopped_t or (t - 1) in tram_stopped_t):
            ev_rows.append((t, "tram_force", "", "phase 1 served with tram at stop line"))
        prev = ph
    # collisions / junction conflicts (live, read-only)
    for (t, col, vic, lane, internal) in rec.collisions_live:
        typ = "junction_conflict_warning" if internal else "collision_warning"
        ev_rows.append((t, typ, f"{col} {vic}".strip(), f"lane={lane}"))
    ev_rows.sort(key=lambda r: (r[0], r[1]))
    return ev_rows


# ───────────────────────── signals phase labelling ─────────────────────────
def label_signals(sig):
    out = []
    prev_state = None
    since = 0
    for t, st in sorted(sig):
        if st == prev_state:
            since += 1
        else:
            since = 1
        prev_state = st
        ph = INV.get(st)
        if ph is not None:
            phase = str(ph)
        elif st == ALLRED:
            phase = "allred"
        else:
            phase = "yellow"
        out.append((t, st, phase, since))
    return out


def transitions_ok(sig_rows):
    """Every green->green switch must be exactly 3 s yellow then 3 s all-red."""
    runs = []
    cur = None; dur = 0; start = None
    for t, st, ph, since in sig_rows:
        if st == cur:
            dur += 1
        else:
            if cur is not None:
                runs.append((cur, dur, start))
            cur = st; dur = 1; start = t
    if cur is not None:
        runs.append((cur, dur, start))
    bad = []
    i = 0
    while i < len(runs):
        st, dur, start = runs[i]
        if st in GREENS and i + 1 < len(runs):
            j = i + 1; ys = ars = 0; seen_ar = False; order_ok = True
            while j < len(runs) and runs[j][0] not in GREENS:
                rs, rdur, _ = runs[j]
                if "y" in rs:
                    if seen_ar:
                        order_ok = False
                    ys += rdur
                elif rs == ALLRED:
                    seen_ar = True; ars += rdur
                j += 1
            if j < len(runs) and runs[j][0] != st:
                if not (ys == 3 and ars == 3 and order_ok):
                    bad.append({"t": start, "yellow_s": ys, "allred_s": ars})
        i += 1
    return bad


# ───────────────────────── main ─────────────────────────
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--controller", required=True, choices=["RL", "MPpTSP"])
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--window", required=True)
    ap.add_argument("--density", required=True, choices=["1x", "2x", "3x"])
    ap.add_argument("--ambulance", required=True, choices=["none", "off", "on"])
    ap.add_argument("--approach", default=None)
    ap.add_argument("--depart", type=float, default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stored-cell", default=None, help="optional stored per-episode CSV to cross-check + source extra metrics")
    a = ap.parse_args()

    lane_speed, lane_ids = lane_speed_map()
    rec = Recorder(lane_speed)
    orig = SumoEnvironment._sumo_step

    def rec_step(self):
        orig(self)
        s = getattr(self, "sumo", None)
        if s is not None:
            rec.record(s)
    SumoEnvironment._sumo_step = rec_step

    amb_rows = None
    amb_depart = None
    try:
        if a.ambulance == "none":
            r = run_non_ambulance(a.controller, a.density, a.seed, a.window, rec)
            # canonical scheduled count = vehicles in the demand file + 0.9 gridlock rule
            # (matches eval_study_d_run.py; run_episode's n_scheduled_cars is a different quantity).
            import xml.etree.ElementTree as _ET
            n_sched = len(_ET.parse(_demand(a.density, a.seed)).getroot().findall("vehicle"))
            metrics = {"car_e3_s": r["e3_mean"], "tram_delay_s": r["tram_delay_mean"],
                       "ambulance": None,
                       "n_arrived_cars": int(r["n_arrived_cars"]), "n_scheduled_cars": n_sched,
                       "gridlock": int(r["n_arrived_cars"] < 0.9 * n_sched)}
        else:
            # ambulance path via the real driver; repoint its OUTD into a temp dir
            tmp = Path(os.environ.get("REPLAY_TMP", "/tmp"))/"replay_amb_tmp"
            for sub in ("", "per_episode", "demand", "amb", "events"):
                (tmp/sub).mkdir(parents=True, exist_ok=True)
            AF.OUTD = tmp
            approach = a.approach
            amb_depart = a.depart if a.depart is not None else AF.amb_depart(a.seed, a.window, approach)
            ctrl = "V3bD_w30_mg60_s0" if a.controller == "RL" else "MPpTSP"
            row, gi, amb_rows = AF.run_one(ctrl, a.density, a.ambulance == "on", a.seed, a.window, approach)
            metrics = {"car_e3_s": _num(row["car_e3"]), "tram_delay_s": _num(row["tram_delay"]),
                       "ambulance": {"timeloss_zone_s": _num(row["amb_timeloss_zone"]),
                                     "halt_zone_s": _num(row["amb_halt_zone"])},
                       "n_arrived_cars": int(row["n_cars"]), "n_scheduled_cars": int(row["n_sched_cars"]),
                       "gridlock": int(row["gridlock"])}
    finally:
        SumoEnvironment._sumo_step = orig

    sig_rows = label_signals(rec.sig)
    # ── all discrete safety fields collected LIVE in this recorded run (contract A1) ──
    metrics["collisions"] = rec.norm_coll
    metrics["teleports"] = len(rec.teleports)
    metrics["junction_internal_collision_warnings"] = len(rec.int_coll)
    metrics["notclear_at_green_onset"] = rec.notclear_onsets
    metrics["notclear_vehicles"] = rec.notclear_veh
    metrics["phase_switches"] = rec.switches

    events = build_events(rec, amb_rows, amb_depart, a.approach)

    # ── stored_comparison (A2): replay (live) vs stored CSV; NEVER overwrites replay values ──
    stored_comparison = {}
    stored = stored_raw = None
    if a.stored_cell and Path(a.stored_cell).exists():
        import pandas as pd
        stored = pd.read_csv(a.stored_cell).iloc[0].to_dict()
        stored_raw = pd.read_csv(a.stored_cell, dtype=str).iloc[0].to_dict()
        stored_comparison = _build_stored_comparison(metrics, stored, stored_raw)

    # ── built-in validations ──
    problems = []
    # 1 speed vs lane limit (allow SUMO per-vehicle speed factor; flag gross violations only)
    for row in rec.veh:
        lim = lane_speed.get(row[9])
        if lim is None:
            continue
        sf = rec.speedfac.get(row[1], 1.0)
        allowed = lim * sf + 1.0
        if row[8] > allowed:
            problems.append(f"speed {row[8]} > lane {row[9]} limit {lim}*sf{sf:.2f}+1={allowed:.2f} "
                            f"at t={row[0]} {row[1]}")
            if len(problems) > 20:
                break
    # 2 transitions
    bad_tr = transitions_ok(sig_rows)
    if bad_tr:
        problems.append(f"{len(bad_tr)} transitions not yellow3+allred3: {bad_tr[:3]}")
    # 3 conflicting green
    saf = check_states([(t, st) for t, st in rec.sig], 10, GREENS)
    if saf["counts"]["b"] or saf["counts"]["c"]:
        problems.append(f"conflicting green: b={saf['counts']['b']} c={saf['counts']['c']}")

    # ── write files ──
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    _write_vehicles(out/"vehicles.csv.gz", rec.veh)
    _write_signals(out/"signals.csv.gz", sig_rows)
    _write_events(out/"events.csv", events)

    # percentile within stored cell (+ ambulance paired-improvement percentile, A4)
    pct = None
    if a.stored_cell and Path(a.stored_cell).exists():
        pct = _percentile_in_cell(a, metrics)
    metrics["percentile_in_cell"] = pct
    a4 = None
    if a.ambulance in ("on", "off"):
        a4 = _amb_improvement_percentile(a, metrics)
        metrics["ambulance_paired_improvement_percentile"] = a4
    metrics["stored_comparison"] = stored_comparison
    # A2: any real mismatch fails the export
    mismatches = [f"{k}: replay={v['replay']} stored={v['stored']} (tol {v['tolerance']})"
                  for k, v in stored_comparison.items() if v["status"] == "mismatch"]
    if mismatches:
        problems += [f"stored_comparison mismatch {m}" for m in mismatches]
    (out/"metrics.json").write_text(json.dumps(metrics, indent=1), encoding="utf-8", newline="\n")

    t0 = min((r[0] for r in sig_rows), default=0)
    t1 = max((r[0] for r in sig_rows), default=0)
    manifest = _manifest(a, amb_depart, t0, t1, out)
    if a4 is not None:
        manifest["a4_ambulance_percentiles"] = a4
    (out/"manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")

    # ── schema validation of written files ──
    schema_problems = SC.validate_folder(out, NETDIR)
    problems += schema_problems

    sc_counts = {"match": 0, "not_available": 0, "mismatch": 0}
    for v in stored_comparison.values():
        sc_counts[v["status"]] = sc_counts.get(v["status"], 0) + 1
    status = "PASS" if not problems else "FAIL"
    print(json.dumps({"scenario": a.scenario, "controller": a.controller, "out": str(out),
                      "metrics": {k: metrics[k] for k in ("car_e3_s", "tram_delay_s", "gridlock",
                                                          "collisions", "teleports",
                                                          "junction_internal_collision_warnings",
                                                          "notclear_at_green_onset", "phase_switches")},
                      "ambulance": metrics.get("ambulance"),
                      "n_veh_rows": len(rec.veh), "n_sig_rows": len(sig_rows), "n_events": len(events),
                      "validation": status, "problems": problems[:10],
                      "stored_comparison_counts": sc_counts}, indent=1, default=str))
    if problems:
        sys.exit(2)


# ── A2 stored comparison: live replay vs stored CSV, per-field tolerance/status ──
def _half_ulp(stored_str):
    s = str(stored_str)
    if "." in s:
        return 0.5 * 10 ** (-len(s.split(".")[1]))
    return 0.5


def _build_stored_comparison(metrics, stored, stored_raw):
    """For each metric: {stored, replay, tolerance, status}. Integer fields: exact equality.
    Float fields: |replay-stored| <= half a unit in the stored value's last written decimal.
    A stored column that does not exist -> not_available (never a match)."""
    amb = metrics.get("ambulance") or {}
    # (metric_key, replay_value, [stored column candidates], kind)
    fields = [
        ("car_e3_s", metrics["car_e3_s"], ["car_e3"], "float"),
        ("tram_delay_s", metrics["tram_delay_s"], ["tram_delay"], "float"),
        ("n_arrived_cars", metrics["n_arrived_cars"], ["n_arrived_cars", "n_cars"], "int"),
        ("n_scheduled_cars", metrics["n_scheduled_cars"], ["n_scheduled_cars", "n_sched_cars"], "int"),
        ("gridlock", metrics["gridlock"], ["gridlock"], "int"),
        ("collisions", metrics["collisions"], ["collisions", "coll"], "int"),
        ("teleports", metrics["teleports"], ["teleports"], "int"),
        ("junction_internal_collision_warnings", metrics["junction_internal_collision_warnings"],
         ["internal_collisions"], "int"),
        ("notclear_at_green_onset", metrics["notclear_at_green_onset"], ["notclear_onsets"], "int"),
        ("notclear_vehicles", metrics["notclear_vehicles"], ["notclear_vehicles"], "int"),
        ("phase_switches", metrics["phase_switches"], ["phase_switches"], "int"),
        ("ambulance.timeloss_zone_s", amb.get("timeloss_zone_s"), ["amb_timeloss_zone"], "float"),
        ("ambulance.halt_zone_s", amb.get("halt_zone_s"), ["amb_halt_zone"], "float"),
    ]
    out = {}
    for key, rep, cols, kind in fields:
        col = next((c for c in cols if c in stored), None)
        if col is None or rep is None:
            out[key] = {"stored": None, "replay": rep, "tolerance": None, "status": "not_available"}
            continue
        if kind == "int":
            s = int(float(stored[col]))
            out[key] = {"stored": s, "replay": int(rep), "tolerance": 0,
                        "status": "match" if int(rep) == s else "mismatch"}
        else:
            s = float(stored[col]); tol = _half_ulp(stored_raw.get(col, stored[col]))
            out[key] = {"stored": s, "replay": float(rep), "tolerance": tol,
                        "status": "match" if abs(float(rep) - s) <= tol else "mismatch"}
    return out


def _amb_improvement_percentile(a, metrics):
    """A4 (ambulance demos). Computed from the STORED ambulance-study per-episode data only (a
    replay metric is never used here): the demo episode IS the stored (seed,window,approach)
    episode, so its paired ON-OFF time-loss improvement = stored_off - stored_on for that exact
    (seed,window,approach). Returns the improvement, the study's paired improvements pooled over
    approaches and for this approach (same controller x density), and the improvement's percentile
    in each; plus the absolute ON/OFF time-loss percentile within the matching cell."""
    import glob, pandas as pd
    pe = REPO/"rl"/"results"/"ambulance_final"/"per_episode"
    ctrl = "V3bD_w30_mg60_s0" if a.controller == "RL" else "MPpTSP"

    def _key(r):
        # normalize window ("0809" may be read as int 809) so keys match
        return (int(r["seed"]), str(r["window"]).zfill(4), r["approach"])

    def load(rule):
        rows = []
        for f in glob.glob(str(pe/f"{ctrl}_{a.density}_{rule}_*.csv")):
            if f.endswith("_green.csv"):
                continue
            rows.append(pd.read_csv(f).iloc[0].to_dict())
        return rows

    def paired(on_rows, off_rows, approach=None):
        off_by = {_key(r): r for r in off_rows}
        imp = []
        for r in on_rows:
            if approach and r["approach"] != approach:
                continue
            k = _key(r)
            if k in off_by:
                imp.append(float(off_by[k]["amb_timeloss_zone"]) - float(r["amb_timeloss_zone"]))
        return imp

    def pctl(vals, x):
        return round(100.0 * sum(1 for v in vals if v < x) / len(vals), 1) if vals else None

    try:
        on_rows, off_rows = load("on"), load("off")
        key = (int(a.seed), str(a.window).zfill(4), a.approach)
        on_by = {_key(r): r for r in on_rows}
        off_by = {_key(r): r for r in off_rows}
        this_on = on_by.get(key); this_off = off_by.get(key)
        imp = (float(this_off["amb_timeloss_zone"]) - float(this_on["amb_timeloss_zone"])) \
            if (this_on and this_off) else None
        imp_pool = paired(on_rows, off_rows)
        imp_app = paired(on_rows, off_rows, approach=a.approach)
        # absolute time-loss percentile within this controller x density x rule-state cell
        this_rule_rows = on_rows if a.ambulance == "on" else off_rows
        tl_cell = [float(r["amb_timeloss_zone"]) for r in this_rule_rows]
        tl_this = metrics.get("ambulance", {}).get("timeloss_zone_s")
        return {
            "controller": ctrl, "density": a.density, "rule": a.ambulance, "approach": a.approach,
            "absolute_timeloss_s": tl_this,
            "absolute_timeloss_percentile_in_cell": pctl(tl_cell, tl_this) if tl_this is not None else None,
            "cell_n": len(tl_cell),
            "paired_on_off_improvement_s": round(imp, 3) if imp is not None else None,
            "improvement_percentile_pooled_over_approaches": pctl(imp_pool, imp) if imp is not None else None,
            "pooled_paired_n": len(imp_pool),
            "improvement_percentile_same_approach": pctl(imp_app, imp) if imp is not None else None,
            "approach_paired_n": len(imp_app),
            "note": "single deterministic episode; study means/CIs are in rl/results/ambulance_final/.",
        }
    except Exception as e:
        return {"error": str(e)}


def _num(v):
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def _write_vehicles(path, veh):
    with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["t", "id", "type", "length_m", "width_m", "x", "y", "angle_deg", "speed_ms",
                    "lane_id", "lane_pos_m", "edge_id", "signals"])
        w.writerows(veh)


def _write_signals(path, sig_rows):
    with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["t", "state", "phase", "seconds_in_state"])
        w.writerows(sig_rows)


def _write_events(path, events):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["t", "type", "ids", "details"])
        w.writerows(events)


def _percentile_in_cell(a, metrics):
    import glob, pandas as pd, numpy as np
    # map scenario to its stored test cell
    if a.ambulance == "none":
        td = REPO/"rl"/"results"/"study_d"/"test"/"per_episode"
        ctrl = "V3bD_w30_mg60_s0" if a.controller == "RL" else "ptsp_mg60_D100"
        files = glob.glob(str(td/f"{ctrl}_{a.density}_*_episode.csv"))
        if not files:
            return None
        df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
        cell = f"study_d test {ctrl} {a.density}"
    else:
        pe = REPO/"rl"/"results"/"ambulance_final"/"per_episode"
        ctrl = "V3bD_w30_mg60_s0" if a.controller == "RL" else "MPpTSP"
        files = glob.glob(str(pe/f"{ctrl}_{a.density}_{a.ambulance}_*.csv"))
        files = [f for f in files if not f.endswith("_green.csv")]
        if not files:
            return None
        df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
        cell = f"ambulance_final {ctrl} {a.density} {a.ambulance}"

    def pctl(col, val):
        if col not in df or val is None:
            return None
        vals = df[col].astype(float).values
        return round(100.0 * (vals < val).mean(), 1)
    return {"cell": cell, "n_in_cell": len(df),
            "car_e3": pctl("car_e3", metrics["car_e3_s"]),
            "tram_delay": pctl("tram_delay", metrics["tram_delay_s"])}


def _manifest(a, amb_depart, t0, t1, out):
    net = json.load(open(NETDIR/"network.json", encoding="utf-8"))
    cs = net["coordinate_system"]
    model_file = "rl/models/final/V3bD_w30_mg60_s0.zip" if a.controller == "RL" else None
    model_sha = sha256_file(RLMODEL) if a.controller == "RL" else None
    wall = {"0809": "08:00", "1700": "17:00"}.get(a.window, a.window)
    tram_f = REPO/"sumo"/"v2"/f"v2.tram.{a.window}.rou.xml"
    demand_f = Path(_demand(a.density, a.seed))
    provenance = {
        "source_commit": git_commit(), "contract_version": "1.0", "recorder_version": RECORDER_VERSION,
        "net_file": "sumo/v2s/osm.net.xml.gz", "net_sha256": sha256_file(REPO/"sumo"/"v2s"/"osm.net.xml.gz"),
        "tram_file": f"sumo/v2/v2.tram.{a.window}.rou.xml", "tram_sha256": sha256_file(tram_f) if tram_f.exists() else None,
        "demand_file_name": demand_f.name, "demand_sha256": sha256_file(demand_f) if demand_f.exists() else None,
        "demand_generator": "rl/make_v2_demand.py", "model_sha256": model_sha,
        "metric_definitions": "see replay/CONTRACT.md section 'metrics.json' (per-field source table) and 'Built-in validation'",
    }
    files = []
    for name in ("vehicles.csv.gz", "signals.csv.gz", "events.csv", "metrics.json"):
        p = out/name
        if p.exists():
            files.append({"name": name, "sha256": sha256_file(p)})
    return {
        "contract_version": "1.0", "scenario": a.scenario,
        "single_episode_note": "One deterministic episode, not a statistical result; see rl/results/RESULTS.md.",
        "controller": {"name": ("RL V3bD_w30_mg60_s0" if a.controller == "RL" else "MP+pTSP mg60 D100"),
                       "model_file": model_file, "sha256": model_sha},
        "seed": a.seed, "window": {"key": a.window, "wall_clock_start": wall},
        "density": a.density, "all_red_s": 3, "decision_mode": "green_only",
        "ambulance": {"enabled": a.ambulance == "on", "approach": a.approach if a.ambulance != "none" else None,
                      "depart_s": amb_depart},
        "sumo_version": sumo_version(), "git_commit": git_commit(),
        "step_length_s": 1.0, "decision_interval_s": 5.0, "time_range_s": [t0, t1],
        "coordinate_system": {"origin": cs["origin"], "netOffset": cs["netOffset"],
                              "convBoundary": cs["convBoundary"], "projParameter": cs["projParameter"],
                              "unity_mapping": cs["unity_mapping"]},
        "metrics_ref": "metrics.json", "provenance": provenance, "files": files,
    }


if __name__ == "__main__":
    main()
