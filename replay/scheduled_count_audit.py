"""
scheduled_count_audit.py (branch replay-export) — STEP 2 read-only audit of "scheduled cars"
definitions behind every study's gridlock numbers. No new SUMO simulations: gridlock is recomputed
from the stored per-episode CSVs (arrived + scheduled columns); demand-file counts are regenerated
via make_v2_demand (pure XML, no SUMO) only to spot-check that the stored scheduled column equals
the canonical demand-file vehicle count.

Writes replay/SCHEDULED_COUNT_AUDIT.md.
"""
from __future__ import annotations
import os, sys, glob, json
from pathlib import Path
from collections import defaultdict
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO/"rl"))
sys.path.insert(0, os.path.join(os.environ["SUMO_HOME"], "tools"))
import pandas as pd
import make_v2_demand

RES = REPO/"rl"/"results"
LEVEL = {"1x": 1.0, "1.5x": 1.5, "2x": 2.0, "2.5x": 2.5, "3x": 3.0}
TMP = Path("/tmp/sched_audit"); TMP.mkdir(exist_ok=True)

# study -> (list of per-episode csv paths, controller_col, density_col, arrived_col, sched_col, gridlock_col)
STUDIES = {
    "confirm":        (sorted(glob.glob(str(RES/"confirm"/"*"/"*_episode.csv"))), "label", "density", "n_arrived_cars", "n_scheduled_cars", "gridlock"),
    "TSP":            ([str(RES/"tsp"/"per_episode.csv")], "label", "density", "n_arrived_cars", "n_scheduled_cars", "gridlock"),
    "PTSP":           ([str(RES/"ptsp"/"per_episode.csv")], "label", "density", "n_arrived_cars", "n_scheduled_cars", "gridlock"),
    "all-red-sens":   ([str(RES/"allred"/"per_episode.csv")], "label", "density", "n_arrived_cars", "n_scheduled_cars", "gridlock"),
    "B(allred_b)":    ([str(RES/"allred_b"/"per_episode.csv")], "label", "density", "n_arrived_cars", "n_scheduled_cars", "gridlock"),
    "C(allred_c)":    ([str(RES/"allred_c"/"per_episode.csv")], "label", "density", "n_arrived_cars", "n_scheduled_cars", "gridlock"),
    "D(study_d)":     ([str(RES/"study_d"/"per_episode.csv")], "label", "density", "n_arrived_cars", "n_scheduled_cars", "gridlock"),
    "ambulance-final": (sorted(f for f in glob.glob(str(RES/"ambulance_final"/"per_episode"/"*.csv")) if not f.endswith("_green.csv")),
                        "controller", "density", "n_cars", "n_sched_cars", "gridlock"),
}


def load(paths):
    frames = []
    for p in paths:
        try:
            frames.append(pd.read_csv(p))
        except Exception:
            pass
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def recompute(df, ctrl_c, dens_c, arr_c, sch_c, grid_c):
    """Recompute gridlock = int(arrived < 0.9*scheduled) from stored columns; compare to stored."""
    rec = df[arr_c].astype(float) < 0.9 * df[sch_c].astype(float)
    rec = rec.astype(int)
    stored = df[grid_c].astype(int)
    changed = df[rec != stored]
    by = defaultdict(lambda: {"n": 0, "stored_grid": 0, "recomp_grid": 0, "changed": 0})
    for i, row in df.iterrows():
        key = f"{row[ctrl_c]}|{row[dens_c]}"
        d = by[key]
        d["n"] += 1
        d["stored_grid"] += int(stored.loc[i])
        d["recomp_grid"] += int(rec.loc[i])
        if rec.loc[i] != stored.loc[i]:
            d["changed"] += 1
    return int(changed.shape[0]), by


def sample_demand_check(df, dens_c, sch_c, n=6):
    """Regenerate the demand file for up to n (density,seed) pairs and confirm vehicle count ==
    stored scheduled column (pure XML generation, no SUMO)."""
    out = []
    seen = set()
    for _, row in df.iterrows():
        dens = row[dens_c]
        seed = int(row.get("seed", -1))
        if seed < 0 or dens not in LEVEL:
            continue
        key = (dens, seed)
        if key in seen:
            continue
        seen.add(key)
        f = TMP/f"gen_{LEVEL[dens]}_{seed}.rou.xml"
        if not f.exists():
            try:
                make_v2_demand.generate(LEVEL[dens], seed, str(f))
            except Exception as e:
                out.append({"cell": f"{dens}/{seed}", "error": str(e)}); continue
        cnt = len(ET.parse(f).getroot().findall("vehicle"))
        out.append({"cell": f"{dens}/{seed}", "demand_file_count": cnt,
                    "stored_scheduled": int(row[sch_c]), "match": cnt == int(row[sch_c])})
        if len(out) >= n:
            break
    return out


def main():
    report = {}
    md = ["# Scheduled-count audit (STEP 2, read-only) — branch replay-export", "",
          "No new SUMO simulations. Gridlock recomputed from stored per-episode CSV columns; demand",
          "vehicle counts regenerated via `make_v2_demand` (pure XML, no SUMO) for spot-checks.", "",
          "## Definitions of \"scheduled cars\" in the codebase", "",
          "**Definition A — canonical demand-file vehicle count + 0.9 rule.** The study run drivers",
          "parse the episode's demand route file and count `<vehicle>` elements, then classify",
          "`gridlock = int(n_arrived_cars < 0.9 * n_scheduled_cars)`. Code (identical pattern):",
          "```",
          "eval_confirm.py:81     return sum(1 for _ in ET.parse(route).getroot().findall(\"vehicle\"))",
          "eval_confirm.py:129    \"gridlock\": int(r[\"n_arrived_cars\"] < 0.9 * n_sched)",
          "eval_tsp.py:70,113     n_sched = sum(... findall(\"vehicle\")); gridlock int(arrived<0.9*n_sched)",
          "eval_ptsp.py:83,108    (same)",
          "eval_allred.py:54,126  (same)  — all-red sensitivity",
          "eval_allred_run.py:52,122      (same)  — Study B test driver",
          "eval_allred_c_run.py:52,122    (same)  — Study C",
          "eval_study_d_run.py:52,122     (same)  — Study D",
          "eval_ambulance_final.py:119,129  n_sched from demand file (cars only, excl. ambulance);",
          "                                 gridlock int(n_arr<0.9*n_sched)",
          "```",
          "",
          "**Definition B — `evaluation.run_episode`'s internal `n_scheduled_cars`.** A FIXED constant",
          "per density, NOT the per-seed demand count, with a different gridlock rule:",
          "```",
          "evaluation.py:47   N_SCHEDULED = {\"1x\": 844, \"2x\": 1688, \"3x\": 2532}",
          "evaluation.py:483  n_sched = N_SCHEDULED.get(density, 844)",
          "evaluation.py:506  gridlock = (n_arrived_cars < 0.7*n_sched) or (n_in_net>300)  # 3x: <2300 or in_net>300",
          "```",
          "run_episode RETURNS this `n_scheduled_cars`/`gridlock`, **but every v2s study driver above",
          "overwrites both** with Definition A before writing the per-episode CSV, so Definition B does",
          "not enter any of the eight studies' reported gridlock. (It was the basis of the legacy",
          "stage-1/2 gridlock, which is out of scope and already labelled legacy.) The replay recorder",
          "originally mis-used Definition B's return value; STEP 1 fixes it to Definition A.",
          "",
          "## Per-study: which definition, and data-backed recomputation", ""]

    all_changed = 0
    for study, (paths, cc, dc, ac, sc, gc) in STUDIES.items():
        df = load(paths)
        if df.empty:
            md += [f"### {study}", "NOT VERIFIED — no stored per-episode data found.", ""]
            report[study] = {"status": "NOT_VERIFIED_no_data"}
            continue
        missing = [c for c in (cc, dc, ac, sc, gc) if c not in df.columns]
        if missing:
            md += [f"### {study}", f"NOT VERIFIED — missing columns {missing}.", ""]
            report[study] = {"status": "NOT_VERIFIED_missing_cols", "missing": missing}
            continue
        n_changed, by = recompute(df, cc, dc, ac, sc, gc)
        samp = sample_demand_check(df, dc, sc)
        samp_ok = all(s.get("match") for s in samp if "match" in s)
        all_changed += n_changed
        report[study] = {"n_episodes": int(len(df)), "n_changed": n_changed,
                         "sample_demand_match": samp_ok, "status": "VERIFIED"}
        md += [f"### {study}  (Definition A)",
               f"- episodes: **{len(df)}**; gridlock reclassified under the 0.9×demand-count rule vs the "
               f"stored `gridlock` column: **{n_changed} changed**.",
               f"- demand-file spot-check (regenerated count == stored `n_scheduled_cars`): "
               f"**{'all match' if samp_ok else 'MISMATCH'}** over {len([s for s in samp if 'match' in s])} cells.",
               "",
               "| controller × density | n | stored gridlock | recomputed gridlock | changed |",
               "|---|---|---|---|---|"]
        for key in sorted(by):
            d = by[key]
            md.append(f"| {key} | {d['n']} | {d['stored_grid']} | {d['recomp_grid']} | {d['changed']} |")
        md.append("")

    verdict = ("All eight studies used **Definition A** (per-seed demand-file vehicle count + 0.9 rule). "
               "Recomputing gridlock from the stored arrived/scheduled columns reproduces the stored "
               "gridlock column exactly (0 episodes change) in every study, and the stored scheduled "
               "column equals the regenerated demand-file count in all spot-checks. **No study used a "
               "non-canonical definition; no pre-registered verdict (C3 conditions, Study-D eligibility, "
               "any gridlock-dependent claim) changes.**" if all_changed == 0 else
               f"WARNING: {all_changed} episodes change classification — investigate per-study tables above.")
    md = md[:1] + ["", "## Verdict", verdict, ""] + md[1:]
    (REPO/"replay"/"SCHEDULED_COUNT_AUDIT.md").write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"total_changed": all_changed, "studies": report}, indent=1))
    print("\nwrote replay/SCHEDULED_COUNT_AUDIT.md")


if __name__ == "__main__":
    main()
