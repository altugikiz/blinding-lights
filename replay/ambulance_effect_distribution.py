"""
ambulance_effect_distribution.py (branch ambulance-dist) — STEP 1 read-only analysis of the
ambulance rule's paired effect distribution from the stored ambulance-final per-episode data.
No SUMO, no model/result change. Writes rl/results/ambulance_final/EFFECT_DISTRIBUTION.md and .csv.

improvement = OFF - ON ambulance zone time-loss (raw stored values; stored precision 0.1 s).
"""
from __future__ import annotations
import glob, json, statistics
from pathlib import Path
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
PE = REPO/"rl"/"results"/"ambulance_final"/"per_episode"
SUMMARY = REPO/"rl"/"results"/"ambulance_final"/"summary.csv"
OUTD = REPO/"rl"/"results"/"ambulance_final"
CONTROLLERS = ["V3bD_w30_mg60_s0", "MPpTSP"]
DENS = ["1x", "2x", "3x"]
APPROACHES = ["baha_north", "meltem_east", "baha_south", "meltem_west"]
PREC = 0.1                 # stored precision of amb_timeloss_zone (1 decimal)
ZERO_EPS = PREC / 2.0      # |improvement| below this = "zero at stored precision"


def _key(r):
    return (int(r["seed"]), str(r["window"]).zfill(4), r["approach"])


def load(controller, density, rule):
    rows = {}
    dups = []
    for f in glob.glob(str(PE/f"{controller}_{density}_{rule}_*.csv")):
        if f.endswith("_green.csv"):
            continue
        d = pd.read_csv(f).iloc[0].to_dict()
        k = _key(d)
        if k in rows:
            dups.append(k)
        rows[k] = d
    return rows, dups


def pairs_for(controller, density):
    on, dup_on = load(controller, density, "on")
    off, dup_off = load(controller, density, "off")
    kon, koff = set(on), set(off)
    common = sorted(kon & koff)
    integrity = {
        "n_on": len(on), "n_off": len(off), "n_matched": len(common),
        "missing_on": sorted(koff - kon), "missing_off": sorted(kon - koff),
        "dups_on": dup_on, "dups_off": dup_off,
    }
    pr = []
    for k in common:
        off_tl = float(off[k]["amb_timeloss_zone"]); on_tl = float(on[k]["amb_timeloss_zone"])
        pr.append({
            "seed": k[0], "window": k[1], "approach": k[2],
            "off_timeloss": off_tl, "on_timeloss": on_tl,
            "improvement": round(off_tl - on_tl, 10),
            "on_halt": float(on[k]["amb_halt_zone"]) if on[k]["amb_halt_zone"] != "" else None,
            "on_arrival_phase": on[k].get("arrival_phase", ""),
        })
    return pr, integrity


def dist_stats(vals):
    if not vals:
        return {}
    v = sorted(vals)
    def q(p):
        return round(statistics.quantiles(v, n=100, method="inclusive")[p-1], 3) if len(v) > 1 else round(v[0], 3)
    return {"n": len(v), "mean": round(statistics.mean(v), 4), "median": round(statistics.median(v), 4),
            "p25": q(25), "p75": q(75), "p90": q(90), "min": round(min(v), 3), "max": round(max(v), 3)}


def splits(prs):
    imp = [p["improvement"] for p in prs]
    zero = [p for p in prs if abs(p["improvement"]) < ZERO_EPS]
    pos = [p for p in prs if p["improvement"] >= ZERO_EPS]
    neg = [p for p in prs if p["improvement"] <= -ZERO_EPS]
    bit_zero = sum(1 for p in prs if p["improvement"] == 0.0)
    out = {"n": len(prs), "stats": dist_stats(imp),
           "share_zero": round(len(zero)/len(prs), 4), "n_zero": len(zero), "n_bit_exact_zero": bit_zero,
           "share_pos": round(len(pos)/len(prs), 4), "n_pos": len(pos),
           "share_neg": round(len(neg)/len(prs), 4), "n_neg": len(neg)}
    if neg:
        out["neg_min_improvement"] = round(min(p["improvement"] for p in neg), 3)  # largest worsening
        out["neg_worst_pair"] = min(neg, key=lambda p: p["improvement"])
    if pos:
        pv = [p["improvement"] for p in pos]
        out["pos_mean"] = round(statistics.mean(pv), 4)
        out["pos_median"] = round(statistics.median(pv), 4)
    return out


def classify_zero(prs):
    """Classify zero-improvement pairs using ONLY existing fields (on_timeloss, on_halt,
    on_arrival_phase). (a) ON on its own green with near-zero time-loss; (b) ON time-loss >5 s
    but not helped; (c) other/unclassifiable."""
    zero = [p for p in prs if abs(p["improvement"]) < ZERO_EPS]
    a = [p for p in zero if p["on_timeloss"] <= 5.0 and p["on_arrival_phase"] == "green"]
    b = [p for p in zero if p["on_timeloss"] > 5.0]
    c = [p for p in zero if p not in a and p not in b]
    return {"n_zero": len(zero), "a_green_nearzero": len(a), "b_delayed_not_helped": len(b),
            "c_other": len(c),
            "a_example": a[0] if a else None, "b_example": b[0] if b else None, "c_example": c[0] if c else None}


def main():
    summ = pd.read_csv(SUMMARY)
    rows_csv = []
    report = {"precision_s": PREC, "zero_eps_s": ZERO_EPS, "integrity": {}, "cells": {}}
    integrity_ok = True
    for c in CONTROLLERS:
        for d in DENS:
            prs, integ = pairs_for(c, d)
            key = f"{c}|{d}"
            ok = (integ["n_matched"] == 160 and integ["n_on"] == 160 and integ["n_off"] == 160
                  and not integ["missing_on"] and not integ["missing_off"]
                  and not integ["dups_on"] and not integ["dups_off"])
            integrity_ok = integrity_ok and ok
            integ["ok"] = ok
            report["integrity"][key] = integ

            sp = splits(prs)
            # verify mean improvement vs summary.csv (off - on means)
            off_m = float(summ[(summ.controller == c) & (summ.density == d) & (summ["rule"] == "off")]["amb_timeloss_zone"].iloc[0])
            on_m = float(summ[(summ.controller == c) & (summ.density == d) & (summ["rule"] == "on")]["amb_timeloss_zone"].iloc[0])
            summ_imp = round(off_m - on_m, 3)
            mean_ok = abs(sp["stats"]["mean"] - summ_imp) <= PREC  # within stored precision
            # per approach
            by_app = {}
            for ap in APPROACHES:
                ap_prs = [p for p in prs if p["approach"] == ap]
                by_app[ap] = splits(ap_prs) if ap_prs else None
            # by ON arrival phase (association only)
            by_phase = {}
            for ph in ("red", "green"):
                php = [p for p in prs if p["on_arrival_phase"] == ph]
                by_phase[ph] = splits(php) if php else None
            mech = classify_zero(prs)
            report["cells"][key] = {"splits": sp, "summary_mean_improvement": summ_imp,
                                    "mean_matches_summary": mean_ok, "by_approach": by_app,
                                    "by_on_arrival_phase": by_phase, "zero_mechanism": mech}
            st = sp["stats"]
            rows_csv.append({
                "controller": c, "density": d, "n": sp["n"],
                "mean": st["mean"], "median": st["median"], "p25": st["p25"], "p75": st["p75"], "p90": st["p90"],
                "share_zero": sp["share_zero"], "share_pos": sp["share_pos"], "share_neg": sp["share_neg"],
                "n_neg": sp["n_neg"], "neg_min": sp.get("neg_min_improvement", ""),
                "pos_mean": sp.get("pos_mean", ""), "pos_median": sp.get("pos_median", ""),
                "summary_mean_imp": summ_imp, "mean_matches_summary": mean_ok,
                "zero_a": mech["a_green_nearzero"], "zero_b": mech["b_delayed_not_helped"], "zero_c": mech["c_other"],
            })
    report["integrity_all_ok"] = integrity_ok
    report["mean_all_match_summary"] = all(v["mean_matches_summary"] for v in report["cells"].values())
    pd.DataFrame(rows_csv).to_csv(OUTD/"EFFECT_DISTRIBUTION.csv", index=False)
    (REPO/"replay"/"ambulance_effect_distribution_report.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8", newline="\n")
    _write_md(report)
    print(json.dumps({"integrity_all_ok": integrity_ok,
                      "mean_all_match_summary": report["mean_all_match_summary"],
                      "cells": {k: {"median": v["splits"]["stats"]["median"],
                                    "share_zero": v["splits"]["share_zero"],
                                    "share_pos": v["splits"]["share_pos"],
                                    "share_neg": v["splits"]["share_neg"],
                                    "zero_abc": [v["zero_mechanism"]["a_green_nearzero"],
                                                 v["zero_mechanism"]["b_delayed_not_helped"],
                                                 v["zero_mechanism"]["c_other"]]}
                                for k, v in report["cells"].items()}}, indent=1))


def _write_md(report):
    L = ["# Ambulance rule — paired effect distribution (read-only analysis)", "",
         "Branch `ambulance-dist`. Source: `rl/results/ambulance_final/per_episode/*.csv` (stored;",
         f"no SUMO, no result change). `improvement = OFF − ON` ambulance zone time-loss, raw stored",
         f"values. **Stored precision = {report['precision_s']} s (1 decimal).** \"Zero at stored",
         f"precision\" = |improvement| < {report['zero_eps_s']} s; since both OFF and ON time-loss are",
         "on the 0.1 s grid, these zeros are also **bit-exact** (`n_bit_exact_zero` below).", "",
         f"**Integrity:** all cells have exactly 160 unique matched OFF/ON pairs "
         f"(seed×window×approach), no missing/duplicate keys: **{'PASS' if report['integrity_all_ok'] else 'FAIL'}**. "
         f"Mean paired improvement agrees with `summary.csv` (OFF−ON) within {report['precision_s']} s in "
         f"every cell: **{'PASS' if report['mean_all_match_summary'] else 'FAIL'}**.", "",
         "## Per controller × density",
         "| controller | density | mean | median | p25 | p75 | p90 | %zero | %>0 | %<0 | n<0 | min (worst) | mean>0 | median>0 | summary OFF−ON |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for key, v in report["cells"].items():
        c, d = key.split("|"); sp = v["splits"]; st = sp["stats"]
        L.append(f"| {c} | {d} | {st['mean']} | {st['median']} | {st['p25']} | {st['p75']} | {st['p90']} | "
                 f"{sp['share_zero']*100:.1f}% | {sp['share_pos']*100:.1f}% | {sp['share_neg']*100:.1f}% | "
                 f"{sp['n_neg']} | {sp.get('neg_min_improvement','—')} | {sp.get('pos_mean','—')} | "
                 f"{sp.get('pos_median','—')} | {v['summary_mean_improvement']} |")
    L += ["", "## Zero-improvement mechanism (only observed fields: ON time-loss, ON halt, ON arrival phase)",
          "No per-episode request/grant/served time or queue length is logged, so mechanism beyond these",
          "fields cannot be observed. Classes: **(a)** ON arrival on its own green with near-zero",
          "time-loss (≤5 s); **(b)** ON time-loss > 5 s but improvement ≈ 0 (delayed, not helped);",
          "**(c)** other/unclassifiable.",
          "| controller | density | n_zero | (a) green+near-0 | (b) delayed not helped | (c) other |",
          "|---|---|---|---|---|---|"]
    for key, v in report["cells"].items():
        c, d = key.split("|"); m = v["zero_mechanism"]
        L.append(f"| {c} | {d} | {m['n_zero']} | {m['a_green_nearzero']} | {m['b_delayed_not_helped']} | {m['c_other']} |")
    L += ["",
          "> **(b) interpretation is a HYPOTHESIS, not observed.** The data shows only that ON time-loss",
          "> stays > 5 s and equals OFF (improvement ≈ 0). *Why* it was not helped (e.g. a queue ahead of",
          "> the ambulance, or the request granted but the vehicle blocked downstream) is **not recorded**",
          "> in the per-episode fields and is not asserted here.", "",
          "## By ON arrival phase (observed association only; OFF arrival phase not recorded)",
          "| controller | density | phase | n | mean imp | median imp | %>0 |",
          "|---|---|---|---|---|---|---|"]
    for key, v in report["cells"].items():
        c, d = key.split("|")
        for ph, s in v["by_on_arrival_phase"].items():
            if s:
                L.append(f"| {c} | {d} | {ph} | {s['n']} | {s['stats']['mean']} | {s['stats']['median']} | {s['share_pos']*100:.1f}% |")
    L += ["", "Per-approach splits are in `EFFECT_DISTRIBUTION.csv` and `replay/ambulance_effect_distribution_report.json`.",
          "", "**Pre-registered verdicts unchanged:** this is a descriptive re-analysis of the same stored",
          "episodes; the A1 paired-CI acceptance (RESULTS.md \"Ambulance rule — final configuration\") is",
          "not re-evaluated or altered."]
    (OUTD/"EFFECT_DISTRIBUTION.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
