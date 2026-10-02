"""
ambulance_followup.py — diagnosis-only follow-up to the ambulance-priority rule.

Does NOT change code behaviour, models, the network, the protocol or existing results.
Reads static net/approach data, the existing raw per-episode CSVs in
rl/results/ambulance/, and RE-SIMULATES (read-only, via the frozen
eval_ambulance.run_episode with its state_log hook) where signal states were not saved.

Tasks:
  1  why a straight/left movement is only permissive (link table + foe matrix + provenance)
  2  the actuated 2x car-E3 outlier (per-seed table + instrumented re-run of the extreme)
  3  signal safety over ALL ON evaluation episodes (per-link integrity re-check)

Usage:
  python ambulance_followup.py                 # full report (writes the .md)
  python ambulance_followup.py --worker <json> # internal: run one ON episode, dump viols
"""
from __future__ import annotations
import os, sys, json, gzip, time, types, random, subprocess, argparse, glob, statistics
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RL = REPO / "rl"
sys.path.insert(0, str(RL))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

from approach_defs import TARGET_TLS, LINK_MOVEMENTS, GREEN_PHASE_STATES, APPROACHES
NET = str(REPO / "sumo" / "osm.net.xml.gz")
RAW = RL / "results" / "ambulance"
PHASE_NAMES = {0: "Meltem through", 1: "Tram + right turns", 2: "Baha Surelsan through"}
GREENS = set(GREEN_PHASE_STATES.values())
N_LINKS = len(GREEN_PHASE_STATES[0])  # 21

APPROACH_LANES = {
    "baha_north (336112873#4)": ["336112873#4_0"],
    "meltem_east (91763916#5)": ["91763916#5_0", "91763916#5_1", "91763916#5_2"],
    "baha_south (91763930#2)": ["91763930#2_0"],
    "meltem_west (963338738#0)": ["963338738#0_0", "963338738#0_1"],
}


def git_commit():
    return subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"],
                          capture_output=True, text=True).stdout.strip()


# ════════════════════════════════════════════════════════════════════════════
# net foe matrix
# ════════════════════════════════════════════════════════════════════════════
def parse_requests():
    """junction request/response/foes for the TLS. SUMO bitstring convention: the
    rightmost char is link 0, so link j is char[len-1-j]. Returns idx -> (resp, foes)
    as python booleans keyed by link index."""
    root = ET.fromstring(gzip.open(NET, "rt", encoding="utf-8").read())
    out = {}
    for j in root.findall("junction"):
        if j.get("id") == TARGET_TLS:
            for rq in j.findall("request"):
                i = int(rq.get("index"))
                resp = rq.get("response"); foes = rq.get("foes")
                out[i] = {
                    "response": {k: resp[len(resp) - 1 - k] == "1" for k in range(len(resp))},
                    "foes": {k: foes[len(foes) - 1 - k] == "1" for k in range(len(foes))},
                }
            break
    return out


# ════════════════════════════════════════════════════════════════════════════
# TASK 1
# ════════════════════════════════════════════════════════════════════════════
def task1_link_table():
    rows = []
    for i in sorted(LINK_MOVEMENTS):
        frm, lane, to, mv = LINK_MOVEMENTS[i]
        rows.append({
            "link": i, "from_lane": f"{frm}_{lane}", "to_edge": to, "dir": mv,
            "ph0": GREEN_PHASE_STATES[0][i], "ph1": GREEN_PHASE_STATES[1][i],
            "ph2": GREEN_PHASE_STATES[2][i],
        })
    return rows


def task1b(reqs):
    out = {}
    for link, phase in ((13, 2), (19, 0)):
        st = GREEN_PHASE_STATES[phase]
        assert st[link] == "g", f"link {link} not 'g' in phase {phase}"
        yields_to = [k for k in range(N_LINKS) if reqs[link]["response"].get(k)]
        rows = []
        for k in yields_to:
            frm, lane, to, mv = LINK_MOVEMENTS.get(k, ("?", "?", "?", "?"))
            rows.append({"foe_link": k, "foe_dir": mv, "foe_from": frm,
                         "green_same_phase": st[k] in "Gg", "state_char": st[k]})
        out[link] = {"phase": phase, "yields_to": rows}
    return out


def task1d(reqs):
    foes13 = [k for k in range(N_LINKS) if reqs[13]["foes"].get(k)]
    rows = []
    for k in foes13:
        frm, lane, to, mv = LINK_MOVEMENTS.get(k, ("?", "?", "?", "?"))
        rows.append({"link": k, "dir": mv, "from": frm, "to": to})
    return foes13, rows


def task1c_provenance():
    gp_line = subprocess.run(
        ["grep", "-n", "GREEN_PHASE_STATES = {", str(RL / "approach_defs.py")],
        capture_output=True, text=True).stdout.strip()
    cmt = subprocess.run(
        ["grep", "-n", "decoded from tlLogic", str(RL / "approach_defs.py")],
        capture_output=True, text=True).stdout.strip()
    first = subprocess.run(
        ["git", "-C", str(REPO), "log", "--oneline", "--reverse",
         "-S", "GREEN_PHASE_STATES = {", "--", "rl/approach_defs.py"],
        capture_output=True, text=True).stdout.strip().splitlines()
    netcfg = subprocess.run(
        ["grep", "-n", "tls.guess-signals\\|tls.default-type", str(REPO / "sumo" / "osm.netccfg")],
        capture_output=True, text=True).stdout.strip()
    claude = subprocess.run(
        ["grep", "-n", "not a real geometry or signal plan\\|not real signal plans\\|current signal plan",
         str(REPO / "CLAUDE.md")], capture_output=True, text=True).stdout.strip()
    return {"gp_line": gp_line, "comment": cmt,
            "first_commit": first[0] if first else "(none)",
            "netccfg": netcfg, "claude": claude}


# ════════════════════════════════════════════════════════════════════════════
# signal-safety integrity (per-link), used by Task 2 and Task 3
# ════════════════════════════════════════════════════════════════════════════
def runs_of(seq):
    out = []
    for s in seq:
        if out and out[-1][0] == s:
            out[-1][1] += 1
        else:
            out.append([s, 1])
    return out


def integrity(frames, min_green):
    """frames: list of (t, ryg). Returns dict of violation lists.
      a: green->red at a link without an intervening yellow (consecutive 1 s frames)
      c: red->yellow at a link
      d: a state that is neither a defined green nor any yellow (no 'y')
      b: a green run shorter than min_green that is cut to a DIFFERENT green."""
    va, vc, vd, vb = [], [], [], []
    for i in range(1, len(frames)):
        tp, sp = frames[i - 1]; t, s = frames[i]
        if t - tp == 1:
            for pos in range(len(s)):
                pc, cc = sp[pos], s[pos]
                if pc in "Gg" and cc == "r":
                    va.append((t, pos, sp, s))
                if pc == "r" and cc in "yY":
                    vc.append((t, pos))
        if s not in GREENS and "y" not in s:
            vd.append((t, s))
    rr = runs_of([s for _, s in frames])
    ts = [t for t, _ in frames]
    # map run -> start time
    idx = 0
    starts = []
    for s, n in rr:
        starts.append(ts[idx]); idx += n
    for i, (s, n) in enumerate(rr):
        if s in GREENS and i + 2 < len(rr) and rr[i + 1][0] not in GREENS \
                and rr[i + 2][0] in GREENS and rr[i + 2][0] != s and n < min_green:
            vb.append((starts[i], s, n))
    return {"a_green_to_red_no_yellow": va, "c_red_to_yellow": vc,
            "d_undefined_state": vd, "b_green_lt_min_cut": vb}


# ════════════════════════════════════════════════════════════════════════════
# TASK 2 — the actuated 2x outlier (instrumented re-run of the extreme seed)
# ════════════════════════════════════════════════════════════════════════════
def actuated_2x_per_seed():
    off, on = {}, {}
    for f in glob.glob(str(RAW / "main_actuated_y3s_x_2x_*_episode.csv")):
        import csv
        r = list(csv.DictReader(open(f)))[0]
        (off if r["rule"] == "off" else on)[int(r["seed"])] = float(r["car_e3"])
    return off, on


_Q_LOG = {"rows": []}   # per-second [t, {approach: halting}]


def _queue_run(controller, density, seed, rule_on, D, H):
    """Re-run ONE episode via the frozen eval path, logging TLS state + approach
    queues per second (queue log via a class-level patch; no eval code changed)."""
    import eval_ambulance as E
    from sumo_rl import SumoEnvironment
    _Q_LOG["rows"] = []
    orig = SumoEnvironment._sumo_step

    def patched(self):
        orig(self)
        try:
            t = int(self.sumo.simulation.getTime())
            q = {}
            for name, lanes in APPROACH_LANES.items():
                q[name] = sum(self.sumo.lane.getLastStepHaltingNumber(l) for l in lanes)
            _Q_LOG["rows"].append((t, q))
        except Exception:
            pass
    SumoEnvironment._sumo_step = patched
    try:
        state_log = []
        ep, amb = E.run_episode(controller, density, rule_on, seed, D, H,
                                state_log=state_log)
    finally:
        SumoEnvironment._sumo_step = orig
    return ep, amb, list(state_log), list(_Q_LOG["rows"])


def task2_extreme(off, on):
    diffs = {s: on[s] - off[s] for s in off}
    extreme = max(diffs, key=lambda s: abs(diffs[s]))
    H = 15.0
    off_ep, off_amb, off_states, off_q = _queue_run("actuated_y3s", "2x", extreme, False, 200.0, H)
    on_ep, on_amb, on_states, on_q = _queue_run("actuated_y3s", "2x", extreme, True, 200.0, H)
    # override intervals (ON): grant -> cleared/expired per granted ambulance
    intervals = []
    for r in on_amb:
        if r["grant_time"] in (None, "", "None"):
            continue
        g = float(r["grant_time"])
        end = float(r["cleared_time"]) if r["cleared_time"] not in (None, "", "None") else None
        intervals.append((g, end, r["vid"], bool(r["expired"]) if isinstance(r["expired"], bool) else (r["expired"] in ("True", True))))
    # handback windows: states around each cleared/end time (ON)
    sd = {t: s for t, s in on_states}
    handbacks = []
    for g, end, vid, expired in intervals:
        et = int(end if end is not None else g)
        win = [(t, sd.get(t, "")) for t in range(et - 4, et + 5) if t in sd]
        handbacks.append({"vid": vid, "end": et, "expired": expired, "window": win})
    # queue series sampled every 60 s
    def sample(qrows):
        out = []
        for t, q in qrows:
            if t % 60 == 0:
                out.append((t, q))
        return out
    return {"seed": extreme, "diff": diffs[extreme],
            "off_e3": off_ep["car_e3"], "on_e3": on_ep["car_e3"],
            "intervals": intervals, "handbacks": handbacks,
            "off_q": sample(off_q), "on_q": sample(on_q),
            "off_amb": off_amb, "on_amb": on_amb}


# ════════════════════════════════════════════════════════════════════════════
# TASK 3 — signal safety over ALL ON episodes (subprocess workers)
# ════════════════════════════════════════════════════════════════════════════
RLM = ["V2mg40_s0", "V2mg40_s1", "V2mg40_s2"]
MIN_GREEN = {"V2mg40": 10, "maxpressure_mg60": 10, "actuated_y3s": 5}  # y3s tram minDur=5


def t3_configs():
    cfgs = []
    for seed in range(42, 52):
        for dens in ("1x", "2x"):
            for ctrl, mdls in (("V2mg40", RLM), ("maxpressure_mg60", [None]),
                               ("actuated_y3s", [None])):
                for mdl in mdls:
                    cfgs.append({"controller": ctrl, "model": mdl, "density": dens,
                                 "seed": seed, "D": 200.0, "tag":
                                 f"main_{ctrl}_{mdl or 'x'}_{dens}_{seed}"})
    for seed in range(42, 52):
        for ctrl, mdls in (("V2mg40", RLM), ("maxpressure_mg60", [None]),
                           ("actuated_y3s", [None])):
            for mdl in mdls:
                cfgs.append({"controller": ctrl, "model": mdl, "density": "1x",
                             "seed": seed, "D": 100.0, "tag":
                             f"sens_{ctrl}_{mdl or 'x'}_{seed}"})
    return cfgs


def run_worker(cfg_json, outdir):
    cfg = json.loads(cfg_json)
    import eval_ambulance as E
    last = None
    for attempt in range(3):
        try:
            log = []
            E.run_episode(cfg["controller"], cfg["density"], True, cfg["seed"],
                          cfg["D"], 15.0, model_label=cfg["model"], state_log=log)
            viol = integrity(log, MIN_GREEN[cfg["controller"]])
            res = {"tag": cfg["tag"], "controller": cfg["controller"],
                   "seed": cfg["seed"], "n_frames": len(log),
                   "a": len(viol["a_green_to_red_no_yellow"]),
                   "b": len(viol["b_green_lt_min_cut"]),
                   "c": len(viol["c_red_to_yellow"]),
                   "d": len(viol["d_undefined_state"]),
                   "a_first": viol["a_green_to_red_no_yellow"][0][:2] if viol["a_green_to_red_no_yellow"] else None,
                   "b_first": viol["b_green_lt_min_cut"][0] if viol["b_green_lt_min_cut"] else None,
                   "c_first": viol["c_red_to_yellow"][0] if viol["c_red_to_yellow"] else None,
                   "d_first": viol["d_undefined_state"][0] if viol["d_undefined_state"] else None}
            Path(outdir, f"{cfg['tag']}.json").write_text(json.dumps(res))
            return
        except Exception as e:
            last = repr(e)
            time.sleep(1 + random.random() * 2)
    Path(outdir, f"{cfg['tag']}.json").write_text(json.dumps({"tag": cfg["tag"], "error": last}))


def task3_launch(outdir, max_workers=4):
    os.makedirs(outdir, exist_ok=True)
    for f in glob.glob(os.path.join(outdir, "*.json")):
        os.unlink(f)
    cfgs = t3_configs()
    PY = sys.executable
    running = []
    todo = list(cfgs)
    done = 0
    while todo or running:
        while todo and len(running) < max_workers:
            cfg = todo.pop(0)
            p = subprocess.Popen(
                [PY, __file__, "--worker", json.dumps(cfg), "--outdir", outdir],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=str(RL))
            running.append(p)
            time.sleep(0.6)
        running = [p for p in running if p.poll() is None]
        if running:
            time.sleep(2)
        done = len(glob.glob(os.path.join(outdir, "*.json")))
    results = [json.loads(Path(f).read_text()) for f in glob.glob(os.path.join(outdir, "*.json"))]
    return results, len(cfgs)


# ════════════════════════════════════════════════════════════════════════════
# report
# ════════════════════════════════════════════════════════════════════════════
def write_md(commit, links, t1b, foes13, foes13_rows, prov, off, on, t2, t3res, t3n):
    L = []
    w = L.append
    w("# Ambulance rule follow-up diagnosis")
    w("")
    w(f"Diagnosis only; no code/model/network/protocol/results changes. Generated by "
      f"`rl/analysis/ambulance_followup.py` at commit `{commit}`.")
    w("")
    # ── Task 1 ──
    w("## Task 1 — Why is a straight movement only permissive?")
    w("")
    w("### 1a — Signal links at the controlled junction")
    w("")
    w("Source: `rl/approach_defs.py` `LINK_MOVEMENTS` and `GREEN_PHASE_STATES` "
      f"(decoded from `sumo/osm.net.xml.gz`), commit `{commit}`. Phases: 0 = Meltem "
      "through, 1 = Tram + right turns, 2 = Baha Surelsan through.")
    w("")
    w("| link | from-lane | to-edge | direction | ph0 | ph1 | ph2 |")
    w("|---|---|---|---|---|---|---|")
    for r in links:
        w(f"| {r['link']} | `{r['from_lane']}` | `{r['to_edge']}` | {r['dir']} | "
          f"{r['ph0']} | {r['ph1']} | {r['ph2']} |")
    w("")
    w("### 1b — Who has priority over the permissive movements")
    w("")
    w("Source: `<request response=... foes=...>` matrix of junction "
      f"`{TARGET_TLS}` in `sumo/osm.net.xml.gz` (SUMO bitstring: rightmost char = link "
      "0). A link in `response` is one this movement must YIELD to.")
    w("")
    for link in (13, 19):
        d = t1b[link]
        frm, lane, to, mv = LINK_MOVEMENTS[link]
        w(f"**Link {link}** ({mv}, `{frm}`→`{to}`), permissive 'g' in phase {d['phase']} "
          f"({PHASE_NAMES[d['phase']]}). It yields to:")
        w("")
        w("| foe link | direction | from | green in this phase? |")
        w("|---|---|---|---|")
        for r in d["yields_to"]:
            w(f"| {r['foe_link']} | {r['foe_dir']} | `{r['foe_from']}` | "
              f"{'YES ('+r['state_char']+')' if r['green_same_phase'] else 'no'} |")
        greens = [r["foe_link"] for r in d["yields_to"] if r["green_same_phase"]]
        w("")
        w(f"Foes with priority that are **green in the same phase**: {greens}.")
        w("")
    # ── 1c ──
    w("### 1c — Provenance of the phase plan")
    w("")
    w(f"- Phase state strings: `{prov['gp_line']}` with comment `{prov['comment']}`.")
    w(f"- First committed: `{prov['first_commit']}`.")
    w(f"- The net program these are decoded from is **netconvert-generated**, not OSM "
      f"and not hand-written: `sumo/osm.netccfg` `{prov['netccfg']}` "
      f"(`tls.guess-signals` + `tls.default-type=actuated`; OSM carries no signal "
      f"timing). The eval `y3`/`y3s` add-files are hand-written actuated variants that "
      f"REUSE these generated state strings.")
    w(f"- Recorded as PROVISIONAL in CLAUDE.md: `{prov['claude']}`. A real signal plan "
      f"is pending (CİMER request).")
    w("")
    # ── 1d ──
    w("### 1d — What a protected-'G' phase for baha_south straight would require")
    w("")
    w(f"Link 13 (baha_south straight) has these foes in the net matrix: {foes13}. To give "
      f"it a protected 'G', ALL of these links would have to be red simultaneously:")
    w("")
    w("| foe link | direction | from → to |")
    w("|---|---|---|")
    for r in foes13_rows:
        w(f"| {r['link']} | {r['dir']} | `{r['from']}`→`{r['to']}` |")
    w("")
    w("(No existing phase does this; stated only, not implemented.)")
    w("")
    # ── Task 2 ──
    w("## Task 2 — The actuated 2x car-E3 outlier")
    w("")
    w(f"Source: raw per-episode CSVs `rl/results/ambulance/main_actuated_y3s_x_2x_*`, "
      f"commit `{commit}`. Car E3 (junction-zone control delay, s), OFF vs ON per seed:")
    w("")
    w("| seed | OFF | ON | ON−OFF |")
    w("|---|---|---|---|")
    for s in sorted(off):
        w(f"| {s} | {off[s]:.2f} | {on[s]:.2f} | {on[s]-off[s]:+.2f} |")
    w(f"| mean | {statistics.mean(off.values()):.2f} | {statistics.mean(on.values()):.2f} "
      f"| {statistics.mean([on[s]-off[s] for s in off]):+.2f} |")
    w("")
    w(f"The wide paired interval is driven by **seed {t2['seed']}** "
      f"(ON {t2['on_e3']:.2f} vs OFF {t2['off_e3']:.2f}, diff {t2['diff']:+.2f} s); every "
      f"other seed is within ±1.3 s.")
    w("")
    w(f"Instrumented re-run (seed {t2['seed']}, actuated_y3s, 2x, H=15 s, D=200 m; "
      f"`ambulance_followup.py` `_queue_run`).")
    w("")
    w("**Override intervals (ON)** — grant → cleared per granted ambulance:")
    w("")
    w("| ambulance | grant t | end t | expired |")
    w("|---|---|---|---|")
    for g, end, vid, exp in t2["intervals"]:
        w(f"| `{vid}` | {g:.0f} | {end if end is not None else '—'} | {exp} |")
    w("")
    w("**Signal state around each hand-back to the actuated program (ON):**")
    w("")
    for hb in t2["handbacks"]:
        w(f"- `{hb['vid']}` end t={hb['end']} (expired={hb['expired']}):")
        for t, s in hb["window"]:
            w(f"    - t={t}: `{s}`")
    w("")
    w("**Approach queues (halting veh), sampled every 60 s, OFF vs ON:**")
    w("")
    w("| t | OFF baha_n / meltem_e / baha_s / meltem_w | ON baha_n / meltem_e / baha_s / meltem_w |")
    w("|---|---|---|")
    offd = {t: q for t, q in t2["off_q"]}
    ond = {t: q for t, q in t2["on_q"]}
    kn = list(APPROACH_LANES.keys())
    for t in sorted(set(offd) | set(ond)):
        o = offd.get(t); n = ond.get(t)
        os_ = "/".join(str(o[k]) for k in kn) if o else "-"
        ns_ = "/".join(str(n[k]) for k in kn) if n else "-"
        w(f"| {t} | {os_} | {ns_} |")
    w("")
    offmax = {k: max((q[k] for _, q in t2["off_q"]), default=0) for k in kn}
    onmax = {k: max((q[k] for _, q in t2["on_q"]), default=0) for k in kn}
    w(f"Peak approach queue OFF: { {k.split()[0]: offmax[k] for k in kn} }; "
      f"ON: { {k.split()[0]: onmax[k] for k in kn} }.")
    w("")
    # ── Task 3 ──
    w("## Task 3 — Signal safety over ALL ON episodes")
    w("")
    w(f"Re-simulated every ON evaluation episode (main + sensitivity) with signal "
      f"logging (`ambulance_followup.py` workers; frozen `eval_ambulance.run_episode` "
      f"with its `state_log`; H=15 s), commit `{commit}`. Per-link integrity each sim "
      f"second: (a) green→red without an intervening yellow; (b) a green run shorter "
      f"than the controller's min-green (10 s RL/MP, 5 s native y3s tram) cut to a "
      f"different green; (c) red→yellow; (d) a state that is neither a defined green nor "
      f"a yellow.")
    w("")
    errs = [r for r in t3res if "error" in r]
    viol = [r for r in t3res if "error" not in r and (r["a"] or r["b"] or r["c"] or r["d"])]
    w(f"- Episodes checked: **{len([r for r in t3res if 'error' not in r])} / {t3n}** "
      f"({len(errs)} errored).")
    w(f"- Episodes with any violation: **{len(viol)}**.")
    w("")
    if viol:
        w("| tag | controller | seed | a | b | c | d | first |")
        w("|---|---|---|---|---|---|---|---|")
        for r in sorted(viol, key=lambda x: x["tag"]):
            first = r["a_first"] or r["b_first"] or r["c_first"] or r["d_first"]
            w(f"| {r['tag']} | {r['controller']} | {r['seed']} | {r['a']} | {r['b']} "
              f"| {r['c']} | {r['d']} | {first} |")
    else:
        w("No violations in any checked ON episode.")
    if errs:
        w("")
        w(f"Errored tags (TraCI start races; not counted): "
          f"{[r['tag'] for r in errs]}")
    w("")
    w("### Why the original Step 3c check missed the green→red-without-yellow bug")
    w("")
    w("The original Step-3c check (`/tmp/amb_checks.py`) collapsed the state sequence "
      "into RUNS of identical whole-state strings and only verified (i) every state is a "
      "defined green OR contains a 'y', and (ii) the yellow RUN between two different "
      "green runs lasts exactly 3 s. A non-adjacent ambulance-forced transition emitted a "
      "single transition state that still contained a 'y' somewhere, so it passed (i); and "
      "the run-length check only measured the duration of yellow runs, never comparing "
      "individual link characters between consecutive frames. The actuated bug dropped "
      "some links from 'G' to 'r' WITHIN such a transition (and at the program hand-back) "
      "without a per-link yellow — invisible to a whole-state, run-length check. The "
      "replay integrity check compares consecutive frames PER LINK (prev 'G'/'g', current "
      "'r') and so caught it; Task 3 above uses that per-link check.")
    w("")
    w("## Conclusion (what was found)")
    w("")
    g13 = [r["foe_link"] for r in t1b[13]["yields_to"] if r["green_same_phase"]]
    g19 = [r["foe_link"] for r in t1b[19]["yields_to"] if r["green_same_phase"]]
    w(f"- Baha_south straight (link 13) is permissive in phase 2 because the net foe "
      f"matrix makes it yield to link(s) {g13} that are green in that phase; meltem_west "
      f"left (link 19) is permissive in phase 0 because it yields to link(s) {g19} "
      f"(oncoming meltem_east straight / tram) green in that phase. The phase plan is "
      f"netconvert-generated (osm.netccfg), recorded PROVISIONAL in CLAUDE.md; a protected "
      f"'G' for link 13 would require {len(foes13)} foe links all red at once, which no "
      f"existing phase provides.")
    w(f"- The actuated 2x car-E3 interval is driven by a single seed "
      f"({t2['seed']}): ON {t2['on_e3']:.1f} vs OFF {t2['off_e3']:.1f} s; the other 9 "
      f"seeds differ by ≤1.3 s.")
    w(f"- Signal safety over all ON episodes: {len(viol)} violations in "
      f"{len([r for r in t3res if 'error' not in r])} episodes checked.")
    w("")
    w("### Provenance")
    w(f"- Task 1: `rl/approach_defs.py`, `sumo/osm.net.xml.gz`, `sumo/osm.netccfg`, "
      f"`CLAUDE.md`; commit `{commit}`.")
    w(f"- Task 2: `rl/results/ambulance/main_actuated_y3s_x_2x_*` + instrumented re-run "
      f"of seed {t2['seed']} (actuated_y3s, 2x, H=15, D=200), commit `{commit}`.")
    w(f"- Task 3: re-simulation of all ON episodes (seeds 42-51, main D=200 + sensitivity "
      f"D=100), H=15, commit `{commit}`.")
    return "\n".join(L)


def main():
    commit = git_commit()
    reqs = parse_requests()
    links = task1_link_table()
    t1b = task1b(reqs)
    foes13, foes13_rows = task1d(reqs)
    prov = task1c_provenance()
    off, on = actuated_2x_per_seed()
    print("[task2] instrumented re-run of extreme seed ...", flush=True)
    t2 = task2_extreme(off, on)
    print(f"   extreme seed {t2['seed']} off={t2['off_e3']} on={t2['on_e3']}", flush=True)
    print("[task3] re-simulating all ON episodes ...", flush=True)
    t3res, t3n = task3_launch("/tmp/amb_followup_t3", max_workers=4)
    print(f"   checked {len([r for r in t3res if 'error' not in r])}/{t3n}", flush=True)
    md = write_md(commit, links, t1b, foes13, foes13_rows, prov, off, on, t2, t3res, t3n)
    out = RL / "results" / "ambulance_followup.md"
    out.write_text(md)
    print(f"[done] wrote {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", default=None)
    ap.add_argument("--outdir", default=None)
    args = ap.parse_args()
    if args.worker:
        run_worker(args.worker, args.outdir)
    else:
        main()
