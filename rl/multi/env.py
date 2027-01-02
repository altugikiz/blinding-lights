"""env.py - traffic-signal environment for any number of junctions (EXPLORATORY, PROVISIONAL).

Everything about a network comes from its folder (config.json, plans.json, demand_base.json,
net.net.xml.gz); the code contains no junction names and no fixed junction count.

Time: every DT seconds each junction gets a mask and an action (a phase). A junction in yellow,
all-red or minimum green can only keep its phase, so all junctions decide on one common clock.

Graph view for a GNN: `obs` has one row per junction and phase, `mask` marks the allowed phases,
`adj` lists the neighbouring junctions with their road distance. Shapes depend only on the largest
number of phases, never on the number of junctions.

Rules that every controller gets (same as the single-junction study): min / max green of the plan,
yellow + all-red between phases, trams served by a fixed rule (tram phase as soon as it is allowed
while a tram is within 100 m), optional max-red rule.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import libsumo
import numpy as np
import sumolib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demand as D  # noqa: E402

DT = 5                    # s between decisions
ZONE_M = 200.0            # car zone upstream of the stop line, as in the single-junction study
TRAM_M = 100.0            # tram detection distance, as in the single-junction study
CAR_M = 7.5               # jam spacing
REWARD_SCALE = 10.0
F = ["queue", "cars", "upstream_cars", "out_occupancy", "is_current", "elapsed", "red_time",
     "is_tram_phase", "tram_near"]


class Network:
    """Static description: movements, phases, detectors, neighbours."""

    def __init__(self, folder, demand="demand_base.json"):
        self.dir = Path(folder).resolve()
        load = lambda n: json.loads((self.dir / n).read_text(encoding="utf-8"))  # noqa: E731
        self.cfg, self.plans, self.base = load("config.json"), load("plans.json"), \
            load(demand)
        self.file = str(self.dir / "net.net.xml.gz")
        net = self.net = sumolib.net.readNet(self.file)
        self.ids = [j["id"] for j in self.cfg["junctions"]]
        self.yellow, self.allred = self.plans["yellow_s"], self.plans["all_red_s"]
        self.links, self.phases, self.names = {}, {}, {}
        for j in self.ids:
            self.links[j] = self._links(j)
            self._phases(j)
        self.K = max(len(p) for p in self.phases.values())
        self.det, self.zone = {}, {}
        for j in self.ids:
            self._zones(j)
        self.adj = self._neighbours()
        # border edge -> junction that the cars waiting outside (not yet inserted) belong to
        self.border = {}
        for j in self.ids:
            for e in self.zone[j]["edges"]:
                if not net.getEdge(e).getIncoming():
                    self.border[e] = j

    def _links(self, j):
        out = {}
        for a, b, k in self.net.getTLS(j).getConnections():
            c = [c for c in a.getOutgoing() if c.getToLane() == b][0]
            s = a.getShape()
            (x0, y0), (x1, y1) = s[-2], s[-1]
            h = math.degrees(math.atan2(x1 - x0, y1 - y0)) % 360          # heading at the stop line
            side = "SWNE"[int(((h + 45) % 360) // 90)]                    # side it comes from
            tram = a.allows("tram") and not a.allows("passenger")
            out[k] = {"from": a, "to": b, "side": side, "turn": c.getDirection().lower(),
                      "tram": tram}
        return [out[k] for k in range(len(out))]

    def _phases(self, j):
        ph = []
        for name, p in self.plans["junctions"][j]["phases"].items():
            g = set()
            for m in p["green"]:
                if m == "T":
                    g |= {k for k, x in enumerate(self.links[j]) if x["tram"]}
                else:
                    side, turns = m.split(":")
                    hit = {k for k, x in enumerate(self.links[j])
                           if not x["tram"] and x["side"] == side and x["turn"] in turns}
                    if not hit:
                        raise ValueError(f"{j} {name}: movement {m} matches no link")
                    g |= hit
            ph.append({"name": name, "green": frozenset(g), "min": p["min"], "max": p["max"],
                       "tram": bool(p.get("tram"))})
        self.phases[j] = ph
        used = set().union(*(p["green"] for p in ph))
        never = [k for k in range(len(self.links[j])) if k not in used]
        if never:
            raise ValueError(f"{j}: links {never} are never green")

    def _zones(self, j):
        """Lane detectors on the last ZONE_M of every car approach, following the road upstream."""
        det, edges, up = {}, [], defaultdict(list)
        stop = {x["from"].getEdge().getID(): x["side"] for x in self.links[j] if not x["tram"]}
        signal = {self.net.getNode(q).getID() for q in self.ids}
        for e0, side in stop.items():
            todo, seen = [(e0, ZONE_M)], set()
            while todo:
                e, left = todo.pop()
                if e in seen or left <= 0:
                    continue
                seen.add(e)
                edge = self.net.getEdge(e)
                edges.append(e)
                for ln in edge.getLanes():
                    if ln.allows("passenger"):
                        start = max(0.0, ln.getLength() - left)
                        det[ln.getID()] = (f"{j}|{ln.getID()}", start)
                        up[side].append(ln.getID())
                if edge.getFromNode().getID() in signal:
                    continue
                for p in edge.getIncoming():
                    if p.allows("passenger") and p.getType() == edge.getType():
                        todo.append((p.getID(), left - edge.getLength()))
        self.zone[j] = {"lanes": det, "edges": sorted(set(edges)), "side": dict(up)}
        # per phase: stop-line lanes, upstream lanes of the served approaches, exit lanes
        for p in self.phases[j]:
            ln = [self.links[j][k] for k in p["green"]]
            cars = [x for x in ln if not x["tram"]]
            # lanes that lead to the stop lines of the phase, inside the zone. The last piece of a
            # road can be a few metres long, so the stop-line lane alone may not hold the queue.
            todo, seen = [x["from"] for x in cars], set()
            while todo:
                q = todo.pop()
                if q.getID() not in seen and q.getID() in det:
                    seen.add(q.getID())
                    todo += q.getIncoming()
            p["stop_lanes"] = sorted(seen)
            sides = sorted({x["side"] for x in cars})
            p["zone_lanes"] = sorted({q for s in sides for q in up[s]})
            p["exit_lanes"] = sorted({x["to"].getID() for x in cars})
        self.zone[j]["tram_lanes"] = sorted({x["from"].getID() for x in self.links[j] if x["tram"]})

    def _neighbours(self):
        """Directed pairs (i, k, metres): junction k is reached from i without another signal."""
        out = []
        for i, a in enumerate(self.ids):
            best, todo = {}, []
            for x in self.links[a]:
                if not x["tram"]:
                    todo.append((x["to"].getEdge(), 0.0))
            seen = {}
            while todo:
                todo.sort(key=lambda q: -q[1])
                e, d = todo.pop()
                if e.getID() in seen:
                    continue
                seen[e.getID()] = d
                d += e.getLength()
                n = e.getToNode().getID()
                if n in self.ids:
                    if n != a:
                        best[n] = min(best.get(n, 1e9), d)
                    continue
                todo += [(q, d) for q in e.getOutgoing() if q.allows("passenger")]
            out += [(i, self.ids.index(b), round(d)) for b, d in best.items()]
        return out

    def additional(self, path):
        root = ET.Element("additional")
        for j in self.ids:
            for ln, (name, start) in self.zone[j]["lanes"].items():
                ET.SubElement(root, "laneAreaDetector", id=name, lane=ln, pos=f"{start:.2f}",
                              endPos="-0.1", friendlyPos="true", period="100000", file="NUL")
        ET.ElementTree(root).write(path)


class Signal:
    """Phase state of one junction. Writes only states that are built from the plan."""

    def __init__(self, nw, j):
        self.nw, self.j, self.ph = nw, j, nw.phases[j]
        self.n = len(nw.links[j])
        self.cur, self.next, self.since, self.left = 0, None, 0, 0
        self.red = [0] * len(self.ph)             # s since a phase was last green
        self.write(self.ph[0]["green"])

    def write(self, green, yellow=()):
        s = "".join("G" if k in green else "y" if k in yellow else "r" for k in range(self.n))
        libsumo.trafficlight.setRedYellowGreenState(self.j, s)
        self.state = s

    def request(self, a):
        if a == self.cur or self.next is not None:
            return
        g, h = self.ph[self.cur]["green"], self.ph[a]["green"]
        self.next, self.left = a, self.nw.yellow + self.nw.allred
        self.write(g & h, yellow=g - h)

    def tick(self):
        """One second has passed."""
        for k in range(len(self.ph)):
            self.red[k] += 1
        if self.next is None:
            self.since += 1
            self.red[self.cur] = 0
            return
        self.left -= 1
        if self.left == self.nw.allred:
            self.write(self.ph[self.cur]["green"] & self.ph[self.next]["green"])
        elif self.left == 0:
            self.cur, self.next, self.since = self.next, None, 0
            self.write(self.ph[self.cur]["green"])


class Env:
    def __init__(self, folder, tram_rule=True, max_red=True, demand="demand_base.json"):
        self.nw = Network(folder, demand)
        self.tram_rule, self.max_red = tram_rule, max_red
        self.J, self.K, self.F = len(self.nw.ids), self.nw.K, len(F)
        self.tmp = Path(tempfile.mkdtemp(prefix="multi_"))
        self.nw.additional(self.tmp / "det.add.xml")
        self.adj = self.nw.adj
        self.red_limit = {}
        trans = self.nw.yellow + self.nw.allred
        for j in self.nw.ids:
            car = [p for p in self.nw.phases[j] if not p["tram"]]
            self.red_limit[j] = [sum(q["max"] + trans for q in car if q is not p)
                                 if not p["tram"] else 10**9 for p in self.nw.phases[j]]
        self.open = False

    # -- episode --
    def reset(self, level=1.0, seed=0, begin="08:00", hour=3600, metrics=False):
        self.close_sim()
        h, m = begin.split(":")
        rou = self.tmp / "e.rou.xml"
        D.write_routes(rou, self.nw.cfg, self.nw.base, level, seed, int(h) * 3600 + int(m) * 60,
                       hour)
        cmd = ["sumo", "-n", self.nw.file, "-r", str(rou), "-a", str(self.tmp / "det.add.xml"),
               "--max-depart-delay", "-1", "--time-to-teleport", "-1", "--seed", str(seed),
               "--no-step-log", "--no-warnings", "--collision.check-junctions", "true",
               "--collision.action", "warn", "--waiting-time-memory", "1000"]
        self.trip = None
        if metrics:
            self.trip = self.tmp / "trip.xml"
            cmd += ["--tripinfo-output", str(self.trip), "--tripinfo-output.write-unfinished",
                    "true", "--tripinfo-output.write-undeparted", "true"]
        libsumo.start(cmd)
        self.open, self.t, self.hour = True, 0, hour
        self.sig = [Signal(self.nw, j) for j in self.nw.ids]
        self.crashed = set()                                # (collider, victim, at a signal?)
        self._read()
        return self.obs, self.mask

    def step(self, action):
        """action: one phase index per junction -> obs, reward per junction, done, mask."""
        for s, a, m in zip(self.sig, action, self.mask):
            if not m[int(a)]:
                raise ValueError(f"{s.j}: phase {a} is not allowed at t={self.t}")
            s.request(int(a))
        r = np.zeros(self.J, np.float32)
        for _ in range(DT):
            libsumo.simulationStep()
            self.t += 1
            if libsumo.simulation.getCollidingVehiclesNumber():
                for c in libsumo.simulation.getCollisions():
                    signal = c.lane[1:].rsplit("_", 2)[0] in self.nw.ids
                    self.crashed.add((c.collider, c.victim, signal))
            for s in self.sig:
                s.tick()
        self._read()
        r -= self.pressure / REWARD_SCALE
        return self.obs, r, self.t >= self.hour, self.mask

    def _read(self):
        la, nw = libsumo.lanearea, self.nw
        obs = np.zeros((self.J, self.K, self.F), np.float32)
        mask = np.zeros((self.J, self.K), bool)
        self.pressure = np.zeros(self.J, np.float32)
        self.tram = [self._tram(j) for j in nw.ids]
        for e, j in nw.border.items():
            self.pressure[nw.ids.index(j)] += len(libsumo.edge.getPendingVehicles(e))
        for i, j in enumerate(nw.ids):
            z, s = nw.zone[j]["lanes"], self.sig[i]
            n = {ln: la.getLastStepVehicleNumber(d) for ln, (d, _) in z.items()}
            q = {ln: la.getLastStepHaltingNumber(d) for ln, (d, _) in z.items()}
            self.pressure[i] += sum(n.values()) + self.tram[i]
            for k, p in enumerate(s.ph):
                out = [libsumo.lane.getLastStepVehicleNumber(x) * CAR_M / libsumo.lane.getLength(x)
                       for x in p["exit_lanes"]]                      # share of the jam capacity
                obs[i, k] = (sum(q[x] for x in p["stop_lanes"]) / 10,
                             sum(n[x] for x in p["stop_lanes"]) / 10,
                             sum(n[x] for x in p["zone_lanes"]) / 30,
                             min(1.0, max(out, default=0.0)),
                             s.cur == k and s.next is None, s.since / 60 if s.cur == k else 0,
                             min(s.red[k], 300) / 100, p["tram"], p["tram"] and self.tram[i] > 0)
            mask[i, :len(s.ph)] = self._mask(i)
        self.obs, self.mask = obs, mask

    def _tram(self, j):
        n = 0
        for ln in self.nw.zone[j]["tram_lanes"]:
            end = libsumo.lane.getLength(ln)
            for v in libsumo.lane.getLastStepVehicleIDs(ln):
                if end - libsumo.vehicle.getLanePosition(v) <= TRAM_M:
                    n += 1
        return n

    def _mask(self, i):
        s = self.sig[i]
        m = np.zeros(len(s.ph), bool)
        if s.next is not None or s.since < s.ph[s.cur]["min"]:
            m[s.cur] = True
            return m
        tram = [k for k, p in enumerate(s.ph) if p["tram"]]
        if self.tram_rule and tram and self.tram[i] \
                and not (s.cur in tram and s.since + DT > s.ph[s.cur]["max"]):
            m[tram] = True
            return m
        m[:] = [not p["tram"] or (self.tram[i] > 0 and not self.tram_rule) for p in s.ph]
        if s.since + DT > s.ph[s.cur]["max"]:             # would pass the maximum before the next step
            m[s.cur] = False
        if self.max_red:
            late = [k for k in np.flatnonzero(m) if k != s.cur
                    and s.red[k] >= self.red_limit[s.j][k]]
            if late:
                m[:] = False
                m[max(late, key=lambda k: s.red[k])] = True
        return m

    def result(self):
        """Delays in s per vehicle over ALL scheduled vehicles (time loss + waiting to enter)."""
        unfinished = libsumo.simulation.getMinExpectedNumber()
        self.close_sim()
        d = {"car": [], "tram": []}
        for t in ET.parse(self.trip).getroot().findall("tripinfo"):
            d["tram" if t.get("id").startswith("T_") else "car"].append(
                max(0.0, float(t.get("timeLoss"))) + max(0.0, float(t.get("departDelay"))))
        return {"car_delay": float(np.mean(d["car"])),
                "tram_delay": float(np.mean(d["tram"])) if d["tram"] else math.nan,
                "cars": len(d["car"]), "trams": len(d["tram"]), "unfinished": unfinished,
                "collisions": len(self.crashed),                         # pairs of vehicles
                "collisions_signal": sum(x[2] for x in self.crashed)}    # inside a signal junction

    def close_sim(self):
        if self.open:
            libsumo.close()
            self.open = False

    def close(self):
        self.close_sim()
        shutil.rmtree(self.tmp, ignore_errors=True)
