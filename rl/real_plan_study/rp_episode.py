"""
rp_episode.py — one SUMO episode of the real-plan study: the core shared by evaluation runs
(rp_run.py) and the RL training environment (rp_env.py), so both execute identical code.

Per simulated second: simulationStep -> DetectorInterface.tick -> metrics/safety collector ->
Scheduler.tick (which reports whether a decision is due).

Metrics (PREREGISTRATION §8): car E3 and tram delay (JunctionControlDelayTracker with
JCD_FREE_SPD, as the final configuration), gridlock Definition A (arrived cars from tripinfo <
0.9 x demand-file vehicle count), collisions (normal / internal lanes) and teleports under the
overlay, per-link signal checks every second (no two foes moving, no G->r without yellow, no
r->y), green durations vs min/max, 60 s force firings, PT starts, total delay with the
zone / elsewhere / unfinished / backlog decomposition (same arithmetic as
evaluation.run_episode), max queue and max red time per approach (descriptive).

design="v2" (PREREGISTRATION Amendment 4): max-red state in the Scheduler (enforced iff
maxred_enforce, i.e. for the RL; shadow counts otherwise) and v2 detector features. The v1 output
row is unchanged; v2 rows append design / max-red / shadow / backlog fields.
"""
from __future__ import annotations

import csv
import itertools
import json
import os
import tempfile
import uuid
import xml.etree.ElementTree as ET

import traci

import rp_config as C
from rp_detectors import DetectorInterface
from rp_scheduler import Scheduler

APPROACH_EDGE = {"north": "336112873#4", "east": "91763916#5", "south": "91763930#2",
                 "west": "963338738#0"}


def _conflict_pairs():
    F = json.load(open(C.FOES_JSON))
    rows = list(csv.DictReader(open(C.LINK_TABLE)))
    frm = {int(r["link"]): r["from_lane"] for r in rows}
    app = {int(r["link"]): r["approach"] for r in rows}
    pairs = set()
    for a, b in itertools.combinations(range(21), 2):
        if frm[a] == frm[b]:
            continue
        if F["foes_request"][a][b] or F["foes_request"][b][a] or F["foes_traci"][a][b]:
            pairs.add((a, b))
    return pairs, app


CONFLICTS, LINK_APPROACH = _conflict_pairs()


class Collector:
    def __init__(self):
        from junction_control_delay import JunctionControlDelayTracker
        from eval_v2net_c import JCD_FREE_SPD
        from approach_defs import APPROACHES
        self.jcd = JunctionControlDelayTracker(traci, lane_free_spd=JCD_FREE_SPD)
        self.prev = None
        self.viol_conflict = []
        self.viol_g_to_r = 0
        self.viol_r_to_y = 0
        self.coll_normal = self.coll_internal = 0
        self.teleports = set()
        self.app_edges = {}
        for a, e in APPROACH_EDGE.items():
            ap = [x for x in APPROACHES.values() if x.edge == e][0]
            self.app_edges[a] = [e] + list(ap.zone_upstream.keys())
        self.app_links = {a: [k for k, v in LINK_APPROACH.items() if v == a] for a in APPROACH_EDGE}
        self.max_queue = {a: 0 for a in APPROACH_EDGE}
        self.red_run = {a: 0 for a in APPROACH_EDGE}
        self.max_red = {a: 0 for a in APPROACH_EDGE}

    def step(self, t: float):
        self.jcd.step(t)
        st = traci.trafficlight.getRedYellowGreenState(C.TLS)
        moving = [k for k, c in enumerate(st) if c in "GgyY"]
        for a, b in itertools.combinations(moving, 2):
            if (a, b) in CONFLICTS:
                self.viol_conflict.append((t, a, b))
        if self.prev is not None:
            for k in range(len(st)):
                if self.prev[k] in "Gg" and st[k] == "r":
                    self.viol_g_to_r += 1
                if self.prev[k] == "r" and st[k] in "yY":
                    self.viol_r_to_y += 1
        self.prev = st
        for c in traci.simulation.getCollisions():
            if getattr(c, "lane", "").startswith(":"):
                self.coll_internal += 1
            else:
                self.coll_normal += 1
        self.teleports.update(traci.simulation.getStartingTeleportIDList())
        for a in APPROACH_EDGE:
            q = sum(traci.edge.getLastStepHaltingNumber(e) for e in self.app_edges[a])
            self.max_queue[a] = max(self.max_queue[a], q)
            if any(st[k] in "Gg" for k in self.app_links[a]):
                self.red_run[a] = 0
            else:
                self.red_run[a] += 1
                self.max_red[a] = max(self.max_red[a], self.red_run[a])


class RPEpisode:
    def __init__(self, scenario: str, route_files: list, sumo_seed: int, loop_distances=(),
                 demand_file: str | None = None, keep_tripinfo: str | None = None,
                 collision_out: str | None = None, design: str = "v1",
                 maxred_enforce: bool = False, forced_green: str = "fixed"):
        assert design in C.DESIGNS, design
        assert forced_green in C.FORCED_GREENS, forced_green
        self.design, self.maxred_enforce = design, maxred_enforce
        self.forced_green = forced_green
        if forced_green == "actuated":
            # v3: the extension test reads the replica's point detector at d_det m
            _, d_det = C.replica_extension_params()
            if d_det not in tuple(loop_distances):
                loop_distances = tuple(loop_distances) + (d_det,)
        self.scenario = scenario
        self.plan = C.phase_plan(scenario)
        self.route_files = route_files
        self.sumo_seed = sumo_seed
        self.loop_distances = loop_distances
        self.demand_file = demand_file or route_files[0]
        self.trip = keep_tripinfo or os.path.join(tempfile.gettempdir(), f"rp_trip_{uuid.uuid4().hex}.xml")
        self._own_trip = keep_tripinfo is None
        self.collision_out = collision_out
        self.label = f"rp_{uuid.uuid4().hex[:10]}"
        self.t = 0.0
        self.done = False

    def start(self):
        cmd = C.sumo_cmd(self.route_files, self.sumo_seed, self.scenario, self.trip, self.collision_out)
        traci.start(cmd, label=self.label)
        traci.switch(self.label)
        self.det = DetectorInterface(self.plan, self.loop_distances, design=self.design)
        self.sched = Scheduler(self.plan, self.det, design=self.design,
                               maxred_enforce=self.maxred_enforce, forced_green=self.forced_green)
        self.sched.start()
        self.col = Collector()

    def advance(self) -> bool:
        """Step 1 s at a time until a decision is due (True) or the episode ends (False)."""
        while self.t < C.SIM_SECONDS:
            traci.simulationStep()
            self.t = float(traci.simulation.getTime())
            self.det.tick(self.t)
            self.col.step(self.t)
            due = self.sched.tick(self.t)
            if due and self.t < C.SIM_SECONDS:
                return True
        self.done = True
        return False

    def finish(self) -> dict:
        import evaluation as ev
        self.sched.finish(self.t)
        n_in_net = traci.vehicle.getIDCount()
        innet_tl = 0.0
        for v in traci.vehicle.getIDList():
            if "tram" in traci.vehicle.getTypeID(v).lower() or v.startswith("tram"):
                continue
            innet_tl += traci.vehicle.getTimeLoss(v)
        pending = list(traci.simulation.getPendingVehicles())
        t_end = self.t
        self.col.jcd.flush_active(self.t)
        summ = self.col.jcd.summary()
        zone_completed = sum(r["control_delay_s"] for r in self.col.jcd.results()
                             if not r.get("is_tram") and not r.get("incomplete"))
        traci.close()
        tr = ev.parse_tripinfo(self.trip)
        if self._own_trip:
            try:
                os.unlink(self.trip)
            except OSError:
                pass
        departs = {v.get("id"): float(v.get("depart")) for v in
                   ET.parse(self.demand_file).getroot().findall("vehicle")}
        n_sched = len(departs)
        backlog = sum(max(0.0, C.SIM_SECONDS - departs.get(v, C.SIM_SECONDS))
                      for v in pending if not v.startswith("tram"))
        greens = self.sched.greens
        nontrunc = [g for g in greens if not g.get("truncated")]
        min_viol = [g for g in nontrunc if g["dur"] < C.MIN_GREEN[g["phase"]]]
        max_viol = [g for g in greens if g["dur"] > C.MAX_GREEN[g["phase"]]]
        cars, trams = summ.get("cars", {}), summ.get("trams", {})
        r2 = lambda x: round(float(x), 3) if x is not None else ""
        col = self.col
        row = {
            "n_scheduled_cars": n_sched, "n_arrived_cars": tr["n_arrived_cars"],
            "arrived_frac": round(tr["n_arrived_cars"] / n_sched, 4) if n_sched else "",
            "gridlock": int(tr["n_arrived_cars"] < 0.9 * n_sched),
            "n_in_net_end": n_in_net, "n_pending_end": len(pending),
            "car_e3": r2(cars.get("mean")), "tram_delay": r2(trams.get("mean")),
            "tram_n": trams.get("n", 0), "n_arrived_trams": tr["n_arrived_trams"],
            "total_delay_s": round(tr["timeloss_sum_cars"] + innet_tl + backlog, 1),
            "delay_zone_completed": round(zone_completed, 1),
            "delay_elsewhere_completed": round(max(0.0, tr["timeloss_sum_cars"] - zone_completed), 1),
            "delay_unfinished": round(innet_tl, 1), "delay_backlog": round(backlog, 1),
            "coll_normal": col.coll_normal, "coll_internal": col.coll_internal,
            "teleports": len(col.teleports),
            "viol_conflict": len(col.viol_conflict), "viol_g_to_r": col.viol_g_to_r,
            "viol_r_to_y": col.viol_r_to_y,
            "min_green_viol": len(min_viol), "max_green_viol": len(max_viol),
            "truncated_greens": sum(1 for g in greens if g.get("truncated")),
            "n_greens": len(greens), "decisions": self.sched.decisions,
            "force_firings": self.sched.force_firings,
            "pt_starts": len(self.sched.pt_starts),
            "pt_starts_without_detection": sum(1 for _, d, f in self.sched.pt_starts if not d and not f),
            **{f"maxq_{a}": col.max_queue[a] for a in APPROACH_EDGE},
            **{f"maxred_{a}": col.max_red[a] for a in APPROACH_EDGE},
        }
        if self.design == "v2":
            s = self.sched
            row.update({
                "design": "v2", "maxred_enforced": int(s.maxred_enforce),
                "maxred_firings": s.maxred_firings,
                **{f"maxred_firings_{C.PHASES[i]}": s.maxred_by_phase[i] for i in range(4)},
                "maxred_shadow_points": s.shadow_points,
                "maxred_shadow_differs": s.shadow_differs,
                **{f"maxred_shadow_{C.PHASES[i]}": s.shadow_by_phase[i] for i in range(4)},
                "backlog_end": sum(1 for v in pending if not v.startswith("tram")),
                "t_end": t_end,
            })
            if self.forced_green == "actuated":
                row.update({"forced_green": "actuated", **self.sched.fx_summary()})
        return row
