"""
diag_core.py — diagnostic episode runner for the Phase B failure diagnosis (read-only w.r.t. the
study: imports the study modules unchanged; never writes models, results or demand files of the
study except demand/tram files it generates into its own scratch directory).

One episode = the study's RPEpisode core (same SUMO command, DetectorInterface, Scheduler,
Collector and metrics). A subclass only adds per-second READ-ONLY recording after each step
(traci getters only; no state is written), so the simulated dynamics are identical.

Controllers:
  * "rl:<model.zip>"   greedy masked DQN exactly as the health check (exact mask passed)
  * any rp_controllers spec ("replica:3:20", "mp:headlink", "fixed", "rl_random")
  * scripted policies (D6): "s:hold_max_cycle", "s:switch_every", "s:never_pt",
    "s:random_switch"

Seeds: refuses the evaluation block 10001-10020.
"""
from __future__ import annotations

import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
sys.path.insert(0, str(STUDY))
import numpy as np                                     # noqa: E402
import traci                                           # noqa: E402

import rp_config as C                                  # noqa: E402
import rp_demand                                       # noqa: E402
from rp_episode import RPEpisode, APPROACH_EDGE        # noqa: E402

EVAL_SEEDS = set(range(10001, 10021))
SCRATCH = Path(os.environ.get("RP_DIAG_SCRATCH", "/tmp/rp_diag"))


# ── scripted policies (D6) ──────────────────────────────────────────────────────
def _next(i):
    return C.SEQ[(C.SEQ.index(i) + 1) % 4]


class Scripted:
    """Scripted policies used only to show which behaviours gridlock.
    PT handling: 'detect' = take PT whenever valid (as fixed-time), 'force' = only when the 60 s
    force leaves PT as the only valid action. Leaving PT: back to the interrupted phase."""
    loop_distances = ()

    def __init__(self, kind: str, seed: int = 0):
        self.kind = kind
        self.rng = np.random.default_rng(seed)
        self.pt_rule = "force" if kind == "never_pt" else "detect"

    def reset(self):
        pass

    def decide(self, mask, state, det):
        valid = np.flatnonzero(mask > 0.5)
        if len(valid) == 1:
            return int(valid[0])
        cur = state["cur"]
        if cur == C.PT:
            if self.kind == "switch_every" or not mask[C.PT]:
                i = state["interrupted"]
                return i if mask[i] else int(valid[0])
            return C.PT
        if self.pt_rule == "detect" and mask[C.PT]:
            return C.PT
        if self.kind in ("hold_max_cycle", "never_pt"):
            return cur if mask[cur] else _next(cur)
        if self.kind.startswith("skip_"):
            # hold to max, cycle P1->P4 but never serve the listed phases (starvation probes),
            # e.g. "skip_P3", "skip_P3P4"
            skip = {C.PHASES.index(p) for p in ("P1", "P2", "P3", "P4") if p in self.kind}
            if mask[cur] and cur not in skip:
                return cur
            i = cur
            for _ in range(4):
                i = _next(i)
                if i not in skip and mask[i]:
                    return i
            return int(valid[0])
        if self.kind == "switch_every":
            return _next(cur)
        if self.kind == "random_switch":
            cand = [i for i in range(4) if i != cur and mask[i]]
            return int(self.rng.choice(cand))
        raise ValueError(self.kind)


class RLGreedy:
    """Health-check inference: q-values, raw argmax, exact-mask greedy action."""
    loop_distances = ()

    def __init__(self, path):
        import torch as th
        th.set_num_threads(1)
        from rp_masked_dqn import RPMaskedDQN, mask_from_obs
        self.th, self.mask_from_obs = th, mask_from_obs
        self.model = RPMaskedDQN.load(str(path), device="cpu")
        self.last = None

    def reset(self):
        pass

    def decide(self, mask, state, det):
        th = self.th
        obs = det.rl_observation(state["cur"], state["elapsed"])
        with th.no_grad():
            q = self.model.q_net(th.tensor(obs[None], dtype=th.float32))[0].numpy()
        om = self.mask_from_obs(th.tensor(obs[None], dtype=th.float32))[0].numpy()
        act, _ = self.model.predict(obs, deterministic=True, action_mask=mask)
        self.last = {"obs": obs, "q": q, "raw": int(q.argmax()), "obs_mask": om, "act": int(act)}
        return int(act)


def build(spec: str, seed: int = 0):
    if spec.startswith("rl:"):
        return RLGreedy(spec[3:])
    if spec.startswith("s:"):
        return Scripted(spec[2:], seed)
    from rp_controllers import build as b
    return b(spec, seed=seed)


# ── recording episode ───────────────────────────────────────────────────────────
class TraceEpisode(RPEpisode):
    """RPEpisode + per-second read-only recording."""

    def __init__(self, *a, trace: bool = False, reward_every_s: bool = False, **k):
        super().__init__(*a, **k)
        self.trace, self.reward_every_s = trace, reward_every_s
        self.sec = []
        self.arrived_cars = 0

    def start(self):
        super().start()
        self.internal = [l for l in traci.lane.getIDList() if l.startswith(":" + C.TLS)]
        dem = ET.parse(self.demand_file).getroot()
        self.route_app = {}
        for v in dem.findall("vehicle"):
            r = v.find("route")
            edges = r.get("edges").split() if r is not None else []
            self.route_app[v.get("id")] = next((a for a, e in APPROACH_EDGE.items() if e in edges), "none")

    def _record(self):
        t = self.t
        arr = [v for v in traci.simulation.getArrivedIDList() if not v.startswith("tram")]
        self.arrived_cars += len(arr)
        if not self.trace:
            return
        s = self.sched
        row = {"t": t, "mode": s.mode, "cur": C.PHASES[s.cur], "elapsed": s.elapsed,
               "tls": traci.trafficlight.getRedYellowGreenState(C.TLS),
               "arrived_cum": self.arrived_cars}
        pend = [v for v in traci.simulation.getPendingVehicles() if not v.startswith("tram")]
        row["backlog"] = len(pend)
        for a in APPROACH_EDGE:
            row[f"backlog_{a}"] = sum(1 for v in pend if self.route_app.get(v) == a)
            edges = self.col.app_edges[a]
            row[f"n_{a}"] = sum(traci.edge.getLastStepVehicleNumber(e) for e in edges)
            row[f"halt_{a}"] = sum(traci.edge.getLastStepHaltingNumber(e) for e in edges)
            row[f"cap_{a}"] = round(sum(traci.lane.getLength(f"{e}_{i}") / 7.5
                                        for e in edges
                                        for i in range(traci.edge.getLaneNumber(e))), 1)
        ni = hi = 0
        for l in self.internal:
            ni += traci.lane.getLastStepVehicleNumber(l)
            hi += traci.lane.getLastStepHaltingNumber(l)
        row["n_internal"], row["halt_internal"] = ni, hi
        row["n_net"] = traci.vehicle.getIDCount()
        row["tram_wait_max"] = self.det.tram_max_wait()
        if self.reward_every_s:
            zf = self.det.zf
            row["r_in"] = zf._incoming_zone_count(C.ZONE_M)
            row["r_out"] = zf._outgoing_zone_count(C.ZONE_M)
            row["r_ntram"] = zf.tram_zone_count(C.ZONE_M)
        self.sec.append(row)

    def advance(self) -> bool:
        # identical loop to RPEpisode.advance plus _record() (read-only) after col.step
        while self.t < C.SIM_SECONDS:
            traci.simulationStep()
            self.t = float(traci.simulation.getTime())
            self.det.tick(self.t)
            self.col.step(self.t)
            self._record()
            due = self.sched.tick(self.t)
            if due and self.t < C.SIM_SECONDS:
                return True
        self.done = True
        return False

    def junction_snapshot(self):
        """Stopped vehicles in the junction box and at the approach heads (read-only)."""
        out = []
        for l in self.internal:
            for v in traci.lane.getLastStepVehicleIDs(l):
                ld = traci.vehicle.getLeader(v, 50.0)
                out.append({"t": self.t, "where": "internal", "lane": l, "veh": v,
                            "speed": round(traci.vehicle.getSpeed(v), 2),
                            "wait": traci.vehicle.getWaitingTime(v),
                            "leader": ld[0] if ld else "", "gap": round(ld[1], 1) if ld else ""})
        for lane in self.det.lane_len:
            ids = traci.lane.getLastStepVehicleIDs(lane)
            if not ids:
                continue
            v = ids[-1]                       # vehicle closest to the stop line
            nxt = traci.vehicle.getNextLinks(v)
            ld = traci.vehicle.getLeader(v, 80.0)
            out.append({"t": self.t, "where": "head", "lane": lane, "veh": v,
                        "speed": round(traci.vehicle.getSpeed(v), 2),
                        "wait": traci.vehicle.getWaitingTime(v),
                        "next_lane": nxt[0][0] if nxt else "",
                        "next_via": nxt[0][4] if nxt and len(nxt[0]) > 4 else "",
                        "next_open": int(nxt[0][1]) if nxt else "",
                        "dist_stop": round(self.det.lane_len[lane] - traci.vehicle.getLanePosition(v), 1),
                        "leader": ld[0] if ld else "", "gap": round(ld[1], 1) if ld else ""})
        return out


def run(ctrl_spec: str, demand: str, tram: str, sumo_seed: int, *, trace=False,
        reward_every_s=False, snapshot_at=(), ctrl_seed=0, scenario="main"):
    if sumo_seed in EVAL_SEEDS:
        raise RuntimeError("evaluation seed refused")
    ctrl = build(ctrl_spec, ctrl_seed)
    ctrl.reset()
    ep = TraceEpisode(scenario, [demand, tram], sumo_seed=sumo_seed, demand_file=demand,
                      loop_distances=ctrl.loop_distances,
                      trace=trace, reward_every_s=reward_every_s)
    ep.start()
    decisions, snaps = [], []
    snap_left = sorted(snapshot_at)
    zf = None
    while ep.advance():
        while snap_left and ep.t >= snap_left[0]:
            snaps += ep.junction_snapshot()
            snap_left.pop(0)
        m = ep.sched.mask()
        st = ep.sched.state()
        rin = rout = rnt = None
        if trace:
            zf = ep.det.zf
            rin, rout, rnt = (zf._incoming_zone_count(C.ZONE_M), zf._outgoing_zone_count(C.ZONE_M),
                              zf.tram_zone_count(C.ZONE_M))
        a = int(ctrl.decide(m, st, ep.det))
        d = {"t": ep.t, "cur": st["cur"], "elapsed": st["elapsed"],
             "mask": "".join(str(int(x)) for x in m), "forced": int(ep.sched.forced_now),
             "act": a, "hold": int(a == st["cur"]), "r_in": rin, "r_out": rout, "r_ntram": rnt}
        if isinstance(ctrl, RLGreedy):
            L = ctrl.last
            d.update(raw=L["raw"], raw_valid_exact=int(m[L["raw"]] > 0.5),
                     raw_valid_obs=int(L["obs_mask"][L["raw"]] > 0.5),
                     obs_mask="".join(str(int(x)) for x in L["obs_mask"]),
                     **{f"q{i}": float(L["q"][i]) for i in range(5)},
                     **{f"o{i}": float(L["obs"][i]) for i in range(C.OBS_DIM)})
        decisions.append(d)
        ep.sched.apply(a, ep.t)
    row = ep.finish()
    return row, decisions, ep.sec, snaps, ep.sched.greens


# ── file helpers ────────────────────────────────────────────────────────────────
def eval_files(density: str, seed: int, window: str = "0809"):
    if seed in EVAL_SEEDS:
        raise RuntimeError("evaluation seed refused")
    return rp_demand.demand_file("main", density, seed), str(C.TRAM_FILES[window])


def train_files(level: float, demand_seed: int, window_start: str):
    """Re-create a training episode's demand and tram files (into SCRATCH) exactly as
    RPEnv._episode_files does (same generator; same make_tram_routes call with HH:MM)."""
    import subprocess
    from datetime import datetime, timedelta
    from rp_env import _net_edges
    SCRATCH.mkdir(parents=True, exist_ok=True)
    dem = rp_demand.main_file(level, demand_seed, out_dir=SCRATCH)
    start = datetime.strptime(window_start, "%H:%M")
    out = SCRATCH / f"tram_{start.strftime('%H%M')}.rou.xml"
    if not out.exists():
        cmd = [sys.executable, str(C.RL / "make_tram_routes.py"), "--sim-start", start.strftime("%H:%M"),
               "--sim-end", (start + timedelta(hours=1)).strftime("%H:%M"), "--out-file", str(out),
               "--provisional"]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            raise RuntimeError(r.stderr)
        tree = ET.parse(out)
        for rt in tree.getroot().findall("route"):
            rt.set("edges", " ".join(e for e in rt.get("edges").split() if e in _net_edges()))
        tree.write(out)
    return dem, str(out)
