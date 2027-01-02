"""scenarios.py - synthetic demand scenarios that meet published road volumes (PROVISIONAL).

    python rl/multi/scenarios.py sumo/multi/j5        # writes demand_<name>.json for each scenario

Published are only daily totals of three roads (sumo/data/traffic_volume_sources.json); turning
shares are unknown. So each scenario starts from another assumption about where the through traffic
goes; it is then scaled until the hourly volume of the three roads is met (multiplicative updating,
which keeps the starting pattern as far as possible). Local trips are not scaled. The scenarios show how much a result depends on the
unknown pattern. NOT measured counts.

Routes: the synthetic osmWebWizard trips (local traffic) plus the fastest route between every pair
of border roads. Level 1 = the published volume times the peak-hour share 0.091.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import sumolib

REPO = Path(__file__).resolve().parents[2]
MIN_COUNT = 4                 # smaller border-to-border flows are dropped, the rest is fitted again


def border_routes(net, spec):
    """Fastest route between all border roads, without routes that turn back on the same road."""
    edges = [e for e in net.getEdges() if e.allows("passenger")
             and not e.getID().lstrip("-").startswith("9000000")]
    arm = {e: a for a, v in spec["arms"].items() for e in v["in"] + v["out"]}
    src = [e for e in edges if not e.getIncoming() or e.getID() in spec["extra_in"]]
    dst = [e for e in edges if not e.getOutgoing() or e.getID() in spec["extra_out"]]
    missing = [e.getID() for e in src + dst if e.getID() not in arm]
    if missing:
        raise SystemExit(f"scenarios: border edges without an arm: {missing}")
    out = []
    for a in src:
        for b in dst:
            if arm[a.getID()] == arm[b.getID()]:
                continue
            path, _ = net.getFastestPath(a, b, vClass="passenger")
            if path is None:
                continue
            ids = [e.getID() for e in path]
            # a detour means that the turn does not exist; those cars would use other roads
            (x0, y0), (x1, y1) = a.getFromNode().getCoord()[:2], b.getToNode().getCoord()[:2]
            if sum(e.getLength() for e in path) > spec["max_detour"] * np.hypot(x1 - x0, y1 - y0):
                continue
            out.append((arm[a.getID()], arm[b.getID()], ids, a.getLaneNumber() * b.getLaneNumber()))
    # an arm can have a main road and service roads: keep the quickest route from each of them,
    # unless it is much slower than the best route of the pair
    best = {}
    for o, d, ids, _ in out:
        cost = sum(net.getEdge(e).getLength() / net.getEdge(e).getSpeed() for e in ids)
        cost += 20 * sum(net.getEdge(e).getToNode().getType() == "traffic_light" for e in ids)
        key = (o, d, ids[0])
        if key not in best or cost < best[key][0]:
            best[key] = (cost, ids)
    quick = {}
    for (o, d, _), (cost, _) in best.items():
        quick[o, d] = min(cost, quick.get((o, d), 1e9))
    # share of a route falls with its extra travel time (logit choice)
    part = {k: np.exp((quick[k[:2]] - v[0]) / spec["choice_scale_s"]) for k, v in best.items()
            if v[0] <= spec["max_slower"] * quick[k[:2]]}
    whole = Counter()
    for k, p in part.items():
        whole[k[:2]] += p
    return {k: (best[k][1], part[k] / whole[k[:2]]) for k in sorted(part)}


def fit(prior, rows, target, rounds=500):
    """Multiplicative updating: scale the routes through a section until its volume is right."""
    x = prior.copy()
    for _ in range(rounds):
        for a, t in zip(rows, target):
            now = float(a @ x)
            if now <= 0:
                raise SystemExit("scenarios: no route crosses a section")
            x *= (t / now) ** (a / a.max())
    return x


def build(folder):
    folder = Path(folder).resolve()
    spec = json.loads((folder / "scenarios.json").read_text(encoding="utf-8"))
    vol = json.loads((REPO / spec["volumes"]).read_text(encoding="utf-8"))
    day = {v["id"]: v["value"] for v in vol["volumes"]}
    share = vol["peak_hour_share"]["value"]
    base = json.loads((folder / "demand_base.json").read_text(encoding="utf-8"))
    net = sumolib.net.readNet(str(folder / "net.net.xml.gz"))
    junctions = [j["id"] for j in json.loads((folder / "config.json").read_text(
        encoding="utf-8"))["junctions"]]
    local = [(r["edges"].split(), r["count"]) for r in base["routes"]]
    od = border_routes(net, spec)
    for s in spec["sections"]:
        for e in [*s["edges"][0], *s["edges"][1]]:
            net.getEdge(e)                                      # raises if the edge is unknown

    def signals(ids):
        return {net.getEdge(a).getToNode().getID() for a in ids[:-1]} & set(junctions)

    for sc in spec["scenarios"]:
        routes = [ids for ids, _ in od.values()]
        weight = {a: v["weight"] for a, v in spec["arms"].items()}
        x0 = np.array([weight[o] * weight[d] * p for (o, d, _), (_, p) in od.items()], float)
        for k, ids in enumerate(routes):
            if signals(ids) & set(sc["focus"]):
                x0[k] *= sc["focus_factor"]

        def crosses(s, way, ids):
            return sum(w for e, w in s["edges"][way].items() if e in ids)
        # each section counts twice, once per direction, with half of the published volume
        both = [(s, way, day[s["volume"]] * share / 2) for s in spec["sections"] for way in (0, 1)]
        rows = [np.array([crosses(s, way, ids) for ids in routes], float) for s, way, _ in both]
        rest = [t - sum(n * crosses(s, way, ids) for ids, n in local)     # local trips stay
                for s, way, t in both]
        x0 *= sum(rest) / sum(float(r @ x0) for r in rows)      # roads without a published volume
        x = fit(x0, rows, rest)
        for _ in range(20):                                     # drop very small flows, fit again
            small = (x < MIN_COUNT) & (x > 0)
            if not small.any():
                break
            x0[small] = 0
            x = fit(x0, rows, rest)
        # whole vehicles: cumulative rounding keeps the total
        c = np.diff(np.round(np.concatenate([[0], np.cumsum(x)]))).astype(int)
        use = {" ".join(ids): n for ids, n in local}
        for ids, n in zip(routes, c):
            if n > 0:
                use[" ".join(ids)] = use.get(" ".join(ids), 0) + int(n)
        load = {j: sum(n for r, n in use.items() if j in signals(r.split())) for j in junctions}
        got = {s["volume"]: [round(sum(n * crosses(s, way, r.split()) for r, n in use.items()))
                             for way in (0, 1)] for s in spec["sections"]}
        flows = Counter()
        for (o, d, _), n in zip(od, c):
            flows[f"{o} > {d}"] += int(n)
        out = {"status": "PROVISIONAL", "scenario": sc["name"], "assumption": sc["assumption"],
               "source": "synthetic; fitted to " + spec["volumes"] + ", not counts",
               "verified": False, "peak_hour_share": share,
               "section_target": {s["volume"]: [round(day[s["volume"]] * share / 2)] * 2
                                  for s in spec["sections"]},
               "section_volume": got, "cars": int(sum(use.values())), "through_cars": int(c.sum()),
               "through_flows": {k: n for k, n in flows.items() if n > 0},
               "junction_load": load,
               "routes": [{"edges": r, "count": n} for r, n in sorted(use.items())]}
        (folder / f"demand_{sc['name']}.json").write_text(
            json.dumps(out, indent=0, ensure_ascii=False) + "\n", encoding="utf-8")
        print(sc["name"], {k: out[k] for k in ("section_target", "section_volume", "cars",
                                               "junction_load")}, len(use), "routes")


if __name__ == "__main__":
    build(sys.argv[1])
