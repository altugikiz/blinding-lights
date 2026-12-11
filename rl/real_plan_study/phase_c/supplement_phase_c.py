"""
supplement_phase_c.py — adds descriptive sections to RESULTS_PHASE_C.md AFTER analyze_phase_c.py ran.

It reads ONLY the analyzer's output CSVs (summary.csv, safety.csv, seed_robustness.csv,
gridlock_by_density.csv) and re-tabulates them. It computes no new test, threshold or statistic
(Amendment 4G: nothing about the design changes after seeing results). Means over the 16 models of
an arm are plain averages of the per-model 40-episode means in summary.csv; gridlock counts are
sums; Clopper-Pearson intervals are taken from the analyzer's columns.

Usage (after analyze_phase_c.py --data D --out D):
    rl/venv/bin/python rl/real_plan_study/phase_c/supplement_phase_c.py --out D
Idempotent: the analyzer's report is kept verbatim between the headline block and the supplement;
re-running replaces only the parts this script wrote (delimited by HTML comment markers).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

BASELINES = ["replica-3-20", "mp-headlink", "fixed"]
ARMS = ["v2_eps", "v2_faithful", "v1_eps", "v1_faithful"]
ARM_ROLE = {"v2_eps": "primary arm", "v2_faithful": "secondary arm", "v1_eps": "v1 descriptive",
            "v1_faithful": "v1 descriptive"}
CELLS = [(sc, d) for sc in ("main", "sens") for d in ("1x", "2x", "3x")]
HEAD_START, HEAD_END = "<!-- supplement:headline:start -->", "<!-- supplement:headline:end -->"
TAIL_START = "<!-- supplement:tail:start -->"

HEADLINE = """
## Primary-question verdict (stated first)

**RL failure criterion (i) is met: no eligible RL candidate.** The pre-registered select stage
(validation seeds 101/102 only, kaggle-runs commit `1e850aa`) gave **k_eps = 0** (primary arm) and
**k_faithful = 0** (secondary arm). Every one of the 32 v2 models gridlocked in at least 4 of its 8
validation episodes, so none met eligibility condition 2 (0 validation gridlocks); none was
collapsed and none had a collision or teleport. Per PREREGISTRATION §4a/§11 this is the result for
the primary question: **"no eligible RL candidate"**. Criteria (ii) and (iii) are not evaluable
(they are defined on candidates) and are recorded as `null`.

The evaluation stage (402 units, 16 080 episodes, seeds 10001–10020 × windows 0809/1700) was run
anyway, as the plan requires (§1.1: "the evaluation still runs for all controllers"). Its results
below are **descriptive and seed-robustness results only**; none of them changes or qualifies the
verdict above.

### C1 / C2 / C3 (confirmatory H1, H1-rev, H2, H2-rev; secondary sens 1x/2x; descriptive 3x)

**Not applicable.** These tests are pre-registered for the v2 eps candidates only (and, descriptively,
for v2 faithful candidates with their own k_f). With k = 0 and k_f = 0 there is no candidate, so no
paired test was computed, the Bonferroni level 1 − 0.05/k is undefined, and `decisions.csv` has
the column header only (by design, analyze_phase_c.py `decisions`). The per-episode C1/C2/C3
fractions for every model are given under seed robustness (descriptive, not a test).
""".strip("\n")


def fnum(x, nd=1):
    return "—" if pd.isna(x) else f"{x:.{nd}f}"


def descriptive_tables(s: pd.DataFrame, g: pd.DataFrame) -> list[str]:
    s = s.copy()
    s["grp"] = s.label.where(s.label.isin(BASELINES), s.label.str.rsplit("_", n=1).str[0])
    L = ["## Descriptive comparison: RL arms vs baselines (all cells)", "",
         "Per cell: baselines = one controller, 40 episodes. RL arms = 16 models × 40 episodes; "
         "car E3 / tram = mean (median) [min–max] of the 16 per-model 40-episode means "
         "(`summary.csv`); gridlocks = episodes over all 16 models (/640), and the number of models "
         "with 0 gridlocks. Baseline gridlock CP 95 % from `gridlock_by_density.csv`. "
         "Descriptive only (no candidate, see verdict). RL v2 runs with the max-red service "
         "guarantee in its mask; the baselines keep their own structural guarantees (Amendment 4 B, "
         "Limitation). 3x = **3x demand stress test**, near saturation; read 3x car E3 together "
         "with the gridlock share.", ""]
    for sc, d in CELLS:
        L += [f"### {sc} {d}", "",
              "| controller | role | car E3 (s) | tram delay (s) | gridlocks | models w/o gridlock |",
              "|---|---|---|---|---|---|"]
        for b in BASELINES:
            r = s[(s.label == b) & (s.scenario == sc) & (s.density == d)].iloc[0]
            gg = g[(g.label == b) & (g.scenario == sc) & (g.density == d)].iloc[0]
            L.append(f"| {b} | baseline | {fnum(r.car_e3, 2)} | {fnum(r.tram_delay, 2)} | "
                     f"{int(r.gridlock)}/{int(r.n)} CP [{gg.cp_lo}, {gg.cp_hi}] | — |")
        for a in ARMS:
            t = s[(s.grp == a) & (s.scenario == sc) & (s.density == d)]
            L.append(f"| {a} | {ARM_ROLE[a]} | {fnum(t.car_e3.mean())} ({fnum(t.car_e3.median())}) "
                     f"[{fnum(t.car_e3.min())}–{fnum(t.car_e3.max())}] | "
                     f"{fnum(t.tram_delay.mean(), 2)} ({fnum(t.tram_delay.median(), 2)}) "
                     f"[{fnum(t.tram_delay.min(), 2)}–{fnum(t.tram_delay.max(), 2)}] | "
                     f"{int(t.gridlock.sum())}/{int(t.n.sum())} | {int((t.gridlock == 0).sum())}/{len(t)} |")
        L.append("")
    return L


def seed_tables(sr: pd.DataFrame) -> list[str]:
    sr = sr.copy()
    sr["grp"] = sr.model.str.rsplit("_", n=1).str[0]
    L = ["## Seed robustness per model (training seeds 4101–4116)", "",
         "Fraction of the 40 evaluation seed-windows at which C1∧C2∧C3 hold per episode "
         "(`seed_robustness.csv`, `all_frac`), for every v2 model at the main scenario. "
         "H1 = model dominates replica-3-20; H1rev = replica dominates model; H2 / H2rev the same vs "
         "mp-headlink. Descriptive (no candidate). Group summaries for all cells, both scenarios "
         "and v1 are in the analyzer's table above.", ""]
    for a in ("v2_eps", "v2_faithful"):
        t = sr[(sr.grp == a) & (sr.scenario == "main")]
        pv = t.pivot_table(index="model", columns=["density", "comparison"], values="all_frac")
        cols = [(d, c) for d in ("1x", "2x", "3x") for c in ("H1", "H1rev", "H2", "H2rev")]
        L += [f"### {a} ({ARM_ROLE[a]}), main", "",
              "| model | " + " | ".join(f"{d} {c}" for d, c in cols) + " |",
              "|---|" + "---|" * len(cols)]
        for m, r in pv.iterrows():
            L.append(f"| {m} | " + " | ".join(f"{r[c]:.3f}" for c in cols) + " |")
        L.append("")
    t = sr[sr.grp.isin(ARMS)]
    agg = (t.groupby(["grp", "scenario", "density", "comparison"])[["C1_frac", "C2_frac", "C3_frac", "all_frac"]]
           .max().reset_index())
    agg = agg[agg.comparison.isin(["H1", "H2"])]
    L += ["### Best single model per arm on the forward tests (max over 16 models of each per-episode fraction)", "",
          "| arm | scenario | density | test | max C1 | max C2 | max C3 | max all |", "|---|---|---|---|---|---|---|---|"]
    for _, r in agg.iterrows():
        L.append(f"| {r.grp} | {r.scenario} | {r.density} | {r.comparison} | {r.C1_frac:.3f} | "
                 f"{r.C2_frac:.3f} | {r.C3_frac:.3f} | {r.all_frac:.3f} |")
    L.append("")
    return L


def maxred_tables(s: pd.DataFrame) -> list[str]:
    s = s.copy()
    L = ["## Max-red counts (RL-only rule; baselines in shadow mode)", "",
         "Max-red is enforced only in the RL v2 mask (Amendment 4 B). The baselines run `design=\"v2\"` "
         "in **shadow mode**: the rule is evaluated but never applied, so their trajectories are "
         "byte-identical to v1 (Amendment 4 J). Shadow counts are reported as recorded "
         "(`maxred_shadow_points` = decision points at which the rule would have fired; "
         "`maxred_shadow_differs` = of those, points where the forced phase differs from the "
         "baseline's own choice), summed over the 40 episodes. Descriptive.", "",
         "| baseline | scenario | density | shadow points | shadow differs |", "|---|---|---|---|---|"]
    for b in BASELINES:
        for sc, d in CELLS:
            r = s[(s.label == b) & (s.scenario == sc) & (s.density == d)].iloc[0]
            L.append(f"| {b} | {sc} | {d} | {int(float(r.maxred_shadow_points_sum))} | "
                     f"{int(float(r.maxred_shadow_differs_sum))} |")
    s["grp"] = s.label.str.rsplit("_", n=1).str[0]
    L += ["", "RL v2 enforced max-red firings (`maxred_firings`), summed over 16 models × 40 episodes:", "",
          "| arm | " + " | ".join(f"{sc} {d}" for sc, d in CELLS) + " |", "|---|" + "---|" * len(CELLS)]
    for a in ("v2_eps", "v2_faithful"):
        vals = [int(pd.to_numeric(s[(s.grp == a) & (s.scenario == sc) & (s.density == d)].maxred_firings_sum).sum())
                for sc, d in CELLS]
        L.append(f"| {a} | " + " | ".join(str(v) for v in vals) + " |")
    L += ["", "v1 models: not recorded (v1 code path).", ""]
    return L


def safety_table(sf: pd.DataFrame) -> list[str]:
    sf = sf.copy()
    sf["grp"] = sf.label.where(sf.label.isin(BASELINES), sf.label.str.rsplit("_", n=1).str[0])
    cols = ["collision_eps", "teleport_eps", "internal_coll_eps", "signal_viol_eps", "force_eps"]
    t = sf.groupby("grp")[cols + ["n"]].sum().loc[BASELINES + ARMS]
    L = ["## Safety and signal checks (episode counts, all cells pooled)", "",
         "Episodes with ≥ 1 event, summed over all cells (and models). Per controller × cell counts with "
         "Clopper–Pearson 95 % are in `safety.csv` (with 0/40 the CP interval is [0, 0.0881]).", "",
         "| controller / arm | normal-lane collision | teleport | internal collision warning | signal-check violation | 60 s force firing | episodes |",
         "|---|---|---|---|---|---|---|"]
    for g, r in t.iterrows():
        L.append(f"| {g} | " + " | ".join(str(int(r[c])) for c in cols) + f" | {int(r.n)} |")
    L.append("")
    return L


TAIL_TEXT = """
## Deviations

- **Eval lane 0, gate FAIL then retry.** The first eval session for lane 0
  (`gates/gate_eval_lane0of3_20261209-074510.json`, kaggle-runs `2572dfd`) was assigned
  `AMD EPYC 7B12`. The CPU gate failed (`failed_at: cpu`) before any episode ran, as PHASE_C_PLAN §5
  requires; it produced no unit. Lane 0 was re-run in session `20261209-081314` on `Intel(R) Xeon(R)
  CPU @ 2.20GHz` (gate PASS, `149998c`), which completed all 134 lane-0 units. The FAIL record is
  kept and superseded; it is not a missing or partial unit.
- **Select stage: no gate-fail record found.** kaggle-runs holds exactly one select-stage gate,
  `gates/gate_select_lane0of1_20261209-070215.json` (Intel Xeon @ 2.20 GHz, PASS, `0547831`), and
  `SELECTION.json` records session `20261209-070215`. **No AMD gate-fail record for the select stage
  exists on kaggle-runs.** An AMD select session may have occurred and exited without pushing, but
  the repository does not record one, so none is claimed here.
- **Frozen plan files absent on kaggle-runs (not a divergence).** `jobs.json` and `PHASE_C_PLAN.md`
  are not present on `kaggle-runs` (that branch forked at `c0d00a8`, before plan commit `f0cd37a`).
  The Kaggle runner checked out `real-plan-study` @ `0593fec`, and every gate report, the select
  stage and all 402 unit manifests record `jobs_sha256 = d162eb67…` (= the frozen file) and
  `code_head = 0593fec`. Only `gates/`, `lanes/`, `select/` and `units/` were imported from
  kaggle-runs; the frozen files were not touched.
- No other deviation found: 0 failed / deferred / discarded units in any lane status, every lane's
  `completed_now` equals its `order % 3` assignment, every unit ran on the required CPU, and no unit
  was re-run.

## Analysis-code fixes

None. `analyze_phase_c.py` ran unmodified on the imported data (16 080 episodes, 402/402 units).
The sections from the verdict block onward and from "Descriptive comparison" onward were added by
`rl/real_plan_study/phase_c/supplement_phase_c.py`. That script re-tabulates the analyzer's output
CSVs and computes no new test or statistic.

## Completeness verification (performed before analysis)

- `jobs.json`: 402 unique units; eval seeds 10001–10020, windows 0809/1700, 40 episodes per unit.
- `units/`: 402 directories, exactly the job list (no extra, none missing). Every `MANIFEST.json`
  is `complete: true`, `dry_run: false`, n_episodes 40, seeds 10001–10020, windows [0809, 1700].
  The sha256 of `episodes.csv` and `greens.csv.gz` match the manifest, and for RL units the
  `model_sha256` matches `jobs.json`.
- Every `episodes.csv` has 40 rows, and the (seed, window) set equals 10001–10020 × {0809, 1700}
  exactly. Label, scenario and density match the job. Total 16 080 episodes.
- Lanes: each of `lane{0,1,2}of3_*.json` has assigned 134 and completed_now 134, with
  failed/deferred/discarded = []. The union of completed_now is 402 ids with no duplicates and
  equals the job list.
- Select `MANIFEST.json`: sha256 of `SELECTION.json`, `SELECTION.md`, `probe.csv`,
  `select_episodes.csv` all match.
- Tests: `rl/real_plan_study/phase_c/test_phase_c.py` — 18 passed (including the make_jobs
  byte-for-byte reproduction of `jobs.json` against a kaggle-runs checkout).

## Provenance

- Data: branch `kaggle-runs` @ `28dfda9` (lane 0 status, last commit). Key commits: `0547831`
  select gate PASS; `1e850aa` select stage PASS, k_eps = 0, k_faithful = 0; `2572dfd` eval lane 0 gate
  FAIL (AMD EPYC 7B12); `95c1006` / `97bf7cd` / `149998c` eval gates lanes 1 / 2 / 0 PASS;
  `5486612` / `7a9bbbc` / `28dfda9` lane 1 / 2 / 0 status.
- Code run on Kaggle: `real-plan-study` @ `0593fec` (recorded in every manifest).
- Sessions: select `20261209-070215`; eval lane 0 `20261209-081314`, lane 1 `20261209-074546`,
  lane 2 `20261209-074559`. CPU of every unit: `Intel(R) Xeon(R) CPU @ 2.20GHz`.
- Frozen files (sha256, unchanged before import, after import and after analysis):
  - `jobs.json` `d162eb679ec8f4826476e5982d60c20f2b82afea89dae80735d0b3cd7bd63c56`
  - `PHASE_C_PLAN.md` `d8d2106f0b2dad2086413fc874964bc5e36d6e46432c42445cbd680e56b25379`
- Analysis: `rl/venv/bin/python rl/real_plan_study/phase_c/analyze_phase_c.py --data
  rl/results/real_plan_study/phase_c --out rl/results/real_plan_study/phase_c`, then
  `supplement_phase_c.py --out rl/results/real_plan_study/phase_c` (pandas 3.0.6, scipy 1.18.1).
- All results are **PROVISIONAL** (synthetic demand, unverified network; CLAUDE.md "Demand
  provenance", "Network provenance").
""".strip("\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="directory holding the analyzer's outputs")
    a = ap.parse_args(argv)
    out = Path(a.out)
    rp = out / "RESULTS_PHASE_C.md"
    text = rp.read_text(encoding="utf-8")
    # strip anything this script wrote earlier so the analyzer's report is kept verbatim
    if HEAD_START in text:
        pre, rest = text.split(HEAD_START, 1)
        text = pre + rest.split(HEAD_END, 1)[1].lstrip("\n")
    text = text.split(TAIL_START, 1)[0].rstrip("\n") + "\n"
    title, body = text.split("\n", 1)
    s = pd.read_csv(out / "summary.csv")
    g = pd.read_csv(out / "gridlock_by_density.csv")
    sr = pd.read_csv(out / "seed_robustness.csv")
    sf = pd.read_csv(out / "safety.csv")
    tail = (descriptive_tables(s, g) + seed_tables(sr) + maxred_tables(s) + safety_table(sf)
            + [TAIL_TEXT])
    new = (title + "\n\n" + HEAD_START + "\n" + HEADLINE + "\n" + HEAD_END + "\n" + body.lstrip("\n")
           + "\n" + TAIL_START + "\n\n" + "\n".join(tail) + "\n")
    rp.write_text(new, encoding="utf-8", newline="\n")
    print(f"wrote {rp}")


if __name__ == "__main__":
    main()
