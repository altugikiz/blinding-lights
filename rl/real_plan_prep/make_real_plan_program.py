"""
make_real_plan_program.py (branch real-plan-prep) — STEP 2: build the real-plan TLS program.

Writes (new files only; no existing file is modified):
  sumo/v2s/tls_real_plan.add.xml       programID "real_plan" (not used by any existing study)
  sumo/v2s/real_plan_limits.json       min/max green per phase from the CİMER plan
  rl/results/real_plan_prep/static_safety.csv / .md   per-phase static conflict check

Greens (21 links, net index order) — the user's mapping of the plan, verified in STEP 1:
  P1 (groups 1+14): links 15-18 G     P2 (2+15): 4-8 G     P3 (3): 11-13 G
  P4 (4): 0-2 G                       PT (1+2+13): 4-7, 10, 15-17, 20 G
  every other link 'r'. U-turns 3, 9, 14, 19 red in ALL phases = explicit ASSUMPTION
  (U-turns are not shown on the plan).

Transitions (ASSUMED values; the plan gives neither): yellow 3 s then all-red 3 s between every
ordered pair of distinct greens. Per link: green in FROM and in TO -> stays 'G' through yellow and
all-red (continuing movement); green in FROM only -> 'y' then 'r'; otherwise 'r'. A link never goes
r->y and never G->r without a yellow.

Phase order in the program: indices 0-11 are the plan sequence P1->P2->P3->P4 at MAXIMUM greens
(55/45/30/30) with their yellow/all-red, so the program also runs natively as controller (a)
without trams. Index 12 = PT; 13.. = all remaining yellow/all-red transitions, each chained with
the `next` attribute (yellow -> its all-red -> its target green). Controllers in this branch drive
the program with setPhase(); durations of PT and of off-cycle transitions are placeholders
(PT limits are NOT given by the plan).
"""
from __future__ import annotations
import csv, json, itertools
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT_ADD = REPO / "sumo" / "v2s" / "tls_real_plan.add.xml"
# SENSITIVITY variant (NOT the plan as specified): each U-turn green only in its own approach's
# split phase (9 in P2, 19 in P1, 14 in P3, 3 in P4), red in PT (U-turns cross the tram tracks).
OUT_ADD_US = REPO / "sumo" / "v2s" / "tls_real_plan_uturn_sens.add.xml"
OUT_LIM = REPO / "sumo" / "v2s" / "real_plan_limits.json"
RES = REPO / "rl" / "results" / "real_plan_prep"
TLS = "cluster_1066429535_1066429547_3431898807_3431898808_#4more"
NLINK = 21
YELLOW_S, ALLRED_S = 3, 3

GREEN_LINKS = {
    "P1": [15, 16, 17, 18],
    "P2": [4, 5, 6, 7, 8],
    "P3": [11, 12, 13],
    "P4": [0, 1, 2],
    "PT": [4, 5, 6, 7, 10, 15, 16, 17, 20],
}
UTURNS = [3, 9, 14, 19]
GREEN_LINKS_PRIMARY = {k: list(v) for k, v in GREEN_LINKS.items()}
GREEN_LINKS_US = {"P1": GREEN_LINKS["P1"] + [19], "P2": GREEN_LINKS["P2"] + [9],
                  "P3": GREEN_LINKS["P3"] + [14], "P4": GREEN_LINKS["P4"] + [3],
                  "PT": list(GREEN_LINKS["PT"])}
LIMITS = {  # from the plan: "8 ile N saniye aralığı yeşil yanmakta"
    "P1": {"groups": [1, 7, 9, 11, 12, 14], "min_green_s": 8, "max_green_s": 55},
    "P2": {"groups": [2, 5, 7, 8, 11, 15], "min_green_s": 8, "max_green_s": 45},
    "P3": {"groups": [3, 5, 7, 9, 10], "min_green_s": 8, "max_green_s": 30},
    "P4": {"groups": [4, 5, 6, 9, 11], "min_green_s": 8, "max_green_s": 30},
    "PT": {"groups": [1, 2, 13], "min_green_s": None, "max_green_s": None,
           "note": "TRAMVAY FAZI, on demand; the plan gives NO green limits for it"},
}
ORDER = ["P1", "P2", "P3", "P4"]


def green_state(p):
    s = ["r"] * NLINK
    for i in GREEN_LINKS[p]:
        s[i] = "G"
    return "".join(s)


def trans_states(a, b):
    ga, gb = set(GREEN_LINKS[a]), set(GREEN_LINKS[b])
    y = ["r"] * NLINK; r = ["r"] * NLINK
    for i in range(NLINK):
        if i in ga and i in gb:
            y[i] = "G"; r[i] = "G"
        elif i in ga:
            y[i] = "y"
    return "".join(y), "".join(r)


def build_phases():
    """Return list of dicts: name, state, duration, minDur, maxDur, next."""
    ph = []
    idx = {}
    # 0-11: native cycle at max greens
    for k, p in enumerate(ORDER):
        q = ORDER[(k + 1) % 4]
        y, r = trans_states(p, q)
        idx[p] = len(ph)
        ph.append(dict(name=p, state=green_state(p), duration=LIMITS[p]["max_green_s"],
                       minDur=LIMITS[p]["min_green_s"], maxDur=LIMITS[p]["max_green_s"]))
        idx[f"Y:{p}->{q}"] = len(ph); ph.append(dict(name=f"Y:{p}->{q}", state=y, duration=YELLOW_S))
        idx[f"AR:{p}->{q}"] = len(ph); ph.append(dict(name=f"AR:{p}->{q}", state=r, duration=ALLRED_S))
    idx["PT"] = len(ph)
    ph.append(dict(name="PT", state=green_state("PT"), duration=8))  # placeholder, see docstring
    for a, b in itertools.permutations(ORDER + ["PT"], 2):
        if f"Y:{a}->{b}" in idx:
            continue
        y, r = trans_states(a, b)
        idx[f"Y:{a}->{b}"] = len(ph); ph.append(dict(name=f"Y:{a}->{b}", state=y, duration=YELLOW_S))
        idx[f"AR:{a}->{b}"] = len(ph); ph.append(dict(name=f"AR:{a}->{b}", state=r, duration=ALLRED_S))
    # explicit next chain for every off-cycle phase
    for p in ph:
        n = p["name"]
        if n.startswith("Y:"):
            p["next"] = idx["AR:" + n[2:]]
        elif n.startswith("AR:"):
            p["next"] = idx[n.split("->")[1]]
    # in-cycle phases follow index order; PT's successor is controller-chosen -> give a default
    ph[idx["PT"]]["next"] = idx["Y:PT->P1"]
    ph[idx["AR:P4->P1"]]["next"] = idx["P1"]
    return ph, idx


def write_add(ph, out=None, program_id="real_plan", extra_note=None):
    out = out or OUT_ADD
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<!-- tls_real_plan.add.xml — programID real_plan for the target TLS (branch real-plan-prep).",
        "     PROVISIONAL. Generated by rl/real_plan_prep/make_real_plan_program.py.",
        "     Source of the phase STRUCTURE and green limits: Antalya BB Trafik Şube Müdürlüğü signal",
        "     plan 'Tramvayli_Kavsak_Sinyalizasyon_Plani_MELTEM.jpg' (CİMER answer 28.10.2026),",
        "     see sumo/data/real_signal_plan/README.md. Group->link mapping verified on",
        "     sumo/v2s/osm.net.xml.gz (rl/results/real_plan_prep/link_table.csv).",
        "     ASSUMPTIONS (not in the plan): yellow 3 s, all-red 3 s (project ITE-derived value);",
        "     U-turn links 3,9,14,19 red in every phase; PT duration (placeholder 8 s) and PT limits",
        "     are NOT given; links green in both phases of a transition stay green through it.",
        "     Not used by any existing study. Phases 0-11 = P1->P2->P3->P4 at max greens. -->",
    ]
    if extra_note:
        lines.append(f"<!-- {extra_note} -->")
    lines += ["<additional>",
              f'  <tlLogic id="{TLS}" type="static" programID="{program_id}" offset="0">']
    for i, p in enumerate(ph):
        attrs = f'duration="{p["duration"]}" state="{p["state"]}"'
        if p.get("minDur") is not None:
            attrs += f' minDur="{p["minDur"]}" maxDur="{p["maxDur"]}"'
        if "next" in p:
            attrs += f' next="{p["next"]}"'
        attrs += f' name="{p["name"]}"'
        lines.append(f"    <phase {attrs}/>  <!-- {i} -->")
    lines += ["  </tlLogic>", "</additional>", ""]
    out.write_text("\n".join(lines))


def safety(ph, out_csv="static_safety.csv", include_old=True):
    F = json.load(open(RES / "foes.json"))
    Mreq, Mtr = F["foes_request"], F["foes_traci"]
    import csv as _c
    lt = list(_c.DictReader(open(RES / "link_table.csv")))
    from_lane = {int(r["link"]): r["from_lane"] for r in lt}
    def conflict(a, b):
        if from_lane[a] == from_lane[b]:
            return None   # same origin lane: lane-sharing, not a crossing/merging conflict
        if Mreq[a][b] or Mreq[b][a]:
            return "request"
        if Mtr[a][b]:
            return "traci_only"
        return None
    rows = []
    old = {"old_P0 (Meltem)": "rrrrGGGGggrrrrrGGGggr", "old_P1 (tram+rights)": "GrrgGrrrrrGGrrgGrrrrG",
           "old_P2 (Baha)": "GGggrrrrrrrGGggrrrrrr"}
    allp = [(p["name"], p["state"]) for p in ph] + (list(old.items()) if include_old else [])
    for name, st in allp:
        moving = [i for i, c in enumerate(st) if c in "GgyY"]
        pairs = []
        for a, b in itertools.combinations(moving, 2):
            k = conflict(a, b)
            if k:
                pairs.append(f"{a}{st[a]}-{b}{st[b]}({k})")
        rows.append({"phase": name, "state": st, "n_green": sum(c in "Gg" for c in st),
                     "n_yellow": sum(c in "yY" for c in st),
                     "permissive_g": sum(c == "g" for c in st),
                     "uturn_not_red": sum(st[i] != "r" for i in UTURNS),
                     "conflicting_pairs": len(pairs), "pairs": ";".join(pairs)})
    with open(RES / out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    # per-link transition sanity: no r->y, no G->r without y, durations
    bad = []
    for p in ph:
        n = p["name"]
        if n.startswith("Y:"):
            a, b = n[2:].split("->")
            ga, gb = green_state(a), green_state(b)
            for i, c in enumerate(p["state"]):
                if c == "y" and ga[i] != "G": bad.append((n, i, "r->y"))
                if ga[i] == "G" and gb[i] != "G" and c != "y": bad.append((n, i, "G without yellow"))
    return rows, bad


def main():
    RES.mkdir(parents=True, exist_ok=True)
    ph, idx = build_phases()
    write_add(ph)
    json.dump({"source": "Tramvayli_Kavsak_Sinyalizasyon_Plani_MELTEM.jpg (Antalya BB Trafik Şube "
                         "Müdürlüğü, CİMER answer 28.10.2026), FAZ SIRALAMALARI table",
               "retrieved": "2026-10-28", "verified": True,
               "phases": LIMITS,
               "phase_index_in_tls_real_plan": {p: idx[p] for p in ORDER + ["PT"]},
               "not_given_by_plan": ["yellow duration", "all-red duration", "cycle length",
                                     "PT (tram phase) min/max green", "detector positions",
                                     "traffic counts", "lane counts"],
               "assumed_in_this_branch": {"yellow_s": YELLOW_S, "all_red_s": ALLRED_S,
                                          "uturns": "red in all phases"}},
              open(OUT_LIM, "w"), indent=1, ensure_ascii=False)
    rows, bad = safety(ph)
    report(rows, bad)
    # ---- sensitivity variant (U-turns with own split phase) ----
    GREEN_LINKS.clear(); GREEN_LINKS.update(GREEN_LINKS_US)
    ph2, _ = build_phases()
    write_add(ph2, OUT_ADD_US, "real_plan_uturn_sens",
              "SENSITIVITY VARIANT, NOT THE PLAN AS SPECIFIED: U-turn links 19/9/14/3 green in "
              "P1/P2/P3/P4 respectively (own approach's split phase), red in PT. U-turn permission "
              "at this junction is NOT stated by the plan.")
    rows2, bad2 = safety(ph2, "static_safety_uturn_sens.csv", include_old=False)
    print("--- U-turn sensitivity variant ---")
    report(rows2, bad2)
    GREEN_LINKS.clear(); GREEN_LINKS.update(GREEN_LINKS_PRIMARY)


def report(rows, bad):
    for r in rows:
        if not r["phase"].startswith(("Y:", "AR:")) or r["conflicting_pairs"]:
            print(f'{r["phase"]:24s} {r["state"]} G={r["n_green"]} g={r["permissive_g"]} '
                  f'conflicts={r["conflicting_pairs"]} {r["pairs"]}')
    trans = [r for r in rows if r["phase"].startswith(("Y:", "AR:"))]
    print(f"transition phases: {len(trans)}, with conflicts: {sum(1 for r in trans if r['conflicting_pairs'])}")
    print("per-link transition violations:", bad)


if __name__ == "__main__":
    main()
