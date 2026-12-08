"""
pc_select.py — eligibility and candidate selection (PHASE_C_PLAN.md §1.1), pure functions.

Rule (PREREGISTRATION §4a -> PROTOCOL_ALLRED_B.md "Eligibility"/"Candidate selection" +
PROTOCOL_ALLRED_B_ADDENDUM.md §1-§7; Amendment 2 c: within each arm; Amendment 4 corrigendum 2:
v2 collapse on executed actions):
  eligible  = not collapsed AND 0 validation gridlocks AND 0 validation collisions AND 0 teleports
  candidate = eligible AND non-dominated (Pareto on the 8-episode means of car E3 and tram delay)
              against all eligible models of the arm and the baselines {replica:3:20, mp:headlink};
              if more than 3, the 3 lowest car E3, ties -> lower tram, then name ascending.
Alternation-like (flag only): first-decision switch share >= 0.95 on the collapse-probe episode.
"""
from __future__ import annotations

ALT_THRESHOLD = 0.95
MAX_K = 3


def dominates(x: dict, y: dict) -> bool:
    """Pareto domination on (car, tram), both minimised; exact ties dominate neither way."""
    return (x["car"] <= y["car"] and x["tram"] <= y["tram"]
            and (x["car"] < y["car"] or x["tram"] < y["tram"]))


def validation_summary(rows: list[dict]) -> dict:
    """8-episode aggregate (B-addendum §1): means of car E3 / tram, sums of counts."""
    n = len(rows)
    f = lambda k: [float(r[k]) for r in rows]          # noqa: E731
    return {"n": n, "car": sum(f("car_e3")) / n, "tram": sum(f("tram_delay")) / n,
            "gridlocks": sum(int(r["gridlock"]) for r in rows),
            "collisions": sum(int(r["coll_normal"]) for r in rows),
            "teleports": sum(int(r["teleports"]) for r in rows),
            "internal_collisions": sum(int(r["coll_internal"]) for r in rows)}


def alternation_share(first_decisions: int, first_switches: int) -> float | None:
    return (first_switches / first_decisions) if first_decisions else None


def select_arm(models: list[dict], baselines: list[dict], max_k: int = MAX_K) -> dict:
    """models: dicts with name, car, tram, gridlocks, collisions, teleports, collapsed[, alternation].
    baselines: dicts with name, car, tram. Returns per-model flags and the candidate list."""
    out = []
    for m in models:
        e = (int(m["collapsed"]) == 0 and int(m["gridlocks"]) == 0
             and int(m["collisions"]) == 0 and int(m["teleports"]) == 0)
        out.append({**m, "eligible": int(e)})
    elig = [m for m in out if m["eligible"]]
    pool = elig + [{**b, "baseline": True} for b in baselines]
    for m in out:
        if not m["eligible"]:
            m["non_dominated"] = 0
            m["dominated_by"] = ""
            continue
        doms = [o["name"] for o in pool if o["name"] != m["name"] and dominates(o, m)]
        m["non_dominated"] = int(not doms)
        m["dominated_by"] = ";".join(doms)
    nd = sorted([m for m in out if m["non_dominated"]], key=lambda m: (m["car"], m["tram"], m["name"]))
    cands = [m["name"] for m in nd[:max_k]]
    for m in out:
        m["candidate"] = int(m["name"] in cands)
        m["cut_by_k"] = int(m["non_dominated"] == 1 and m["name"] not in cands)
    return {"models": out, "candidates": cands, "k": len(cands),
            "n_eligible": len(elig), "n_non_dominated": len(nd)}


PROBE_FIELDS = ("decisions", "applied_a0", "applied_a1", "applied_a2", "applied_a3", "applied_a4",
                "raw_top_share", "exec_top_share", "collapsed", "collapsed_raw", "car_e3",
                "tram_delay", "gridlock", "maxred_firings")


def probe_from_row(row: dict) -> dict:
    """D10 probe fields (as phase_b_kaggle.collapse_probe, design v2) from a pc_episode RL row."""
    ex = [int(row[f"exec_a{i}"]) for i in range(5)]
    raw = [int(row[f"raw_a{i}"]) for i in range(5)]
    n = sum(raw)
    return {"decisions": n, **{f"applied_a{i}": ex[i] for i in range(5)},
            "raw_top_share": round(float(max(raw) / n), 4) if n else 0.0,
            "exec_top_share": round(float(max(ex) / n), 4) if n else 0.0,
            "collapsed": int(n > 0 and max(ex) / n >= 0.95),
            "collapsed_raw": int(n > 0 and max(raw) / n >= 0.95),
            "car_e3": row["car_e3"], "tram_delay": row["tram_delay"], "gridlock": row["gridlock"],
            "maxred_firings": row["maxred_firings"]}


def probe_diffs(stored: dict, mine: dict, as_cell) -> dict:
    """Fields of the stored collapse.csv row (strings) that differ from the re-run."""
    return {k: [stored.get(k), as_cell(mine[k])] for k in PROBE_FIELDS if stored.get(k) != as_cell(mine[k])}
