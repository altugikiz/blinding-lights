"""
summarize.py (branch real-plan-prep) — aggregates STEP-3 per-episode outputs (descriptive only).

Writes rl/results/real_plan_prep/{summary.csv, saturation.csv, capacity_tables.md}.

Degree of saturation (ESTIMATE, defined here, not a measured field quantity):
  X_phase = D_phase / (S_phase * G_phase)
  D_phase  scheduled vehicles in the episode's demand file whose route uses one of the phase's
           links (exact count from the file; U-turn links only where the program serves them)
  G_phase  the phase's own green seconds in the episode (PT / old tram phase NOT credited, so X
           of P1/P2 and old P0 is slightly pessimistic)
  S_phase  saturation discharge rate (veh per green second) measured IN THE SIMULATION: total
           vehicles leaving the approach lanes during the phase's occurrences (green + its
           yellow/all-red) divided by their green seconds, pooled over occurrences that ENDED WITH
           A RESIDUAL QUEUE (non-U-turn halting vehicle on the phase's lanes at the last green
           second), i.e. greens fully used by queued traffic. Real-plan phases: pooled over the
           U-turn-sensitivity runs only (in the primary runs the lanes are blocked by U-turn
           vehicles, which would bias S down). Old 3-phase plan: pooled over mp_ref runs.
  SUMO default car-following (Krauss); NOT a field saturation flow.
"""
import csv, glob, os, sys
from collections import defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[2]
RES = REPO / "rl" / "results" / "real_plan_prep"
DENS = ["1x", "1.5x", "2x", "2.5x", "3x"]
CTRLS = ["fixed_max", "fixed_min", "actuated", "fixed_max_us", "fixed_min_us", "actuated_us", "mp_ref"]
APPS = ["north", "east", "south", "west"]
TLS_PAIRS = {}  # (from_edge, to_edge) -> link index
for r in csv.DictReader(open(RES / "link_table.csv")):
    TLS_PAIRS[(r["from_lane"].rsplit("_", 1)[0], r["to_lane"].rsplit("_", 1)[0])] = int(r["link"])
PH_LINKS = {
    "primary": {"P1": {15, 16, 17, 18}, "P2": {4, 5, 6, 7, 8}, "P3": {11, 12, 13}, "P4": {0, 1, 2}},
    "us": {"P1": {15, 16, 17, 18, 19}, "P2": {4, 5, 6, 7, 8, 9}, "P3": {11, 12, 13, 14}, "P4": {0, 1, 2, 3}},
    "old": {"old0": {4, 5, 6, 7, 8, 9, 15, 16, 17, 18, 19}, "old2": {0, 1, 2, 3, 11, 12, 13, 14}},
}
PH_APP = {"P1": "west", "P2": "east", "P3": "south", "P4": "north",
          "old0": "Meltem E+W", "old2": "Baha N+S"}


def family(ctrl):
    return "old" if ctrl == "mp_ref" else ("us" if ctrl.endswith("_us") else "primary")


_dcache = {}
def demand_per_link(density, seed):
    k = (density, seed)
    if k not in _dcache:
        lv = {"1x": 1.0, "1.5x": 1.5, "2x": 2.0, "2.5x": 2.5, "3x": 3.0}[density]
        f = RES / "demand" / f"gen_{lv}_{seed}.rou.xml"
        cnt = defaultdict(int)
        for v in ET.parse(f).getroot().findall("vehicle"):
            es = v.find("route").get("edges").split()
            for a, b in zip(es, es[1:]):
                if (a, b) in TLS_PAIRS:
                    cnt[TLS_PAIRS[(a, b)]] += 1   # multi-lane movements counted once (first link)
                    break
        _dcache[k] = cnt
    return _dcache[k]


def load():
    rows, occ = [], {}
    for f in sorted(glob.glob(str(RES / "per_episode" / "*.csv"))):
        if f.endswith("_phases.csv"):
            continue
        r = next(csv.DictReader(open(f)))
        rows.append(r)
        o = list(csv.DictReader(open(f.replace(".csv", "_phases.csv"))))
        occ[(r["controller"], r["density"], r["seed"], r["window"])] = o
    return rows, occ


def sat_rates(occ):
    S = {}
    for fam, src in (("real", lambda c: c.endswith("_us")), ("old", lambda c: c == "mp_ref")):
        acc = defaultdict(lambda: [0, 0, 0])
        for (c, d, s, w), o in occ.items():
            if not src(c):
                continue
            for x in o[:-1]:                       # last occurrence truncated at 3600 s
                if int(x["residual_queue"]) > 0 and int(x["green_s"]) >= 8:
                    a = acc[x["phase"]]; a[0] += int(x["discharged"]); a[1] += int(x["green_s"]); a[2] += 1
        for p, (n, g, k) in acc.items():
            S[(fam, p)] = (n / g if g else None, k, g)
    return S


def mean(xs):
    xs = [float(x) for x in xs if x not in ("", None)]
    return sum(xs) / len(xs) if xs else None


def main():
    rows, occ = load()
    S = sat_rates(occ)
    by = defaultdict(list)
    for r in rows:
        by[(r["controller"], r["density"])].append(r)
    summ, satrows = [], []
    for c in CTRLS:
        fam = family(c)
        for d in DENS:
            R = by.get((c, d), [])
            if not R:
                continue
            out = {"controller": c, "density": d, "n_ep": len(R),
                   "arrived": sum(int(r["n_arrived_cars"]) for r in R),
                   "scheduled": sum(int(r["n_scheduled_cars"]) for r in R),
                   "gridlock": sum(int(r["gridlock"]) for r in R),
                   "car_e3": mean(r["car_e3"] for r in R), "tram_delay": mean(r["tram_delay"] for r in R),
                   **{f"maxq_{a}": max(int(r[f"maxq_{a}"]) for r in R) for a in APPS},
                   **{f"backlog_{a}": mean(r[f"backlog_{a}"] for r in R) for a in APPS},
                   "backlog_uturn": mean(r["backlog_uturn"] for r in R),
                   "coll_normal": sum(int(r["coll_normal"]) for r in R),
                   "coll_internal": sum(int(r["coll_internal"]) for r in R),
                   "viol_G_to_r_without_y": sum(int(r["viol_G_to_r_without_y"]) for r in R),
                   "viol_r_to_y": sum(int(r["viol_r_to_y"]) for r in R),
                   # greens reaching the 3600 s episode end are truncations -> excluded
                   "min_green_observed": min(int(x["green_s"]) for r in R
                                             for x in occ[(c, d, r["seed"], r["window"])]
                                             if float(x["start"]) + int(x["green_s"]) < 3598)}
            out["arrived_frac"] = out["arrived"] / out["scheduled"]
            # degree of saturation per phase
            sfam = "old" if fam == "old" else "real"
            for p, links in PH_LINKS[fam].items():
                xs, gs = [], []
                for r in R:
                    o = occ[(c, d, r["seed"], r["window"])]
                    G = sum(int(x["green_s"]) for x in o if x["phase"] == p)
                    dl = demand_per_link(d, int(r["seed"]))
                    D = sum(dl.get(i, 0) for i in links)
                    s = S.get((sfam, p), (None, 0, 0))[0]
                    gs.append(G)
                    xs.append(D / (s * G) if (s and G) else None)
                xv = [x for x in xs if x is not None]
                out[f"X_{p}"] = sum(xv) / len(xv) if xv else None
                satrows.append({"controller": c, "density": d, "phase": p, "approach": PH_APP[p],
                                "green_s_mean": sum(gs) / len(gs),
                                "S_veh_per_green_s": S.get((sfam, p), (None,))[0],
                                "X_mean": out[f"X_{p}"], "X_max": max(xv) if xv else None})
            summ.append(out)
    keys = list(dict.fromkeys(k for r in summ for k in r))
    with open(RES / "summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(summ)
    with open(RES / "saturation.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(satrows[0].keys())); w.writeheader(); w.writerows(satrows)
    # markdown
    fmt = lambda v, n=2: "–" if v is None else (f"{v:.{n}f}" if isinstance(v, float) else str(v))
    L = ["### Saturation discharge rates used (measured in simulation)", "",
         "| family | phase | S (veh / green s) | S (veh / green h) | occurrences used | green s used |",
         "|---|---|---|---|---|---|"]
    for (fam, p), (s, k, g) in sorted(S.items()):
        L.append(f"| {fam} | {p} | {fmt(s,3)} | {fmt(s*3600 if s else None,0)} | {k} | {g} |")
    L += ["", "### Per controller × density (4 episodes each: seeds 101/102 × windows 0809/1700)", "",
          "| controller | density | arrived/scheduled | gridlock | car E3 (s) | tram delay (s) | max queue N/E/S/W | end backlog N/E/S/W (mean) | X per phase |",
          "|---|---|---|---|---|---|---|---|---|"]
    for o in summ:
        fam = family(o["controller"])
        X = " / ".join(f"{p} {fmt(o.get(f'X_{p}'))}" for p in PH_LINKS[fam])
        L.append(f"| {o['controller']} | {o['density']} | {o['arrived']}/{o['scheduled']} ({100*o['arrived_frac']:.1f}%) | "
                 f"{o['gridlock']}/{o['n_ep']} | {fmt(o['car_e3'],1)} | {fmt(o['tram_delay'],1)} | "
                 f"{o['maxq_north']}/{o['maxq_east']}/{o['maxq_south']}/{o['maxq_west']} | "
                 f"{fmt(o['backlog_north'],1)}/{fmt(o['backlog_east'],1)}/{fmt(o['backlog_south'],1)}/{fmt(o['backlog_west'],1)} | {X} |")
    L += ["", "### Density limit without gridlock (highest level with 0/4 gridlock at it and every lower level)", "",
          "| controller | limit | first saturating phase (X≥1 first, lowest density) |", "|---|---|---|"]
    for c in CTRLS:
        lim = None
        for d in DENS:
            o = next((x for x in summ if x["controller"] == c and x["density"] == d), None)
            if o is None or o["gridlock"] > 0:
                break
            lim = d
        first = None
        for d in DENS:
            o = next((x for x in summ if x["controller"] == c and x["density"] == d), None)
            if not o:
                continue
            cand = [(o.get(f"X_{p}"), p) for p in PH_LINKS[family(c)] if o.get(f"X_{p}") is not None and o[f"X_{p}"] >= 1]
            if cand:
                x, p = max(cand); first = f"{p} ({PH_APP[p]}) at {d}, X={x:.2f}"; break
        L.append(f"| {c} | {lim or 'none (gridlock already at 1x)'} | {first or 'none reaches X≥1 up to 3x'} |")
    (RES / "capacity_tables.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
