"""
net_mapping.py (branch real-plan-prep, READ-ONLY analysis) — STEP 1 of the real-plan study.

Reads sumo/v2s/osm.net.xml.gz (never writes it) and produces:
  rl/results/real_plan_prep/link_table.csv   TLS links 0-20: from/to lane, SUMO direction,
                                             approach (by lane-end position vs junction centre),
                                             plan signal group (plan transcription)
  rl/results/real_plan_prep/foes.json        foe matrix of the 21 TLS links, from the junction
                                             request table (sumolib) AND cross-checked against
                                             TraCI internal-lane foes; agreement reported
  rl/results/real_plan_prep/geometry.json    headings / lanes / centroid offsets of the approach,
                                             exit and tram edges; Meltem Camii position
  rl/results/real_plan_prep/uturn_demand.csv vehicles per movement (incl. U-turns) in the
                                             generated demand per level, and in the actual
                                             seed-101/102 demand files used in STEP 3

Plan group assignment = the USER's transcription of the CİMER plan (see
sumo/data/real_signal_plan/README.md); it is verified here against SUMO directions/approaches,
not assumed.
"""
from __future__ import annotations
import os, sys, csv, json, gzip, math
from pathlib import Path
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sumolib
import traci
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[2]
NET = REPO / "sumo" / "v2s" / "osm.net.xml.gz"
OUT = REPO / "rl" / "results" / "real_plan_prep"
TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"

# expected mapping from the task (to be VERIFIED, not assumed)
EXPECTED_GROUP = {0: "4", 1: "4", 2: "4", 4: "2", 5: "2", 6: "2", 7: "2", 8: "15",
                  11: "3", 12: "3", 13: "3", 15: "1", 16: "1", 17: "1", 18: "14",
                  10: "13", 20: "13", 3: "U-turn (not on plan)", 9: "U-turn (not on plan)",
                  14: "U-turn (not on plan)", 19: "U-turn (not on plan)"}
# what each plan group is, per the transcription: (approach, movement(s))
PLAN_GROUP_DEF = {"1": ("west", {"s", "r"}), "14": ("west", {"l"}),
                  "2": ("east", {"s", "r"}), "15": ("east", {"l"}),
                  "3": ("south", {"s", "r", "l"}), "4": ("north", {"s", "r", "l"}),
                  "13": ("tram", {"s"})}


def approach_of(xy, c):
    dx, dy = xy[0] - c[0], xy[1] - c[1]
    if abs(dx) >= abs(dy):
        return "east" if dx > 0 else "west"
    return "north" if dy > 0 else "south"


def heading(shape):
    (x0, y0), (x1, y1) = shape[0], shape[-1]
    return round(math.degrees(math.atan2(x1 - x0, y1 - y0)) % 360, 1)


def link_table(net):
    tl = net.getTLS(TLS)
    node = net.getNode(TLS)
    c = node.getCoord()
    rows, conns = [], {}
    for i, ls in sorted(tl.getLinks().items()):
        assert len(ls) == 1, f"link {i} has {len(ls)} connections"
        fl, tlane, via = ls[0]
        conn = [k for k in fl.getOutgoing() if k.getToLane() == tlane][0]
        conns[i] = conn
        e = fl.getEdge()
        is_tram = set(fl.getPermissions()) == {"tram"}
        app = "tram" if is_tram else approach_of(fl.getShape()[-1], c)
        d = conn.getDirection()
        rows.append({
            "link": i, "from_lane": fl.getID(), "to_lane": tlane.getID(),
            "dir": d, "approach": app, "street": e.getName() or "(tram track)",
            "from_heading_deg": heading(fl.getShape()),
            "req_index": node.getLinkIndex(conn),
            "expected_group": EXPECTED_GROUP[i],
        })
    # verify the expected group against approach + direction
    for r in rows:
        g = r["expected_group"]
        if d_ := PLAN_GROUP_DEF.get(g):
            app_ok = (r["approach"] == d_[0])
            dir_ok = (r["dir"] in d_[1])
            r["verified"] = "yes" if (app_ok and dir_ok) else f"NO (approach_ok={app_ok}, dir_ok={dir_ok})"
        else:
            r["verified"] = "yes" if r["dir"] == "t" else "NO (not a U-turn)"
    return rows, conns, node


def foes_request(node, conns):
    n = len(conns)
    M = [[0] * n for _ in range(n)]
    for a in range(n):
        for b in range(n):
            if a == b:
                continue
            ia, ib = node.getLinkIndex(conns[a]), node.getLinkIndex(conns[b])
            M[a][b] = int(node.areFoes(ia, ib))
    return M


def foes_traci():
    """Cross-check: two links are foes if any internal lane of one lists an internal lane of
    the other in traci.lane.getInternalFoes."""
    from sumo_bin import sumo_binary      # $SUMO_HOME/bin/sumo, PATH only if SUMO_HOME is unset
    traci.start([sumo_binary("sumo"), "-n", str(NET), "--no-step-log", "--no-warnings", "--end", "1"])
    try:
        cl = traci.trafficlight.getControlledLinks(TLS)
        internal = {}
        for i, lk in enumerate(cl):
            via = lk[0][2]
            chain, cur = [], via
            while cur and cur.startswith(":") and cur not in chain:
                chain.append(cur)
                nxt = [l[0] for l in traci.lane.getLinks(cur) if l[0].startswith(":")]
                cur = nxt[0] if nxt else None
            internal[i] = chain
        owner = {ln: i for i, ch in internal.items() for ln in ch}
        n = len(cl)
        M = [[0] * n for _ in range(n)]
        for a, ch in internal.items():
            for ln in ch:
                for f in traci.lane.getInternalFoes(ln):
                    b = owner.get(f)
                    if b is not None and b != a:
                        M[a][b] = M[b][a] = 1
        return M, internal
    finally:
        traci.close()


def geometry(net):
    c = net.getNode(TLS).getCoord()
    out = {"junction_centre_xy": c, "net_proj": "UTM zone 36 (net location projParameter)",
           "edges": {}}
    for e in ["336112873#4", "91763916#5", "91763930#2", "963338738#0", "963340892#11",
              "963340891#3", "91763916#7", "963338738#3", "336112873#8", "91763930#6",
              "963340892#14", "963340891#6"]:
        E = net.getEdge(e)
        sh = E.getShape()
        mx = sum(p[0] for p in sh) / len(sh) - c[0]
        my = sum(p[1] for p in sh) / len(sh) - c[1]
        out["edges"][e] = {"name": E.getName() or "(tram)", "lanes": E.getLaneNumber(),
                           "length_m": round(E.getLength(), 1), "heading_deg": heading(sh),
                           "centroid_rel_m": [round(mx, 1), round(my, 1)],
                           "lane_widths_m": [round(l.getWidth(), 2) for l in E.getLanes()],
                           "speed_ms": round(E.getSpeed(), 2)}
    # Meltem Camii from the repo's OSM extract (sumo/osm_bbox.osm.xml.gz, way 91763898,
    # name="Meltem Camii"); polygon in the SAME projected frame in sumo/osm.poly.xml.gz.
    poly = None
    with gzip.open(REPO / "sumo" / "osm.poly.xml.gz", "rt") as f:
        for p in ET.parse(f).getroot().iter("poly"):
            if p.get("id") == "91763898":
                poly = [tuple(map(float, q.split(","))) for q in p.get("shape").split()]
    name = None
    with gzip.open(REPO / "sumo" / "osm_bbox.osm.xml.gz", "rt") as f:
        for _, el in ET.iterparse(f):
            if el.tag == "way" and el.get("id") == "91763898":
                name = {t.get("k"): t.get("v") for t in el.findall("tag")}.get("name")
                break
    if poly:
        mx = sum(p[0] for p in poly[:-1]) / (len(poly) - 1) - c[0]
        my = sum(p[1] for p in poly[:-1]) / (len(poly) - 1) - c[1]
        out["meltem_camii"] = {"osm_way": 91763898, "osm_name": name,
                               "centroid_rel_m": [round(mx, 1), round(my, 1)],
                               "bearing_from_junction_deg": round(math.degrees(math.atan2(mx, my)) % 360, 1)}
    return out


def uturn_demand(rows):
    import make_v2_demand as M
    pair2link = {}
    for r in rows:
        pair2link[(r["from_lane"].rsplit("_", 1)[0], r["to_lane"].rsplit("_", 1)[0])] = (r["link"], r["dir"], r["approach"])
    movs = M.movements()

    def classify(route):
        es = route.split()
        for a, b in zip(es, es[1:]):
            if (a, b) in pair2link:
                return pair2link[(a, b)]
        return None
    out = []
    for level in (1.0, 1.5, 2.0, 2.5, 3.0):
        cnt = {}
        for f, l, r, base in M.counts_for_level(movs, level):
            k = classify(r)
            key = "not crossing TLS" if k is None else f"{k[2]}:{'U-turn' if k[1]=='t' else k[1]}"
            cnt[key] = cnt.get(key, 0) + base
        tot = sum(cnt.values())
        ut = sum(v for k, v in cnt.items() if k.endswith("U-turn"))
        cross = tot - cnt.get("not crossing TLS", 0)
        out.append({"level": level, "total": tot, "crossing_tls": cross, "uturn": ut,
                    "uturn_pct_of_crossing": round(100 * ut / cross, 2),
                    **{f"n[{k}]": v for k, v in sorted(cnt.items())}})
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    net = sumolib.net.readNet(str(NET), withPrograms=True, withInternal=True)
    rows, conns, node = link_table(net)
    with open(OUT / "link_table.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    Mreq = foes_request(node, conns)
    Mtr, internal = foes_traci()
    sym_req = all(Mreq[a][b] == Mreq[b][a] for a in range(21) for b in range(21))
    diff = [(a, b) for a in range(21) for b in range(a + 1, 21)
            if (Mreq[a][b] or Mreq[b][a]) != Mtr[a][b]]
    json.dump({"source": "sumo/v2s/osm.net.xml.gz junction request table (sumolib areFoes)",
               "cross_check": "traci.lane.getInternalFoes over each link's internal-lane chain",
               "request_matrix_symmetric": sym_req,
               "foes_request": Mreq, "foes_traci": Mtr,
               "disagreements_request_vs_traci": diff,
               "internal_lanes": internal}, open(OUT / "foes.json", "w"), indent=1)
    geo = geometry(net)
    json.dump(geo, open(OUT / "geometry.json", "w"), indent=1, ensure_ascii=False)
    ut = uturn_demand(rows)
    keys = sorted({k for r in ut for k in r}, key=lambda k: (not k[0].isalpha() or k.startswith("n["), k))
    with open(OUT / "uturn_demand.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ut[0].keys()) + [k for k in keys if k not in ut[0]])
        w.writeheader(); w.writerows(ut)
    for r in rows:
        print(r)
    print("request symmetric:", sym_req, " request-vs-traci disagreements:", diff)
    print(json.dumps(geo.get("meltem_camii")))
    for r in ut:
        print({k: r[k] for k in ("level", "total", "crossing_tls", "uturn", "uturn_pct_of_crossing")})


if __name__ == "__main__":
    main()
