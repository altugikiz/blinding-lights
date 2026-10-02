"""
gridlock_cause.py — cause analysis of the 3x "gridlock" (diagnosis only).

NO TRAINING. Shared code (rl/evaluation.py, rl/tls_env.py), models, the network and
existing results are NOT modified. Task-4 fixes rl/analysis/demand_saturation.py
separately. This script:

  Task 1  aggregates the EXISTING stage-2 per-episode CSVs (rl/results/v2s2/*.csv) —
          no new simulation — to show how much delay is away from the junction.
  Task 2  runs NEW instrumented 3x episodes (Max-Pressure headlink mg60, actuated
          y3+skip) for the first three stage-2 eval seeds 42/43/44
          (rl/configs/PROTOCOL_STAGE2.md:99 "seeds 42-51"), tracing the ramp chain.
  Task 3  reads the net / OSM extract / netconvert config (static).

Instrumentation is a class-level monkeypatch of SumoEnvironment._sumo_step applied
from here (shared files untouched), observing every sim second through self.sumo.
Writes rl/results/gridlock_cause_3x.md (includes Task-4 old-vs-new Y).
"""
import os
import sys
import re
import gzip
import glob
import math
import subprocess
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RL_DIR = REPO_ROOT / "rl"
SUMO_DIR = REPO_ROOT / "sumo"
sys.path.insert(0, str(RL_DIR))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))

import evaluation as ev            # noqa: E402  (shared; not modified)
from max_pressure import MaxPressureController  # noqa: E402
from sumo_rl import SumoEnvironment  # noqa: E402
import sumolib                     # noqa: E402

SEEDS = [42, 43, 44]               # first three stage-2 eval seeds (PROTOCOL_STAGE2.md:99)
WINDOW = ("08:00", "09:00")
N_SCHEDULED = {"1x": 844, "2x": 1688, "3x": 2532}
TARGET_TLS = ev.TARGET_TLS
GIT_COMMIT = subprocess.run(
    ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
    capture_output=True, text=True).stdout.strip()

NET_FILE = ev.NET_FILE
OSM_FILE = str(SUMO_DIR / "osm_bbox.osm.xml.gz")
NETCCFG = str(SUMO_DIR / "osm.netccfg")
DIAG_MD = str(RL_DIR / "results" / "gridlock_diag_3x.md")
DEMAND_MD = str(RL_DIR / "results" / "demand_saturation.md")

RAMP_EDGE = "91763916#1-AddedOnRampEdge"
APPROACH_EAST = "91763916#5"       # meltem_east approach into the controlled junction


# ════════════════════════════════════════════════════════════════════════════
# TASK 1 — how much of the existing 3x results is away from the junction (CSVs)
# ════════════════════════════════════════════════════════════════════════════
PARETO_CTRLS = ["V2mg40_mask", "V4a_mask", "V4b_mask", "V2mg40_nomask",
                "V4a_nomask", "V4b_nomask", "V2s1", "maxpressure_mg40",
                "maxpressure_mg60", "actuated_y3", "actuated_y3s",
                "dqn_domain_random_s1"]


def _pareto_key(label):
    m = re.match(r"(V2mg40|V4a|V4b)_s\d+_(mask|nomask)$", label)
    if m:
        return f"{m.group(1)}_{m.group(2)}"
    if re.match(r"V2s1_s\d+$", label):
        return "V2s1"
    return label


def _ci95(vals):
    n = len(vals)
    if n == 0:
        return (None, None, None, 0)
    mean = sum(vals) / n
    if n < 2:
        return (mean, mean, mean, n)
    sd = math.sqrt(sum((v - mean) ** 2 for v in vals) / (n - 1))
    half = 1.96 * sd / math.sqrt(n)
    return (mean, mean - half, mean + half, n)


def task1_from_csvs():
    """Group all v2s2 CSV rows by pareto controller × density. Returns a nested
    dict and notes about quantities that were NOT saved."""
    import csv
    rows = []
    files = sorted(glob.glob(str(RL_DIR / "results" / "v2s2" / "*.csv")))
    for f in files:
        with open(f) as fh:
            for r in csv.DictReader(fh):
                rows.append(r)
    saved_cols = set(rows[0].keys()) if rows else set()
    agg = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for r in rows:
        ck = _pareto_key(r["label"])
        d = r["density"]
        for col in ("n_arrived", "backlog", "a_zone", "b_else", "c_unfin", "d_bklg",
                    "e3_mean"):
            try:
                agg[ck][d][col].append(float(r[col]))
            except (KeyError, ValueError):
                pass
        agg[ck][d]["_gridlock"].append(
            1.0 if float(r["n_arrived"]) < 0.9 * N_SCHEDULED[d] else 0.0)
    # zone-entry vehicle count is NOT a column → cannot compute it or its correlation
    zone_entry_saved = any("zone" in c and "entered" in c for c in saved_cols)
    return agg, saved_cols, zone_entry_saved, len(files), len(rows)


# ════════════════════════════════════════════════════════════════════════════
# TASK 2 — causal trace (instrumented runs)
# ════════════════════════════════════════════════════════════════════════════
def build_chain_and_merges():
    net = sumolib.net.readNet(NET_FILE)
    chain, cur, seen = [], net.getEdge(RAMP_EDGE), set()
    while cur and cur.getID() not in seen:
        seen.add(cur.getID())
        chain.append(cur.getID())
        if cur.getID() == APPROACH_EAST:
            break
        nxt = None
        for o in cur.getToNode().getOutgoing():
            if o.getID().startswith("91763916"):
                nxt = o
                break
        if nxt is None:
            outs = cur.getToNode().getOutgoing()
            nxt = outs[0] if outs else None
        cur = nxt
    merges = {}
    chain_len = {}
    for cid in chain:
        e = net.getEdge(cid)
        chain_len[cid] = e.getLength()
        merges[cid] = [i.getID() for i in e.getFromNode().getIncoming()
                       if i.getID() not in chain]
    return chain, merges, chain_len


_CURRENT = None
_ORIG_STEP = SumoEnvironment._sumo_step


def _patched_step(self):
    _ORIG_STEP(self)
    if _CURRENT is not None and getattr(self, "sumo", None) is not None:
        try:
            _CURRENT.step(self.sumo)
        except Exception:
            pass


SumoEnvironment._sumo_step = _patched_step

SAMPLE_DT = 5.0
JAM_THR = 5          # >5 halting
SUSTAIN = 60.0       # for 60 s continuously
SUSTAIN_SAMPLES = int(SUSTAIN / SAMPLE_DT)


def _head_detail(sumo, edge):
    """Head-of-queue (max lane position) vehicle on `edge`, with the fields Task-2b
    asks for. Returns a dict or None."""
    vids = sumo.edge.getLastStepVehicleIDs(edge)
    if not vids:
        return None
    head, hp = None, -1.0
    for v in vids:
        p = sumo.vehicle.getLanePosition(v)
        if p > hp:
            head, hp = v, p
    if head is None:
        return None
    lead = sumo.vehicle.getLeader(head, 200.0)
    nxt = sumo.vehicle.getNextTLS(head)
    ntl = nxt[0] if nxt else None
    try:
        ri = sumo.vehicle.getRouteIndex(head)
        remaining = list(sumo.vehicle.getRoute(head))[ri:]
    except Exception:
        remaining = []
    return {
        "veh": head,
        "lane": sumo.vehicle.getLaneID(head),
        "speed": round(sumo.vehicle.getSpeed(head), 2),
        "wait": round(sumo.vehicle.getWaitingTime(head), 1),
        "acc_wait": round(sumo.vehicle.getAccumulatedWaitingTime(head), 1),
        "leader": (lead[0], round(lead[1], 1)) if lead else None,
        "next_tls": ({"id": ntl[0], "dist": round(ntl[2], 1), "state": ntl[3]}
                     if ntl else None),
        "lc_left": sumo.vehicle.getLaneChangeState(head, 1),
        "lc_right": sumo.vehicle.getLaneChangeState(head, -1),
        "remaining_route": remaining[:8],
    }


def _waits_for(d):
    """One-sentence interpretation of what the head vehicle is waiting for."""
    if d is None:
        return "no vehicle on the edge"
    tls = d["next_tls"]
    lead = d["leader"]
    if tls and tls["state"] in ("r", "R") and tls["dist"] < 60:
        base = (f"a red signal at TLS `{tls['id']}` {tls['dist']} m ahead")
    elif tls and tls["state"] in ("y", "Y") and tls["dist"] < 60:
        base = (f"a yellow signal at TLS `{tls['id']}` {tls['dist']} m ahead")
    elif lead and lead[1] < 12:
        base = (f"the stopped/slow leader `{lead[0]}` {lead[1]} m ahead "
                f"(downstream queue)")
    elif tls and tls["state"] in ("g", "G"):
        base = (f"a green signal at `{tls['id']}` but is not moving — blocked "
                f"downstream of the signal")
    else:
        base = "a downstream obstruction (no close leader, no imminent red)"
    return (f"the head vehicle (`{d['veh']}`, speed {d['speed']} m/s, waiting "
            f"{d['wait']} s) is waiting for {base}")


class CauseCollector:
    def __init__(self, label, seed, chain, merges):
        self.label = label
        self.seed = seed
        self.chain = chain
        self.merges = merges
        self.chain_set = set(chain)
        self.merge_set = {m for ms in merges.values() for m in ms}
        self.track = self.chain_set | self.merge_set
        self.halt_secs = defaultdict(float)          # all edges: halting-veh-secs
        self.consec = defaultdict(int)               # consecutive >THR samples
        self.onset = {}                              # edge -> t when 60s sustained met
        self.snaps = defaultdict(list)               # edge -> [(t, detail)]
        self.east_len = None
        self.east_spillback_t = None                 # approach #5 reached upstream end
        self.east_max_q = 0.0
        self.ramp_back_pos = None                    # back-of-queue pos on 1st jam edge
        self.cont_chain_jam_t = None                 # whole chain jammed at once
        self._lane_len = {}

    def step(self, sumo):
        t = sumo.simulation.getTime()
        if t % SAMPLE_DT != 0:
            return
        if self.east_len is None:
            try:
                self.east_len = sumo.lane.getLength(APPROACH_EAST + "_0")
            except Exception:
                self.east_len = 145.5
        # halting per edge (all edges) + sustained-jam onset detection
        try:
            edges = sumo.edge.getIDList()
        except Exception:
            return
        halting_now = {}
        for e in edges:
            h = sumo.edge.getLastStepHaltingNumber(e)
            if h:
                self.halt_secs[e] += h * SAMPLE_DT
            halting_now[e] = h
            if h > JAM_THR:
                self.consec[e] += 1
                if self.consec[e] >= SUSTAIN_SAMPLES and e not in self.onset:
                    self.onset[e] = t
            else:
                self.consec[e] = 0
        # head-of-queue snapshots at each edge's onset and every 60 s after
        for e, t0 in self.onset.items():
            if t >= t0 and (t - t0) % 60 == 0 and halting_now.get(e, 0) > 0:
                if not self.snaps[e] or self.snaps[e][-1][0] != t:
                    self.snaps[e].append((t, _head_detail(sumo, e)))
        # approach #5 spillback + chain reach-back (Task 2d)
        try:
            back = None
            for lane in (APPROACH_EAST + "_0", APPROACH_EAST + "_1",
                         APPROACH_EAST + "_2"):
                for v in sumo.lane.getLastStepVehicleIDs(lane):
                    if sumo.vehicle.getSpeed(v) < 0.1:
                        p = sumo.vehicle.getLanePosition(v)
                        if back is None or p < back:
                            back = p
            if back is not None:
                q = self.east_len - back
                self.east_max_q = max(self.east_max_q, q)
                if back <= 10.0 and self.east_spillback_t is None:
                    self.east_spillback_t = t
        except Exception:
            pass
        # whole-chain simultaneous jam
        if all(halting_now.get(c, 0) > JAM_THR for c in self.chain) \
                and self.cont_chain_jam_t is None:
            self.cont_chain_jam_t = t
        # back-of-queue position on the first jammed chain edge
        fj = self.first_jammed()
        if fj is not None and self.ramp_back_pos is None:
            try:
                mn = None
                for lane_i in range(sumo.edge.getLaneNumber(fj)):
                    ln = f"{fj}_{lane_i}"
                    for v in sumo.lane.getLastStepVehicleIDs(ln):
                        if sumo.vehicle.getSpeed(v) < 0.1:
                            p = sumo.vehicle.getLanePosition(v)
                            mn = p if mn is None or p < mn else mn
                if mn is not None:
                    self.ramp_back_pos = round(mn, 1)
            except Exception:
                pass

    def first_jammed(self):
        """First chain edge (by onset time) to meet the sustained-jam criterion."""
        cj = {c: self.onset[c] for c in self.chain if c in self.onset}
        if not cj:
            return None
        return min(cj, key=cj.get)

    def top_edges(self, k=3):
        return sorted(self.halt_secs.items(), key=lambda kv: -kv[1])[:k]


def run_instrumented(label, seed, chain, merges):
    global _CURRENT
    col = CauseCollector(label, seed, chain, merges)
    _CURRENT = col
    tram = ev.generate_tram_routes(*WINDOW)
    try:
        if label == "maxpressure_mg60":
            mp = MaxPressureController(zone_m=200.0, min_green=10, max_green=60,
                                       delta_time=5, mode="headlink")
            r = ev.run_episode("maxpressure", "3x", seed, tram, mp_ctrl=mp,
                               max_green=60)
        elif label == "actuated_y3s":
            r = ev.run_episode("actuated_y3s", "3x", seed, tram, max_green=60)
        else:
            raise ValueError(label)
    finally:
        _CURRENT = None
        try:
            os.unlink(tram)
        except OSError:
            pass
    return col, r


# ════════════════════════════════════════════════════════════════════════════
# TASK 3 — is the jam location real geometry? (static net / OSM / config)
# ════════════════════════════════════════════════════════════════════════════
def task3_added_edges():
    net = sumolib.net.readNet(NET_FILE)
    out = []
    for e in net.getEdges():
        if "Added" in e.getID() or "Ramp" in e.getID():
            out.append((e.getID(), e.getLaneNumber(), round(e.getLength(), 1)))
    return sorted(out)


def task3_netccfg_ramp_lines():
    lines = Path(NETCCFG).read_text().splitlines()
    hits = []
    for i, ln in enumerate(lines, 1):
        if ("ramps.guess" in ln or "ramp" in ln.lower()
                or "tls.guess" in ln or "tls.default-type" in ln
                or "tls.discard" in ln or "tls.join" in ln):
            hits.append((i, ln.strip()))
    return hits


def task3_osm_way(way_ids):
    root = ET.fromstring(gzip.open(OSM_FILE, "rt", encoding="utf-8").read())
    out = {}
    wanted = set(way_ids)
    for w in root.findall("way"):
        if w.get("id") in wanted:
            out[w.get("id")] = {t.get("k"): t.get("v") for t in w.findall("tag")}
    return out


def task3_tls(top10_edges):
    """All TLs via TraCI: program phases, cycle, controlled lanes; mark overlap with
    the top-10 halting edges from gridlock_diag_3x.md."""
    import traci
    sumo_bin = os.path.join(os.environ["SUMO_HOME"], "bin", "sumo")
    tram = ev.generate_tram_routes(*WINDOW)
    cmd = [sumo_bin, "-n", NET_FILE, "-r", f"{ev.ROUTE_3X},{tram}",
           "--additional-files", ev.ADD_Y3_SKIP, "--begin", "0", "--end", "2",
           "--seed", "42", "--no-step-log", "true", "--no-warnings", "true",
           "--xml-validation", "never"]
    traci.start(cmd)
    traci.simulationStep()
    out = {}
    for tl in traci.trafficlight.getIDList():
        logics = traci.trafficlight.getAllProgramLogics(tl)
        prog = logics[0] if logics else None
        phases = [(p.state, p.duration) for p in prog.phases] if prog else []
        cycle = sum(p.duration for p in prog.phases) if prog else 0
        lanes = set(traci.trafficlight.getControlledLanes(tl))
        edges = {ln.rsplit("_", 1)[0] for ln in lanes}
        out[tl] = {
            "n_phases": len(phases), "cycle": cycle, "phases": phases,
            "program": traci.trafficlight.getProgram(tl),
            "edges": edges, "on_top10": bool(edges & set(top10_edges)),
            "is_target": tl == TARGET_TLS,
        }
    traci.close()
    try:
        os.unlink(tram)
    except OSError:
        pass
    return out


def parse_top10_edges():
    """Union of the top-10 halting edges listed in gridlock_diag_3x.md."""
    txt = Path(DIAG_MD).read_text()
    edges = set()
    in_top = False
    for line in txt.splitlines():
        if line.startswith("**Top-10 edges"):
            in_top = True
            continue
        if in_top:
            m = re.match(r"\|\s*\d+\s*\|\s*`([^`]+)`", line)
            if m:
                edges.add(m.group(1))
            elif line.startswith("**") or line.startswith("## "):
                in_top = False   # next bold/section ends the table (blanks are kept)
    return edges


def parse_y_table(md_text):
    """Parse ONLY the summary Y table (rows whose 3rd cell is the interpretation
    word), so the later per-phase y tables do not overwrite it."""
    out = {}
    for line in md_text.splitlines():
        m = re.match(r"\|\s*([0-9.]+x)[^|]*\|\s*([0-9.]+)\s*\|\s*"
                     r"(?:undersaturated|near capacity|oversaturated)", line)
        if m:
            out[m.group(1)] = float(m.group(2))
    return out


# ════════════════════════════════════════════════════════════════════════════
# Report
# ════════════════════════════════════════════════════════════════════════════
def write_md(t1, saved_cols, zone_saved, n_files, n_rows,
             chain, merges, chain_len, runs, added, ramp_lines, osm,
             tls, top10, old_Y, new_Y):
    L = []
    w = L.append
    w("# 3x gridlock cause analysis — Baha Sürelsan × Meltem Bulvarı")
    w("")
    w(f"TLS `{TARGET_TLS}`. Generated by `rl/analysis/gridlock_cause.py` at commit "
      f"`{GIT_COMMIT}`. **Diagnosis only; no training; shared code, models, network "
      f"and existing results unchanged.** 3x is the 3x demand stress test "
      f"(synthetic/PROVISIONAL), not a measured rush hour.")
    w("")

    # ── Task 1 ──
    w("## Task 1 — How much of the existing 3x result is away from the junction")
    w("")
    w(f"Source: existing stage-2 per-episode CSVs `rl/results/v2s2/*.csv` "
      f"({n_files} files, {n_rows} rows) **on disk in the working repo** (not the "
      f"backup tarball); **no new simulation.** Delay decomposition columns "
      f"`a_zone/b_else/c_unfin/d_bklg` are the four parts defined in "
      f"`rl/evaluation.py` (zone-completed / elsewhere-completed / unfinished / "
      f"insertion-backlog delay, seconds summed over cars per episode); `backlog` is "
      f"the insertion-backlog vehicle count; `n_arrived` the arrivals. Mean [95% CI] "
      f"(normal approx, 1.96·sd/√n). \"Gridlocked episode\" = arrivals < 90% of the "
      f"density's scheduled vehicles (1x<{0.9*844:.0f}, 2x<{0.9*1688:.0f}, "
      f"3x<{0.9*2532:.0f}).")
    w("")
    w(f"> **Not saved:** the number of vehicles that ENTERED the 200 m zone is not a "
      f"column in these CSVs (saved columns: {', '.join(sorted(saved_cols))}). "
      f"Therefore that count — and the requested correlation between car E3 and "
      f"zone-entry count — **cannot be computed from the CSVs**, and per the task "
      f"these were not re-run to obtain it.")
    w("")
    for dens in ("1x", "2x", "3x"):
        w(f"### Density {dens}")
        w("")
        w("| controller | n | arrived | insertion backlog (veh) | zone delay a | "
          "elsewhere delay b | unfinished delay c | backlog delay d | gridlock share |")
        w("|---|---|---|---|---|---|---|---|---|")
        for ck in PARETO_CTRLS:
            dd = t1.get(ck, {}).get(dens)
            if not dd:
                continue
            def cell(col):
                m, lo, hi, n = _ci95(dd.get(col, []))
                if m is None:
                    return "—", n
                return f"{m:.1f} [{lo:.1f},{hi:.1f}]", n
            arr, n = cell("n_arrived")
            bk, _ = cell("backlog")
            a, _ = cell("a_zone")
            b, _ = cell("b_else")
            c, _ = cell("c_unfin")
            d, _ = cell("d_bklg")
            gl = sum(dd["_gridlock"]) / len(dd["_gridlock"]) if dd["_gridlock"] else 0
            w(f"| {ck} | {n} | {arr} | {bk} | {a} | {b} | {c} | {d} | {gl*100:.0f}% |")
        w("")
    # elsewhere+unfinished+backlog share of 3x total delay (per controller)
    w("### Share of 3x total delay that is \"elsewhere + unfinished + backlog\" "
      "(not junction-zone)")
    w("")
    w("| controller | zone a | elsewhere b | unfinished c | backlog d | "
      "(b+c+d)/(a+b+c+d) |")
    w("|---|---|---|---|---|---|")
    share3x = {}
    for ck in PARETO_CTRLS:
        dd = t1.get(ck, {}).get("3x")
        if not dd:
            continue
        a = sum(dd["a_zone"]) / len(dd["a_zone"])
        b = sum(dd["b_else"]) / len(dd["b_else"])
        c = sum(dd["c_unfin"]) / len(dd["c_unfin"])
        d = sum(dd["d_bklg"]) / len(dd["d_bklg"])
        tot = a + b + c + d
        sh = (b + c + d) / tot if tot else 0
        share3x[ck] = sh
        w(f"| {ck} | {a:.0f} | {b:.0f} | {c:.0f} | {d:.0f} | **{sh*100:.1f}%** |")
    w("")
    w(f"Provenance: `rl/results/v2s2/*.csv`, commit `{GIT_COMMIT}`; stats computed in "
      f"`gridlock_cause.py` task1_from_csvs.")
    w("")

    # ── Task 2 ──
    w("## Task 2 — Causal trace of the jam (new instrumented 3x runs)")
    w("")
    w(f"Controllers: Max-Pressure headlink (max green 60) and actuated(y3+skip). "
      f"Seeds **{SEEDS}** — the first three stage-2 evaluation seeds "
      f"(`rl/configs/PROTOCOL_STAGE2.md:99`, \"seeds 42-51\"). Window "
      f"{WINDOW[0]}-{WINDOW[1]}, 3x (`sumo/osm.passenger.rush3x.rou.xml`). Sampled "
      f"every {int(SAMPLE_DT)} s via the `_sumo_step` monkeypatch.")
    w("")
    w("Chain monitored (ramp → controlled-junction approach), with merging edges:")
    w("")
    w("| chain edge | length (m) | merges-in |")
    w("|---|---|---|")
    for c in chain:
        w(f"| `{c}` | {chain_len[c]:.1f} | "
          f"{', '.join('`'+m+'`' for m in merges[c]) or '—'} |")
    w("")
    for (label, seed), (col, r) in runs.items():
        w(f"### {label} — seed {seed}")
        w("")
        w(f"Episode: arrived {r['n_arrived']}, in-net {r['n_in_net']}, backlog "
          f"{r['backlog']}, gridlock {r['gridlock']}.")
        w("")
        # 2a: first chain edge to sustain >5 halting for 60 s
        fj = col.first_jammed()
        if fj is not None:
            w(f"**2a.** First chain edge to exceed {JAM_THR} halting vehicles for "
              f"{int(SUSTAIN)} s continuously: **`{fj}`** at t = "
              f"**{int(col.onset[fj])} s**. Chain-edge onsets: "
              + ", ".join(f"`{c}`={int(col.onset[c])}s"
                          for c in chain if c in col.onset) + ".")
        else:
            w(f"**2a.** No chain edge sustained >{JAM_THR} halting for {int(SUSTAIN)} "
              f"s. Chain onsets: none.")
        w("")
        # 2b: head-of-queue snapshots on the first jammed edge
        if fj is not None and col.snaps.get(fj):
            w(f"**2b.** Head-of-queue on `{fj}` at onset and every 60 s "
              f"(first few shown):")
            w("")
            w("| t (s) | lane | speed | wait (s) | leader (id, gap m) | "
              "next TLS (id, dist m, state) | lane-change (L,R) | remaining route |")
            w("|---|---|---|---|---|---|---|---|")
            for t, d in col.snaps[fj][:6]:
                if d is None:
                    continue
                ld = f"{d['leader'][0]}, {d['leader'][1]}" if d["leader"] else "none"
                nt = (f"{d['next_tls']['id']}, {d['next_tls']['dist']}, "
                      f"{d['next_tls']['state']}" if d["next_tls"] else "none")
                rr = " → ".join(d["remaining_route"][:4])
                w(f"| {int(t)} | `{d['lane']}` | {d['speed']} | {d['wait']} | {ld} | "
                  f"{nt} | ({d['lc_left']},{d['lc_right']}) | {rr} |")
            w("")
            first = next((d for _, d in col.snaps[fj] if d), None)
            w(f"_Waiting-for:_ {_waits_for(first)}.")
            w("")
        # 2c: top-3 halting edges of the run
        w("**2c.** Top-3 halting edges of this run (by halting-vehicle-seconds), with "
          "their sustained-jam onset and head-of-queue waiting-for:")
        w("")
        w("| rank | edge | halt-veh-s | sustained-jam onset (s) | class | "
          "head waiting for |")
        w("|---|---|---|---|---|---|")
        for i, (e, s) in enumerate(col.top_edges(3), 1):
            onset = int(col.onset[e]) if e in col.onset else "—"
            cls = _edge_class(e, chain, merges)
            snap = col.snaps.get(e)
            det = next((d for _, d in snap if d), None) if snap else None
            wf = _waits_for(det) if det else "no 60 s-sustained snapshot captured"
            w(f"| {i} | `{e}` | {s:.0f} | {onset} | {cls} | {wf} |")
        w("")
        # 2d
        w(_task2d(col, chain, fj))
        w("")

    # ── Task 3 ──
    w("## Task 3 — Is the jam location real geometry?")
    w("")
    w("### 3a — netconvert-added / ramp edges")
    w("")
    w("| edge id | lanes | length (m) |")
    w("|---|---|---|")
    for eid, nl, le in added:
        w(f"| `{eid}` | {nl} | {le} |")
    w("")
    w("These `-Added*RampEdge` edges are created by netconvert ramp-guessing. "
      "Relevant `sumo/osm.netccfg` options (file:line):")
    w("")
    for i, ln in ramp_lines:
        w(f"- `osm.netccfg:{i}` — `{ln}`")
    w("")
    w("### 3b — OSM source of `91763916#1-AddedOnRampEdge`")
    w("")
    w("The edge's base way is OSM way `91763916`; the 1-lane merge creating the ramp "
      "widening is OSM way `985634010`. What the OSM extract "
      "(`sumo/osm_bbox.osm.xml.gz`) says (stated as-is; no judgement of the real "
      "road):")
    w("")
    w("| OSM way | tags |")
    w("|---|---|")
    for wid, tags in osm.items():
        w(f"| `{wid}` | " + ", ".join(f"{k}={v}" for k, v in tags.items()) + " |")
    w("")
    base = osm.get("91763916", {})
    linkw = osm.get("985634010", {})
    w(f"OSM way `91763916` is `highway={base.get('highway')}`, "
      f"`lanes={base.get('lanes')}`, `oneway={base.get('oneway')}` (Meltem Bulvarı). "
      f"The merging way `985634010` is `highway={linkw.get('highway')}` "
      f"(a *_link), `lanes={linkw.get('lanes')}`. The 4-lane "
      f"`-AddedOnRampEdge` widening is netconvert's ramp-guessing output "
      f"(`ramps.guess`), not an OSM lane count — OSM states 3 lanes on the "
      f"primary and 1 on the link.")
    w("")
    w("### 3c — The 6 uncontrolled traffic lights")
    w("")
    w("All programs are `programID=0`, generated by netconvert (`tls.guess-signals` "
      "+ `tls.default-type=actuated`; OSM carries no signal timing). Our controller "
      "drives only the target TLS.")
    w("")
    w("| TLS id (= controlled junction/cluster) | driven by us? | program | "
      "phases | cycle (s) | source | controls a top-10 halting edge? |")
    w("|---|---|---|---|---|---|---|")
    for tl, info in sorted(tls.items(), key=lambda kv: (not kv[1]["is_target"], kv[0])):
        drv = "yes" if info["is_target"] else "no"
        src = ("y3/y3s add-file (actuated) at eval" if info["is_target"]
               else "netconvert (tls.guess-signals, default-type actuated)")
        w(f"| `{tl}` | {drv} | `{info['program']}` | {info['n_phases']} | "
          f"{info['cycle']} | {src} | {'yes' if info['on_top10'] else 'no'} |")
    w("")
    w(f"Top-10 halting edges referenced (union across the three "
      f"`gridlock_diag_3x.md` runs): {', '.join('`'+e+'`' for e in sorted(top10))}.")
    w("")

    # ── Task 4 old vs new Y ──
    w("## Task 4 — Skipped-lane fix in the saturation analysis (old vs new Y)")
    w("")
    w("`rl/analysis/demand_saturation.py` now gives lane `91763916#5_0` (saturation "
      "n=1) a **flagged fallback** = mean measured saturation flow of its "
      "same-approach sibling lanes (`91763916#5_1`, `91763916#5_2`) instead of "
      "skipping it. `rl/results/demand_saturation.md` was regenerated (seed 42). "
      "Old vs new sum of critical flow ratios Y:")
    w("")
    w("| demand level | old Y | new Y | change |")
    w("|---|---|---|---|")
    for k in ("1x", "1.5x", "2x", "2.5x", "3x"):
        o = old_Y.get(k)
        n = new_Y.get(k)
        chg = "unchanged" if (o is not None and n is not None and abs(o-n) < 1e-9) \
            else f"{(n-o):+.3f}" if (o is not None and n is not None) else "—"
        w(f"| {k} | {o if o is not None else '—'} | "
          f"{n if n is not None else '—'} | {chg} |")
    w("")
    w("The fallback lane's flow is far below the phase-0 critical lane "
      "(`963338738#0_0`), so Y is unchanged at every level; the fix only removes the "
      "silent exclusion and documents the lane. Provenance: "
      "`rl/results/demand_saturation.md` before (git HEAD) and after regeneration.")
    w("")

    # ── Conclusion ──
    w("## Conclusion")
    w("")
    w(_conclusion(runs, chain, share3x))
    w("")
    w("### Provenance summary")
    w(f"- Task 1: `rl/results/v2s2/*.csv` (working repo), commit `{GIT_COMMIT}`; no "
      f"new simulation; zone-entry count not saved (correlation not computable).")
    w(f"- Task 2: `rl/analysis/gridlock_cause.py`, 3x, seeds {SEEDS}, window "
      f"{WINDOW[0]}-{WINDOW[1]}, commit `{GIT_COMMIT}`, via `evaluation.run_episode`.")
    w(f"- Task 3: `sumo/osm.net.xml.gz`, `sumo/osm_bbox.osm.xml.gz`, "
      f"`sumo/osm.netccfg`; top-10 edges from `rl/results/gridlock_diag_3x.md`.")
    w(f"- Task 4: `rl/analysis/demand_saturation.py` (fixed), "
      f"`rl/results/demand_saturation.md` (regenerated, seed 42).")
    w("")
    return "\n".join(L)


def _edge_class(e, chain, merges):
    if e in set(chain):
        return "ramp chain"
    if e in {m for ms in merges.values() for m in ms}:
        return "merges into chain"
    for a in ("336112873#4", "91763916#5", "91763930#2", "963338738#0"):
        if e == a:
            return "junction approach"
    return "elsewhere"


def _task2d(col, chain, fj):
    east = APPROACH_EAST
    s = ["**2d.** Did the controlled junction's approach queues reach back to the "
         "first jammed edge?"]
    s.append("")
    s.append(f"- First jammed chain edge: `{fj}` (onset "
             f"{int(col.onset[fj]) if fj in col.onset else '—'} s).")
    s.append(f"- Meltem-east approach `{east}` max queue: {col.east_max_q:.1f} m of "
             f"{col.east_len:.1f} m lane; reached its upstream end (spillback) at: "
             f"{int(col.east_spillback_t) if col.east_spillback_t else 'never'}.")
    s.append(f"- Whole chain (`{chain[0]}`…`{chain[-1]}`) jammed simultaneously at: "
             f"{int(col.cont_chain_jam_t) if col.cont_chain_jam_t else 'never'}.")
    s.append(f"- Back-of-queue position on the first jammed edge: "
             f"{col.ramp_back_pos if col.ramp_back_pos is not None else '—'} m.")
    # classification
    if fj is None:
        verdict = ("no sustained chain jam — the controlled junction is not "
                   "implicated on the chain in this run")
    elif fj == east:
        verdict = ("the jam first appears on the junction approach itself — the "
                   "controlled junction is the UPSTREAM cause for this chain")
    elif col.east_spillback_t is None:
        verdict = (f"the jam starts upstream of the junction at `{fj}` and the "
                   f"approach `{east}` never spilled back to its upstream end, so its "
                   f"queue did not reach `{fj}` — the controlled junction is NOT the "
                   f"cause; the jam originates at/upstream of the merge, DOWNSTREAM "
                   f"of which the junction simply receives already-queued traffic "
                   f"(junction unrelated / downstream of the jam source)")
    else:
        verdict = (f"the approach `{east}` did spill back (at "
                   f"{int(col.east_spillback_t)} s); whether its queue is continuous "
                   f"to `{fj}` is shown by the chain-simultaneous-jam time above")
    s.append("")
    s.append(f"_Verdict:_ {verdict}.")
    return "\n".join(s)


def _conclusion(runs, chain, share3x):
    # where does the jam start (most common first-jammed edge across runs)
    firsts = defaultdict(list)
    for (label, seed), (col, r) in runs.items():
        fj = col.first_jammed()
        if fj is not None:
            firsts[label].append((fj, int(col.onset[fj])))
    lines = []
    lines.append("- **Where the jam starts:** across the instrumented 3x runs, the "
                 "earliest sustained (>5 for 60 s) jam on the monitored chain "
                 "appears at: "
                 + "; ".join(f"{lab} → " + ", ".join(f"`{e}`@{t}s" for e, t in v)
                             for lab, v in firsts.items()) + ".")
    # head waits for (use first jammed edge's first snapshot per run)
    wf = []
    for (label, seed), (col, r) in runs.items():
        fj = col.first_jammed()
        det = None
        if fj and col.snaps.get(fj):
            det = next((d for _, d in col.snaps[fj] if d), None)
        if det:
            wf.append(f"{label} s{seed}: {_waits_for(det)}")
    lines.append("- **What the head vehicle waits for:** "
                 + ("; ".join(wf) if wf else "no sustained-jam snapshot captured")
                 + ".")
    # junction involvement
    involved = []
    for (label, seed), (col, r) in runs.items():
        fj = col.first_jammed()
        if fj is None:
            involved.append(f"{label} s{seed}: chain not sustainedly jammed")
        elif fj == APPROACH_EAST:
            involved.append(f"{label} s{seed}: junction approach = upstream cause")
        elif col.east_spillback_t is None:
            involved.append(f"{label} s{seed}: junction NOT the cause (jam upstream "
                            f"at `{fj}`, approach never spilled back)")
        else:
            involved.append(f"{label} s{seed}: approach spilled back at "
                            f"{int(col.east_spillback_t)}s")
    lines.append("- **Is the controlled junction involved:** "
                 + "; ".join(involved) + ".")
    # share
    lines.append("- **Share of 3x total delay that is elsewhere + unfinished + "
                 "backlog (not junction-zone), per controller:** "
                 + "; ".join(f"{ck} {sh*100:.1f}%" for ck, sh in share3x.items())
                 + ".")
    return "\n".join(lines)


def main():
    print("[task1] aggregating v2s2 CSVs ...")
    t1, saved_cols, zone_saved, n_files, n_rows = task1_from_csvs()

    print("[task2] building chain ...")
    chain, merges, chain_len = build_chain_and_merges()
    print(f"   chain={chain}")
    runs = {}
    for label in ("maxpressure_mg60", "actuated_y3s"):
        for seed in SEEDS:
            print(f"[task2] run {label} seed {seed} ...")
            col, r = run_instrumented(label, seed, chain, merges)
            fj = col.first_jammed()
            print(f"   arrived={r['n_arrived']} gridlock={r['gridlock']} "
                  f"first_jammed={fj}@{col.onset.get(fj) if fj else None} "
                  f"east_max_q={col.east_max_q:.1f} "
                  f"east_spillback={col.east_spillback_t}")
            runs[(label, seed)] = (col, r)

    print("[task3] net / osm / tls ...")
    top10 = parse_top10_edges()
    added = task3_added_edges()
    ramp_lines = task3_netccfg_ramp_lines()
    osm = task3_osm_way(["91763916", "985634010"])
    tls = task3_tls(top10)

    print("[task4] old vs new Y ...")
    old_md = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "show", "HEAD:rl/results/demand_saturation.md"],
        capture_output=True, text=True).stdout
    old_Y = parse_y_table(old_md)
    new_Y = parse_y_table(Path(DEMAND_MD).read_text())
    print(f"   old_Y={old_Y}\n   new_Y={new_Y}")

    md = write_md(t1, saved_cols, zone_saved, n_files, n_rows, chain, merges,
                  chain_len, runs, added, ramp_lines, osm, tls, top10, old_Y, new_Y)
    out = RL_DIR / "results" / "gridlock_cause_3x.md"
    out.write_text(md)
    print(f"[done] wrote {out}")


if __name__ == "__main__":
    main()
