"""
audit_item2_selection.py (branch final-audit) — ITEM 2: independently recompute the Study D
candidate selection from the raw validation per-episode CSVs + diagnostics, using the
PROTOCOL_STUDY_D + ADDENDUM + ALLRED_B/C addenda rules, and compare to selection.csv exactly.

Read-only. Does NOT use selection.csv's precomputed val_car_e3/val_tram columns for the
recomputation (those are recomputed from val/per_episode); collapsed / alternation_like are
diagnostic-probe inputs taken from diagnostics.csv (not derivable from validation episodes).

Rules implemented:
 - val mean car E3 / tram = mean over the 8 cells (seeds 101,102 x windows 0809,1700 x 1.5x,2x).
   gridlock/collisions/teleports = sums over the 8 cells.
 - eligibility (RL only, 30 V3bD models): not collapsed AND 0 gridlock AND 0 collisions AND
   0 teleports. alternation_like eligible but flagged. (references V3bARC/V3bmg60 excluded.)
 - D-selection (MP+pTSP, per mg): qualify = car E3 within +0.5 s of the best (lowest) car E3
   among that mg's D variants; among qualifying pick lowest tram; ties -> lower car E3 ->
   smaller D. If none qualifies, lowest car E3 (ties smaller D).
 - non-dominance baseline set = selected-D MP+pTSP per mg + MP+TSP mg40/mg60 + plain MP mg40/mg60.
 - Pareto domination: X dominates Y iff X.car<=Y.car AND X.tram<=Y.tram AND at least one strict<.
   Non-dominated = no eligible RL model and no baseline dominates it.
 - candidates = eligible AND non-dominated; if >3 keep 3 lowest val car E3 (ties lower tram, name).
   k = len(candidates); Bonferroni 1 - 0.05/k.
"""
from __future__ import annotations
import os, sys, csv, glob, json
from pathlib import Path
from collections import defaultdict

REPO = Path(__file__).resolve().parents[2]
SD = REPO/"rl"/"results"/"study_d"
VAL = SD/"val"/"per_episode"
OUTD = REPO/"rl"/"results"/"final_audit"; OUTD.mkdir(parents=True, exist_ok=True)

CELLS = [(s, w, d) for s in ("101", "102") for w in ("0809", "1700") for d in ("1.5x", "2x")]


def read_val():
    """Return {label: {'car':mean,'tram':mean,'grid':sum,'coll':sum,'tele':sum,'n':count}}."""
    agg = defaultdict(lambda: {"car": [], "tram": [], "grid": 0, "coll": 0, "tele": 0})
    for f in glob.glob(str(VAL/"*_episode.csv")):
        with open(f) as fh:
            for row in csv.DictReader(fh):
                lab = row["label"]
                key = (row["seed"], row["window"], row["density"])
                if key not in CELLS:
                    continue
                agg[lab]["car"].append(float(row["car_e3"]))
                agg[lab]["tram"].append(float(row["tram_delay"]))
                agg[lab]["grid"] += int(row["gridlock"])
                agg[lab]["coll"] += int(row["collisions"])
                agg[lab]["tele"] += int(float(row["teleports"]))
    out = {}
    for lab, d in agg.items():
        n = len(d["car"])
        out[lab] = {"car": sum(d["car"])/n, "tram": sum(d["tram"])/n,
                    "grid": d["grid"], "coll": d["coll"], "tele": d["tele"], "n": n}
    return out


def read_diag():
    diag = {}
    with open(SD/"diagnostics.csv") as fh:
        for row in csv.DictReader(fh):
            diag[row["model"]] = {"collapsed": int(row["collapsed"]),
                                  "alt": int(row["alternation_like"])}
    return diag


def dominates(x, y):
    return x["car"] <= y["car"] and x["tram"] <= y["tram"] and (x["car"] < y["car"] or x["tram"] < y["tram"])


def main():
    val = read_val()
    diag = read_diag()

    rl_models = [l for l in val if l.startswith("V3bD_w")]
    # parse w, mg, seed
    def parse(lab):
        # V3bD_w30_mg60_s0
        p = lab.split("_")
        return int(p[1][1:]), int(p[2][2:]), int(p[3][1:])

    # eligibility
    elig = {}
    for lab in rl_models:
        c = diag.get(lab, {"collapsed": 0, "alt": 0})
        v = val[lab]
        elig[lab] = (c["collapsed"] == 0 and v["grid"] == 0 and v["coll"] == 0 and v["tele"] == 0)

    # D selection per mg
    selD = {}
    for mg in (40, 60):
        variants = {f"ptsp_mg{mg}_D50": "D50", f"ptsp_mg{mg}_D100": "D100", f"ptsp_mg{mg}_FULL": "FULL"}
        rows = [(lab, val[lab]["car"], val[lab]["tram"], dn) for lab, dn in variants.items()]
        # D qualifies iff car_e3 <= plain MP headlink (same mg) car_e3 + 0.5 (B-addendum §6)
        ref = val[f"maxpressure_mg{mg}"]["car"]
        Drank = {"D50": 0, "D100": 1, "FULL": 2}
        qual = [r for r in rows if r[1] <= ref + 0.5]
        pick = (min(qual, key=lambda r: (r[2], r[1], Drank[r[3]])) if qual
                else min(rows, key=lambda r: (r[1], Drank[r[3]])))  # lowest tram; ties car; smaller D
        selD[mg] = pick[3]  # 'D50'/'D100'/'FULL'

    # non-dominance baseline set
    baseline_labels = ([f"ptsp_mg{mg}_{selD[mg]}" for mg in (40, 60)]
                       + ["mptsp_mg40", "mptsp_mg60", "maxpressure_mg40", "maxpressure_mg60"])
    baselines = [val[b] for b in baseline_labels]

    # non-dominance among eligible RL + baselines
    eligible_rl = [l for l in rl_models if elig[l]]
    non_dom = {}
    for lab in eligible_rl:
        y = val[lab]
        dommed = any(dominates(val[o], y) for o in eligible_rl if o != lab) or any(dominates(b, y) for b in baselines)
        non_dom[lab] = (not dommed)

    cand = [l for l in eligible_rl if non_dom[l]]
    # if >3 keep 3 lowest val car E3; ties lower tram, then name
    cand_sorted = sorted(cand, key=lambda l: (val[l]["car"], val[l]["tram"], l))
    candidates = cand_sorted[:3] if len(cand_sorted) > 3 else cand_sorted
    k = len(candidates)

    # ---- compare to selection.csv ----
    stored = {}
    with open(SD/"selection.csv") as fh:
        for row in csv.DictReader(fh):
            stored[row["controller"]] = row

    mism = []
    for lab in rl_models:
        s = stored[lab]
        # eligibility
        if int(s["eligible"]) != int(elig[lab]):
            mism.append(f"{lab}: eligible stored={s['eligible']} recomputed={int(elig[lab])}")
        # non_dominated
        rec_nd = int(non_dom.get(lab, 0)) if elig[lab] else 0
        if int(s["non_dominated"]) != rec_nd:
            mism.append(f"{lab}: non_dominated stored={s['non_dominated']} recomputed={rec_nd}")
        # candidate
        rec_c = int(lab in candidates)
        if int(s["candidate"]) != rec_c:
            mism.append(f"{lab}: candidate stored={s['candidate']} recomputed={rec_c}")
        # val means (tolerance last digit)
        if abs(float(s["val_car_e3"]) - val[lab]["car"]) > 0.005:
            mism.append(f"{lab}: val_car_e3 stored={s['val_car_e3']} recomputed={val[lab]['car']:.4f}")
        if abs(float(s["val_tram"]) - val[lab]["tram"]) > 0.005:
            mism.append(f"{lab}: val_tram stored={s['val_tram']} recomputed={val[lab]['tram']:.4f}")
    # selected D (stored columns selected_D_mg40 / selected_D_mg60, same for all rows)
    any_row = next(iter(stored.values()))
    if any_row["selected_D_mg40"] != selD[40]:
        mism.append(f"selected_D_mg40 stored={any_row['selected_D_mg40']} recomputed={selD[40]}")
    if any_row["selected_D_mg60"] != selD[60]:
        mism.append(f"selected_D_mg60 stored={any_row['selected_D_mg60']} recomputed={selD[60]}")

    rep = {
        "n_rl_models": len(rl_models),
        "n_eligible": sum(elig.values()),
        "selected_D": selD,
        "candidates_recomputed": sorted(candidates),
        "k_recomputed": k,
        "candidates_stored": sorted([l for l, s in stored.items() if s.get("candidate") == "1"]),
        "mismatches": mism,
        "reproduces_selection_csv": (len(mism) == 0),
    }
    with open(OUTD/"item2_selection.json", "w") as f:
        json.dump(rep, f, indent=2)
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
