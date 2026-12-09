# Real-plan study — Pre-registration (branch `real-plan-study`)

**Pre-registration commit: `4134609`** (this file was committed alone in that commit; this line was added afterwards in a separate commit; no other change).

Frozen and committed **alone, before any implementation, training, tuning or evaluation run** of this
study. Base: `main` @ 9d7e2d8 (merge of `real-plan-prep`). Golden regression (821 / 20.65 / 8.73)
PASS before commit. Follows CLAUDE.md data-provenance and metric policy. Every result of this study
is **PROVISIONAL**: demand (synthetic turning shares, uniform arrivals) and network geometry/lane
counts are unverified (CLAUDE.md "Demand provenance", "Network provenance"). The phase *structure* and
green limits are real (CİMER answer, `sumo/data/real_signal_plan/README.md`).

Any definition below that is **not** listed as a deviation is the final reference configuration's
definition, cited by file. "Final configuration" = v2s net, all_red_s=3, decision_mode `green_only`,
RL with explicit tram weight w=30 (CLAUDE.md "Final reference configuration"; `rl/results/RESULTS.md`
"Study D", "Final audit"; `rl/results/final_audit/FINAL_AUDIT.md`).

## 1. Question

Under the **real municipal phase plan** of the Meltem Bulvarı × Baha Sürelsan junction, can RL
**match or beat** (a) a replica of the municipal fully-actuated controller with proactive tram
priority and (b) the adapted classical baseline MP+pTSP, when all controllers receive **the same
detector information** and are judged on **the same objective** (car delay, tram delay, gridlock)?

## 2. Phase plan

Program files (verified 0 conflicting green pairs in every phase and transition,
`sumo/data/real_signal_plan/REAL_PLAN_ANALYSIS.md` §2):
- main scenario: `sumo/v2s/tls_real_plan_uturn_sens.add.xml` (programID `real_plan_uturn_sens`)
- sensitivity scenario: `sumo/v2s/tls_real_plan.add.xml` (programID `real_plan`)

| item | value | status |
|---|---|---|
| P1 (groups 1+14) | links 15–18 G (+ U-turn 19 in main scenario) | from plan (U-turn: assumption, §5) |
| P2 (groups 2+15) | links 4–8 G (+ U-turn 9 in main) | from plan (U-turn: assumption) |
| P3 (group 3) | links 11–13 G (+ U-turn 14 in main) | from plan (U-turn: assumption) |
| P4 (group 4) | links 0–2 G (+ U-turn 3 in main) | from plan (U-turn: assumption) |
| PT (groups 1+2+13) | links 4–7, 10, 15–17, 20 G; U-turns red | from plan |
| min green P1–P4 | 8 s | from plan |
| max green | P1 55 / P2 45 / P3 30 / P4 30 s | from plan |
| PT min green | 8 s | assumption (plan: "on demand", no limits) |
| PT end | when no tram is within the detection zone (§3), cap 30 s | assumption |
| yellow | 3 s | assumption (project ITE value; plan gives none) |
| all-red | 3 s | assumption (PROTOCOL_ALLRED.md Step 0; plan gives none) |
| links green in both phases of a transition | stay green through yellow and all-red | assumption |
| phase order | free for RL and MP (any phase may follow any other); fixed P1→P2→P3→P4 for the replica and fixed-time | design (plan numbers the phases; it does not say whether order is fixed) |
| pedestrians (groups 5–12) | not modelled (net has 0 crossings) | limitation |

**Decision schedule (identical for every controller).** Decisions happen only in green (green_only
semantics, `rl/evaluation.py` `_install_all_red`, PROTOCOL_ALLRED_C.md). The first decision is at
second **8** of a green, then every **5 s** (13, 18, …). If the next decision point would exceed the
phase's max green, that step is shortened so the green ends **exactly** at its max. A switch runs
yellow 3 s + all-red 3 s with no decision, and the next green starts a new schedule. *(Deviation: the
final configuration used a fixed 5 s step with a min-green counter of 10 s in decision units; see
ERRATA E3. Here min green is 8 true green seconds.)*

## 3. Information parity

All controllers read the **same raw sensing**, and each computes its own features only from it:
- **Cars:** vehicle positions, speeds and halting state on the 7 car approach lanes and their 200 m
  upstream zones. This is the zone used by the RL observation and MP pressure in the final
  configuration (`rl/tls_env.py` `compute_v2_obs`, `upstream_density_queue`; `rl/max_pressure.py`,
  zone_m=200).
- **Trams:** approach detection at **D = 100 m** from the stop line on both tram approach lanes
  (963340892#11_0, 963340891#3_0). A tram is "detected" iff `lane.getLength − getLanePosition ≤ 100`.
  This is the distance rule of MP+pTSP in the final configuration (`rl/mp_ptsp.py` `_checked_in`,
  selected D=100 for mg60 in Study D, `rl/results/RESULTS.md` "Study D"). It replaces the 12 m
  stop-line placeholder of the capacity check.
- **Common tram backstop:** the final configuration's 60 s stop-line rule. A tram within 12 m of its
  stop line, stopped, with ≥ 60 s accumulated wait, forces PT at the next decision
  (`rl/tls_env.py` `tram_max_stopline_wait`, `rl/tram_mask.py`; inherited by MP+pTSP). Here the wait
  is accumulated per simulated second instead of per decision (deviation; PROTOCOL_ALLRED_C_ADDENDUM
  C2 documents the old ≤ 1 s/switch quantisation).
- **PT re-lock guard (all controllers):** if PT ended at its 30 s cap while a tram was still
  detected, PT stays unavailable until one other phase has been served.

No controller sees anything beyond this, e.g. a tram beyond 100 m, or vehicles beyond 200 m.

## 4. Controllers

### 4a. RL (DQN)

Reused from the final configuration (cite):
- **Algorithm and network:** `MaskedDQN` (`rl/masked_dqn.py`), SB3 `MlpPolicy` default
  architecture.
- **Hyperparameters** (`rl/train_study_d.py:252–259`): lr 1e-4, batch 32, buffer 50 000,
  learning_starts 1000, train_freq 4, gradient_steps 1, target_update_interval 500, γ 0.99,
  exploration_fraction 0.1, ε 1.0→0.05.
- **Training length:** 200 000 timesteps, checkpoint every 10 000. The model used is the run's
  final model at 200 000 steps, as promoted in Studies B/C/D (`rl/eval_study_d_run.py:98`).
- **Episodes and demand:** 3600 s episodes, 1 env. Training demand from `make_v2_demand`, levels
  {1, 1.5, 2, 2.5, 3}× uniform. Random tram window 06:30–20:30, cut T3 trams
  (`rl/train_study_d.py:204–219`).
- **Reward:** zone pressure over 200 m, code `out − in`, tram term `−(w−1)·n_tram` with
  **w = 30** (effective weight 29), scaled `r/σ` (`rl/results/ERRATA.md` E1;
  FINAL_AUDIT ITEM 2). The final configuration's RL is `V3bD_w30_mg60_s0`.
- **Time-limit handling:** truncation, SB3 bootstraps on it (FINAL_AUDIT ITEM 2).

**Adaptations, each a deviation from the final configuration:**
- **D1 Action space:** Discrete(3) → **Discrete(5)** = next phase ∈ {P1, P2, P3, P4, PT}. Choosing
  the current phase = hold for one decision step.
- **D2 Action mask:**
  - Before 8 s of green, only the current phase is valid.
  - At the phase's max green, the current phase is invalid.
  - PT is valid only while a tram is detected (§3), and not under the re-lock guard.
  - After the 60 s backstop fires, only PT is valid.
  - Old mask: min 10 / single max_green 40 or 60, 3 phases.
- **D3 Observation (31 dims; old 29):**
  - [0–4] phase one-hot of size 5 (old 3).
  - [5] min-green flag at **8 s** (old 10).
  - [6] elapsed green / max green **of the current phase** (55/45/30/30; PT 30). Old: one
    max_green.
  - [7–13] car-lane densities, [14–20] car-lane queues, [21–24] Baha N/S upstream density and
    queue: **unchanged** (`compute_v2_obs`).
  - [25–29] tram features `tram_features_v2`, with every tram feature computed **only from trams
    within the 100 m detection zone**. A tram beyond 100 m reads as "no tram" (distance 1.0 after
    the existing /600 m normalisation; `at_meltem` and `stopped` flags 0).
  - [30] tram stop-line wait / 60 s (backstop feature, unchanged).
  - `obs_outgoing` stays off.
- **D4 Decision schedule:** §2 (first decision at 8 s, then 5 s, with a shortened final step). Old:
  fixed 5 s steps with a 6 s switch step.
- **D5 Reward scale σ re-derived** by the Study D procedure: std of raw per-step reward under a
  reference policy, one probe episode per level 1x–3x, window 0809 (`analysis/study_d_sigma.py`,
  PROTOCOL_STUDY_D.md). No 5-phase RL exists to serve as the reference policy, so the reference
  policy is **controller 4d (fixed-time)**. Probe demand seeds: **1 100 000–1 100 004** (one per
  level). Old: σ₃₀ = 13.3839 with reference V3mg40_s0.
- **D6 w fixed to 30.** w is not re-selected among {10, 30, 100} as Study D did, to limit compute;
  30 is the final configuration's choice.
- **D7 Max green per phase** from the plan instead of the mg40/mg60 variants. So there is one
  variant, not two.
- **D8 Training seeds** 4101–4105 (old 0–4), and training demand seeds drawn from
  **1 100 005–1 599 999** (old 500 000–999 999); §7.
- **D9 Training scenario = main scenario only.** The sensitivity scenario is evaluated with the same
  frozen models (and with every other controller frozen as well).
- **D10 Collapse probe adapted to 5 actions:** same rule, unmasked argmax on one action in ≥ 95 % of
  probe decisions (`rl/analysis/collapse_check.py`). Same probe definition otherwise (one fixed 2x
  episode); the probe demand seed is 1 100 005.
- **D11 Transitions keep continuing links green.** The final configuration's all-red set every link
  red, so continuing links went G→r without yellow (FINAL_AUDIT ITEM 3, "expected all-red
  artifacts").

**Runs:** 5 (seeds 4101–4105), names `RP_w30_s{4101..4105}`.

**Eligibility and candidate selection:** as PROTOCOL_ALLRED_B.md + B-addendum §1–§7.
- **Eligible:** not collapsed, 0 validation gridlocks, and 0 validation collisions/teleports;
  alternation-like models are flagged.
- **Candidates:** non-dominated on validation mean (car delay, tram delay) against all eligible RL
  and the baseline set {tuned replica, tuned MP+pTSP-adapted}. If more than 3, keep the 3 with the
  lowest validation car delay (ties per B-addendum §4).
- If none qualifies, the result is "no eligible RL candidate" and the test still runs for the
  baselines.

### 4b. Municipal replica (fully actuated, proactive tram priority)

- **Sequence:** P1→P2→P3→P4, cyclic.
- **Skip:** when the sequence reaches a phase, it is skipped if there are **0 vehicles** on its
  approach lanes and their 200 m zone at that moment. If all four are empty, the current phase is
  held.
- **Gap-out:** a virtual point detector at distance d_det upstream of the stop line on each lane of
  the phase. At each decision point (8 s, then every 5 s) the phase is extended if any vehicle
  crossed a detector of the phase within the last g_p seconds; otherwise it ends. Max green is
  absolute.
- **Tram:** if a tram is detected (D100), PT is inserted at the next decision point at which the
  current phase has reached its 8 s minimum. After PT the sequence returns to the phase that was
  **interrupted**, which gets a fresh green.
- **Tunable parameters:** g_p and d_det (§6).

### 4c. MP+pTSP adapted

- **Pressure:** Max-Pressure in **headlink** mode (final configuration, `rl/max_pressure.py`;
  `rl/eval_study_d_run.py` label `ptsp_mg60_D100`), computed over the 4 vehicle phases with each
  phase's own links. At each decision point it takes the argmax over valid phases.
- **Greens:** the same min/max greens as above.
- **Tram:** proactive rule of `rl/mp_ptsp.py` with D = 100: while a tram is detected, select PT at
  the first valid decision. PT end follows the common rule (§2), then argmax again. The 60 s
  backstop also applies.
- **Tunable:** pressure mode ∈ {headlink, full} (`MaxPressureController(mode=…)`, PROTOCOL_MPFULL.md).

### 4d. Fixed-time (lower-bound reference only)

- P1 55 / P2 45 / P3 30 / P4 30 s, sequence P1→P2→P3→P4, no skipping.
- PT is inserted on tram detection (D100) at the next decision point after the current 8 s
  minimum, then the sequence resumes with the interrupted phase.
- **Not part of any hypothesis test.** It also serves as the σ reference policy (D5).

## 5. Scenarios and densities

- **Main:** U-turn variant program + demand from `rl/make_v2_demand.py` (unchanged).
- **Sensitivity:** `real_plan` program (U-turns red) **with U-turn trips removed** from each demand
  file. These are routes whose junction crossing uses a U-turn link: east 9, west 19. Removed per
  file: 12 / 24 / 36 at 1x / 2x / 3x (`REAL_PLAN_ANALYSIS.md` §7). Scheduled count = vehicles
  remaining in the file.
- **Densities: 1x, 2x, 3x.** 3x is flagged **"near saturation"** (the Baha phases reach X ≈ 1.0,
  `REAL_PLAN_ANALYSIS.md` §3). Every 3x number is reported with its gridlock-episode share (CLAUDE.md
  metric policy).
- No ambulances.

## 6. Tuning (validation only)

- **Validation set** (B-addendum §1): seeds **101/102** × windows 0809/1700 × densities 1.5x/2x
  = **8 episodes** per configuration, main scenario. No evaluation seed is ever used for tuning or
  selection.
- **Replica grid (12 configurations):** g_p ∈ {2, 3, 4, 5} s × d_det ∈ {20, 40, 60} m.
- **MP+pTSP-adapted grid (2 configurations):** mode ∈ {headlink, full}. D is fixed at 100 m (§3).
- **Selection rule for both baselines:** lowest validation mean car delay among configurations with
  **0 validation gridlocks**. Ties go to lower tram delay, then to the earliest in the grid order
  listed above. If none has 0 gridlocks, choose the fewest gridlocks, then the lowest car delay.
- **RL:** 5 training runs (seeds 4101–4105), each with its final model validated on the same 8
  episodes.
- **Budget statement:** validation episodes are replica 96, MP 16, RL 40 (+ 5 × 200 k training
  steps). The classical baselines' total tuning episodes (112) are of the same order as RL's
  validation budget plus its training (which RL needs and the baselines do not). This asymmetry is
  stated, not equalised.

## 7. Seeds

- Validation: **101, 102**, reused by design as in every earlier study.
- Evaluation: **10001–10020** (× windows 0809/1700 → n = 40 per cell).
- RL training seeds (SB3 seed and env RNG): **4101–4105**. The training env's demand-draw RNG is
  `default_rng(1000 + seed)` = 5101–5105, as in `rl/train_study_d.py:92`.
- σ probe demand seeds: **1 100 000–1 100 004**. Collapse probe: **1 100 005**. Training demand
  draws: **1 100 005–1 599 999**, disjoint from the old 500 000–999 999.

**Novelty check (run 2026-12-06 on main @ 9d7e2d8, script in Appendix A).** Output, verbatim:

```
CSV files with seed columns scanned: 28610 (28971 seed columns)
candidate seeds found in CSV seed columns: NONE
training-demand range 1100000-1599999 values found in CSV seed columns: NONE
text files scanned: 477; word-boundary hits for candidate seeds: 0
demand files with candidate seed or in training range: NONE
stated demand-seed ranges in code/protocols:
    ('rl/train_stage3b.py', 48, 'DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102')
    ('rl/train_stage3b.py', 50, '# 500000-500004 one per level, 08:00; 3600 steps). Fixed for all runs.')
    ('rl/train_stage4.py', 48, 'DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102')
    ('rl/train_stage4.py', 50, '# 500000-500004 one per level, 08:00; 3600 steps). Fixed for all runs.')
    ('rl/train_study_d.py', 52, 'DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102')
    ('rl/train_study_d.py', 54, '# 500000-500004 one per level, 08:00; 3600 steps). Fixed for all runs.')
    ('rl/train_stage3.py', 44, 'DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102')
    ('rl/train_allred_c.py', 52, 'DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102')
    ('rl/train_allred_c.py', 54, '# 500000-500004 one per level, 08:00; 3600 steps). Fixed for all runs.')
    ('rl/train_allred_b.py', 52, 'DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102')
    ('rl/train_allred_b.py', 54, '# 500000-500004 one per level, 08:00; 3600 steps). Fixed for all runs.')
    ('rl/analysis/test_green_only.py', 3, 'Validation seed 101 / training seed 500000 only; prints PASS/FAIL (no delay values).')
    ('rl/analysis/test_green_only.py', 112, 'dT,_,aT = rollout(3,"green_only",False,500000,model=model)       # cfg install (train)')
    ('rl/analysis/test_green_only.py', 113, 'dE,_,_  = rollout(3,"green_only",True,500000,actions=aT)          # param install (eval)')
    ('rl/analysis/d5_learning.py', 5, 'all_red_s=0 vs 3 (seed 500000, 2x, 0809), to check whether SIGMA=3.2080 is still a reasonable')
```

The candidates were 10001–10020 and 4101–4105 (every integer), and the range 1 100 000–1 599 999.
"CSV seed columns" means every column whose name contains "seed" in every CSV under `rl/` and
`replay/`. The text search covers `.py .md .yaml .yml .sh .json .txt .cfg .toml` files outside
`venv/` and `.git/`. **Result: none of the new seeds was used before.**

## 8. Metrics

- **Car mean delay:** junction-zone car control delay E3, `JunctionControlDelayTracker` with
  `JCD_FREE_SPD` (`rl/evaluation.py`, `rl/eval_v2net_c.py`). This is the primary car metric per the
  CLAUDE.md metric policy.
- **Tram mean delay:** same tracker, trams; incomplete trams are flushed at 3600 s
  (`rl/evaluation.py`).
- **Gridlock:** arrived cars < 0.9 × scheduled, where scheduled = the demand file's `<vehicle>`
  count (Definition A, `replay/SCHEDULED_COUNT_AUDIT.md`; `rl/eval_study_d_run.py:122`).
- **Safety**, under the overlay `--collision.check-junctions true --collision.action warn`
  (dynamics-identical, PROTOCOL_ALLRED_B.md):
  - normal-lane collisions, internal-lane collision warnings and teleports;
  - per-link signal checks on the 1 s state log: no G→r without yellow, no r→y, no two foes (request
    table ∪ TraCI internal foes, `rl/real_plan_prep/net_mapping.py`) green at once;
  - true min green ≥ 8 s except at episode end; max green respected;
  - Clopper–Pearson 95 % intervals on episode counts (`rl/analysis/study_d_test.py` `cp`).
- **Secondary:** total delay with its zone / elsewhere / unfinished / backlog decomposition
  (`rl/evaluation.py`); max queue per approach; max red time per approach (descriptive, because RL
  and MP are not sequence-bound).

## 9. Hypotheses and decision rule

- **Primary cells:** main scenario, densities **1x and 2x**, for each RL candidate c:
  - **H1:** c dominates the tuned replica. **H1-reverse:** the replica dominates c.
  - **H2:** c dominates tuned MP+pTSP-adapted. **H2-reverse:** MP+pTSP-adapted dominates c.
- **"X dominates Y"** means C1 ∧ C2 ∧ C3, with each condition reported **separately**
  (PROTOCOL_ALLRED_B.md; code `rl/analysis/study_d_test.py` `cond`):
  - **C1:** paired car-delay difference X − Y, CI upper bound < **+0.5 s**.
  - **C2:** paired tram-delay difference X − Y, CI upper bound < **0**.
  - **C3:** gridlock count X ≤ Y.
- **Pairing:** by (seed, window), n = 40. CI = paired t interval
  (`study_d_test.py` `paired`: mean ± t_{n−1}·sd/√n).
- **Correction:** Bonferroni over candidates. Confidence level **1 − 0.05/k** for k = number of RL
  candidates (k ≤ 3), exactly as the final configuration (`study_d_test.py` `LEVEL`). As in the
  final configuration, there is no further correction across densities or comparisons; this is
  stated next to every claim.
- **Comparison count:** k × 4 directions × 2 densities.
- **3x:** descriptive, with the gridlock share. Sensitivity scenario: the same tests reported as
  **secondary**. Fixed-time (4d): descriptive only.
- **Seed robustness:** per training seed, the H1/H2 condition outcomes on test, as a fraction of
  seed-windows (B protocol "seed robustness"). It is reported next to every claim.
- No reruns, parameter changes or model changes after seeing test results.

## 10. Determinism and platform

- The reference platform is **macOS arm64** (this machine), with the `rl/venv` stack recorded in
  `rl/requirements-lock.txt` (written in the compute-estimate commit).
- Any run on another platform (e.g. TRUBA Linux x86_64) must **first** reproduce the golden
  regression (821 / 20.65 / 8.73) and a determinism spot-check there. The spot-check is 3 fixed
  evaluation episodes of a classical controller on validation seeds, compared field by field
  against the macOS values.
- If either fails, results from that platform are not mixed with macOS results: the study then
  runs entirely on one platform, chosen before any test run, and the choice is recorded.

## 11. Failure criteria and unconditional reporting

**RL failure** is declared if any of the following holds:
- (i) no eligible RL candidate;
- (ii) no candidate passes H1 or H2 at any primary cell;
- (iii) H1-reverse or H2-reverse passes for every candidate at both primary densities.

Partial outcomes are reported per condition (C1/C2/C3) without an overall winner (Study D
interpretation rule).

**Reported regardless of outcome:**
- all 5 RL runs: learning curves, collapse/alternation flags, validation table and eligibility;
- the full tuning grids and selection;
- per-episode CSVs for every controller × scenario × density;
- every hypothesis with C1/C2/C3 separately;
- seed robustness;
- safety with Clopper–Pearson intervals;
- 3x gridlock share;
- total-delay decomposition;
- every deviation in §4a;
- every assumption in §2.

---

## Appendix A — seed-novelty check script (as run)

```python
"""Seed-novelty check for the real-plan study pre-registration (read-only)."""
import csv, glob, os, re, sys, gzip
REPO = sys.argv[1]
EVAL = list(range(10001, 10021)); TRAIN = list(range(4101, 4106)); DLO, DHI = 1_100_000, 1_599_999
cands = set(EVAL + TRAIN)
seen = set(); ncsv = 0; ncols = 0; range_hits = []
for f in glob.glob(f"{REPO}/rl/**/*.csv", recursive=True) + glob.glob(f"{REPO}/replay/**/*.csv", recursive=True):
    if "/venv/" in f: continue
    try:
        rd = csv.DictReader(open(f, newline="", errors="replace"))
        cols = [c for c in (rd.fieldnames or []) if c and "seed" in c.lower()]
        if not cols: continue
        ncsv += 1; ncols += len(cols)
        for r in rd:
            for c in cols:
                try: v = int(float(r[c]))
                except Exception: continue
                if v in cands: seen.add((v, f, c))
                if DLO <= v <= DHI: range_hits.append((v, f, c))
    except Exception: pass
pat = re.compile(r"(?<![\d.])(" + "|".join(str(s) for s in sorted(cands)) + r")(?![\d.])")
text_hits = []; nfiles = 0
exts = (".py", ".md", ".yaml", ".yml", ".sh", ".json", ".txt", ".cfg", ".toml")
for root, dirs, files in os.walk(REPO):
    if "/venv" in root or "/.git" in root or "__pycache__" in root: continue
    for fn in files:
        if not fn.endswith(exts): continue
        p = os.path.join(root, fn); nfiles += 1
        for i, ln in enumerate(open(p, errors="replace"), 1):
            for m in pat.finditer(ln):
                text_hits.append((m.group(1), os.path.relpath(p, REPO), i, ln.strip()[:110]))
fn_hits = [p for p in glob.glob(f"{REPO}/**/gen_*_*.rou.xml", recursive=True)
           if int(re.search(r"gen_[\d.]+_(\d+)", p).group(1)) in cands or DLO <= int(re.search(r"gen_[\d.]+_(\d+)", p).group(1)) <= DHI]
rng = [(os.path.relpath(p, REPO), i, ln.strip()[:110]) for p in glob.glob(f"{REPO}/rl/**/*.py", recursive=True) + glob.glob(f"{REPO}/rl/configs/*.md")
       if "/venv/" not in p for i, ln in enumerate(open(p, errors="replace"), 1) if re.search(r"DEMAND_SEED_(LO|HI)\s*=|500[ _,]?000", ln)]
print(f"CSV files with seed columns scanned: {ncsv} ({ncols} seed columns)")
print(f"candidate seeds found in CSV seed columns: {sorted(seen) or 'NONE'}")
print(f"training-demand range {DLO}-{DHI} values found in CSV seed columns: {range_hits[:5] or 'NONE'}")
print(f"text files scanned: {nfiles}; word-boundary hits for candidate seeds: {len(text_hits)}")
for h in text_hits: print("   HIT", h)
print(f"demand files with candidate seed or in training range: {fn_hits or 'NONE'}")
print("stated demand-seed ranges in code/protocols:")
for r in rng[:15]: print("   ", r)
```


---

## Amendment 1 (2026-12-06, before any implementation or run)

Committed together with the updated COMPUTE_ESTIMATE.md and nothing else, **before any code of this
study was written and before any run**. Items a–d and g amend or clarify the design. Item e is an
execution note. Item f is the compute update.

**a. RL training seeds: 5 → 16, seeds 4101–4116.**
- Reason 1: compute is much cheaper than first assumed (COMPUTE_ESTIMATE.md: about 18 core-hours for
  the 5-seed design).
- Reason 2: the earlier studies showed high seed-to-seed variance. Genuine tram service emerged in 1
  of 16 trainings before the explicit tram weight (PROTOCOL_STUDY_D.md, "Motivation": "Across the 16
  prior training runs only V3bmg60_s0 learned genuine tram service"). Five seeds are too few to
  support either a negative or a positive conclusion.
- Names: `RP_w30_s{4101..4116}`. The training-demand range rule is unchanged: demand draws from
  1 100 005–1 599 999 with env RNG `default_rng(1000 + seed)`, i.e. 5101–5116.
- Everything else in §4a (eligibility, at most 3 candidates, Bonferroni 1 − 0.05/k) is unchanged.
  Seed robustness (§9) is now reported over 16 seeds.
- Seed-novelty check for the 11 new seeds 4106–4116: same script as Appendix A with
  `EVAL = []; TRAIN = list(range(4106, 4117))`. Run on 2026-12-06 at commit ecae4c0. Output,
  verbatim:

```
CSV files with seed columns scanned: 28610 (28971 seed columns)
candidate seeds found in CSV seed columns: NONE
training-demand range 1100000-1599999 values found in CSV seed columns: NONE
text files scanned: 480; word-boundary hits for candidate seeds: 2
   HIT ('4106', 'rl/results/real_plan_study/PREREGISTRATION.md', 338, 'EVAL = list(range(10001, 10021)); TRAIN = list(range(4101, 4106)); DLO, DHI = 1_100_000, 1_599_999')
   HIT ('4112', 'rl/results/real_plan_prep/capacity_tables.md', 11, '| real | PT | 0.587 | 2114 | 514 | 4112 |')
demand files with candidate seed or in training range: NONE
stated demand-seed ranges in code/protocols:
    ('rl/train_stage3b.py', 48, 'DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102')
    ('rl/train_stage3b.py', 50, '# 500000-500004 one per level, 08:00; 3600 steps). Fixed for all runs.')
    ('rl/train_stage4.py', 48, 'DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102')
    ('rl/train_stage4.py', 50, '# 500000-500004 one per level, 08:00; 3600 steps). Fixed for all runs.')
    ('rl/train_study_d.py', 52, 'DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102')
    ('rl/train_study_d.py', 54, '# 500000-500004 one per level, 08:00; 3600 steps). Fixed for all runs.')
    ('rl/train_stage3.py', 44, 'DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102')
    ('rl/train_allred_c.py', 52, 'DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102')
    ('rl/train_allred_c.py', 54, '# 500000-500004 one per level, 08:00; 3600 steps). Fixed for all runs.')
    ('rl/train_allred_b.py', 52, 'DEMAND_SEED_LO, DEMAND_SEED_HI = 500_000, 999_999   # disjoint from 42-51, 101, 102')
    ('rl/train_allred_b.py', 54, '# 500000-500004 one per level, 08:00; 3600 steps). Fixed for all runs.')
    ('rl/analysis/test_green_only.py', 3, 'Validation seed 101 / training seed 500000 only; prints PASS/FAIL (no delay values).')
    ('rl/analysis/test_green_only.py', 112, 'dT,_,aT = rollout(3,"green_only",False,500000,model=model)       # cfg install (train)')
    ('rl/analysis/test_green_only.py', 113, 'dE,_,_  = rollout(3,"green_only",True,500000,actions=aT)          # param install (eval)')
    ('rl/analysis/d5_learning.py', 5, 'all_red_s=0 vs 3 (seed 500000, 2x, 0809), to check whether SIGMA=3.2080 is still a reasonable')
```

- Both text hits are **not seed uses**. "4106" is the exclusive upper bound of `range(4101, 4106)`
  in this document's own Appendix A script. "4112" is a green-seconds total in the capacity-check
  table (`capacity_tables.md`, column "green s used"). No new seed appears in any CSV seed column or
  demand file. **Result: 4106–4116 were not used before.**

**b. The 60 s tram-wait force is a shared safety net, applied identically to ALL controllers** (RL,
municipal replica, MP+pTSP-adapted, fixed-time).
- Counter: one counter per tram, advanced every simulated second while the tram is within 12 m of
  its stop line and below 0.1 m/s, and reset when it leaves that state. The 12 m and 0.1 m/s values
  are the existing `tram_max_stopline_wait` definition.
- Trigger: counter ≥ 60 s. Then PT is the only valid choice at the next decision point that
  respects the current phase's minimum green.
- Implemented once, in the shared scheduler, not inside individual controllers.
- Its **firing count per controller** (episodes and total firings) will be reported in validation
  and test.

**c. Limitation (decision granularity).** All controllers decide at second 8 of a green and then
every 5 s (§2). A real actuated controller typically extends in gap-out steps of roughly 3 s, so the
5 s granularity may slightly handicap the municipal replica. It was chosen so that decision timing
is identical across controllers. Reported as a limitation of the replica.

**d. Note for the thesis (semantic change).** The tram-wait counter advances **every simulated
second**. In the final configuration it advanced by delta_time once per decision step
(PROTOCOL_ALLRED_C_ADDENDUM C2), which could undercount by ≤ 1 s per switch step. This is a semantic
change from the final configuration, applied to all controllers (b).

**e. Execution note (not a methodological change).** Runs use at most 4 parallel worker processes
(environment variable MAX_WORKERS, default 4), because the reference machine is a fanless laptop.
Results must not depend on the worker count. This is verified before tuning: the same batch run with
MAX_WORKERS=1 and MAX_WORKERS=4 must give identical outputs.

**f. Compute.** COMPUTE_ESTIMATE.md is updated with the 16-seed totals (section "Amendment 1 update").

**g. Clarification of §6 (tuning densities).** Baseline selection stays on the pre-registered
8-episode validation set (seeds 101/102 × windows 0809/1700 × densities 1.5x/2x). The tuning grids
are **additionally** run at 1x, 2.5x and 3x on the same validation seeds and windows. These results
are **descriptive only** and never enter the selection.


---

## Amendment 2 (2026-12-06, before any full training or evaluation)

Committed together with Amendment 3 and the updated COMPUTE_ESTIMATE.md, and nothing else, **before
any Phase B training run and before any evaluation episode on seeds 10001–10020**. At this point
only Phase A exists: verification, baseline tuning on validation seeds 101/102, the σ probe and a
10 000-step smoke training (NOT FOR ANALYSIS).

**a. Information parity (limitation, kept).**
- MP headlink reads the **head vehicle's next movement** (`pressure.lane_demands` → `_head_link`),
  and every controller's upstream-zone counts use **vehicle routes** (`rp_detectors.zone_count`,
  `pressure.lane_demands`: an upstream vehicle counts only if its route continues onto the
  approach). A real loop detector can observe neither.
- Accepted as a limitation and kept, for continuity with the final configuration (whose RL
  observation and MP used the same zone definition, §3).
- Rationale: under the real plan each approach has its own phase (P1–P4), so all movements of an
  approach are green together; movement-level information has little control value.
- Quantified by a **DESCRIPTIVE** approach-level-only MP variant (`mp:approach`): a phase's score is
  the number of vehicles on its own car approach lanes within 200 m of the stop line (lane
  positions only: no movement, no head link, no route, no upstream edges, no outgoing counts); same
  proactive tram rule, schedule and masks as `mp:headlink`. Run on validation seeds 101/102 ×
  windows 0809/1700 at 1x, 1.5x, 2x, 2.5x and 3x (20 episodes), compared with the stored
  `mp:headlink` tuning episodes on the same seeds. Reported in TUNING.md "Amendment 2a
  descriptive". **Selection and frozen parameters are unchanged** (`frozen_baselines.yaml`).

**b. Exploration: two training arms.**
- Finding: in the final configuration the action mask overrides SB3's ε-greedy prediction.
  SB3 `OffPolicyAlgorithm._sample_action` calls `self.predict(obs, deterministic=False)` after
  warm-up, and SB3 `DQN.predict` is where ε-greedy lives; `MaskedDQN.predict`
  (`rl/masked_dqn.py`) and `RPMaskedDQN.predict` (`rl/real_plan_study/rp_masked_dqn.py`) replace it
  with a masked argmax and never read `exploration_rate`. So after the 1 000 random warm-up steps
  (`learning_starts`) the agent never explores, and the ε schedule has no effect.
- Two arms, same 16 seeds 4101–4116, **paired by seed**:
  - **PRIMARY `eps` — masked ε-greedy.** After warm-up, at every action choice during training:
    with probability ε the action is drawn **uniformly among the currently valid actions** (the
    scheduler's exact mask); otherwise argmax Q over valid actions (unchanged). ε follows the final
    configuration's schedule exactly as configured: `exploration_initial_eps=1.0`,
    `exploration_final_eps=0.05`, `exploration_fraction=0.1` (`rl/train_study_d.py:252–258`;
    `rp_train.py` `HYPER`), i.e. SB3's linear schedule ε = 1.0 − 0.95 · t / 20 000 for timestep
    t < 20 000 of a 200 000-step run, then 0.05. The warm-up (first 1 000 steps, unmasked uniform
    actions, invalid ones replaced by the environment) is unchanged. Evaluation is greedy
    (`deterministic=True`) in both arms.
  - **SECONDARY `faithful` — exact final-configuration behaviour** (`rp_train.py` as in Phase A,
    the default `--arm faithful`).
  - Everything else (hyperparameters, σ, reward, observation, mask, demand range, checkpoints,
    200 000 steps) is identical between arms.
- **Hypothesis tests and the dominance decision use the PRIMARY arm only.** Comparisons: for each
  primary-arm candidate c (k ≤ 3, §4a), H1, H1-reverse, H2, H2-reverse at main 1x and 2x =
  k × 4 × 2 comparisons; confidence level 1 − 0.05/k (Bonferroni over candidates, §9, unchanged);
  failure criteria §11 apply to the primary arm.
- The **secondary arm** gets the same statistics (eligibility, candidates, H1/H2 with C1/C2/C3,
  seed robustness, safety), **reported descriptively only**; it never enters the decision. The
  paired primary − secondary difference per seed is reported descriptively.

**c. RL model selection and aggregation.**
- Already defined in PREREGISTRATION §4a and kept: the model of each run is its **final model at
  200 000 steps** (§4a "Training length"); intermediate checkpoints are only used by the collapse
  probe (D10). Eligibility and at most 3 candidates by the validation rule of §4a
  ("Eligibility and candidate selection"); seed robustness over all seeds (§9, Amendment 1 a);
  all runs reported (§11).
- Clarified for two arms: eligibility and candidate selection are applied **within each arm**
  (an arm's candidates are chosen among its own 16 models plus the two tuned baselines, on
  validation only). **All 16 models of each arm** are evaluated on the test seeds and enter the
  per-arm seed-robustness fractions and per-model tables. No checkpoint other than the final one,
  no test-based or best-seed picking.

**d. Training-health check (diagnostics only, never used for selection or exclusion).**
- Every trained model (32) on validation seeds 101/102, window 0809, main scenario, densities
  1x/2x/3x = 32 × 2 × 3 = **192 episodes**, plus the frozen baselines (replica:3:20, mp:headlink,
  fixed-time) on the same 6 cells = **18 episodes**; 210 in total.
- Flags per model: collapse (the D10 rule — one action is the unmasked argmax in ≥ 95 % of
  decisions — applied to the health-check decisions), never selecting PT when PT is valid without
  the 60 s force (tram detected), any 60 s force firing, any gridlock.
- Written to `TRAINING_HEALTH.md`. It does not change eligibility (§4a), candidates or any
  decision.

## Amendment 3 (2026-12-06) — execution platform

- **All Phase B trainings, the training-health check and all Phase C evaluation episodes (RL and
  baselines) run on Kaggle** CPU notebooks: x86_64, Python 3.12.12 venv built from
  `rl/requirements-lock.txt` by `rl/cloud/kaggle_bootstrap.sh`, eclipse-sumo 1.27.1, torch
  2.14.0+cpu. They are never mixed with Mac runs. This replaces §10's macOS reference platform for
  Phases B and C.
- Evidence: platform check, branch `kaggle-runs` @ eb9096e (`rl/results/platform_check/kaggle/`).
  Golden, the 20 verification episodes and the 112 tuning-selection episodes are byte-identical to
  the Mac, and the frozen selection reproduces. So the Mac-tuned frozen parameters
  (`frozen_baselines.yaml`) remain valid.
- RL training differs from the Mac at float level once gradient updates start (first difference:
  one td_loss value, 1 float32 ulp, at ≈ 1 900 steps; max |Δ parameter| 1.4e-1 after 10 000 steps;
  different CPU architecture and kernels). Therefore all study models must come from one platform.
- Kaggle self-determinism (`rl/cloud/KAGGLE_DETERMINISM.md`): **SELF_DETERMINISTIC** with the
  current settings (`torch.set_num_threads(1)` in `rp_train.py`; no other determinism setting). The
  Kaggle smoke run and 4 concurrent Kaggle copies have identical training logs (26/26 rows incl.
  full-precision loss). Their model hashes were not recorded, so every Phase B lane session starts
  with a determinism gate (two concurrent smoke runs, compared with each other and with the Kaggle
  reference built from eb9096e, by log rows and policy-parameter hashes); a lane whose gate fails
  does not train. **No Kaggle-only determinism setting** is used.
- An incomplete training run is discarded and re-run from scratch in a later session (no
  cross-session resume).
- The Phase A smoke run on the Mac remains a pipeline check only.

## Amendment 2a addendum (2026-12-07, descriptive; no decision rule changes)

Written after Phase B training and the training-health check, **before any Phase C evaluation
episode (seeds 10001–10020 untouched)**. It records a result and a caveat; selection, eligibility,
frozen parameters and hypotheses are unchanged.

**Result** (TUNING.md "Amendment 2a descriptive", validation seeds 101/102 × windows 0809/1700,
4 episodes per cell). The approach-level-only MP variant (`mp:approach`) is within about ±1–2 s
car delay per episode of `mp:headlink` at 1x–2.5x (0 gridlocks in both). At **3x** it gridlocks in
**4/4** episodes (car 186.13 s) while `mp:headlink` gridlocks in **0/4** (car 72.67 s); paired car
difference +113.46 s [+26.93, +294.75]. Movement / route information therefore barely matters up
to 2.5x, but near saturation `mp:headlink` uses information that matters.

**What the RL observation contains** (`rp_detectors.DetectorInterface.rl_observation`, 31 dims,
§4a D3; `tls_env.ZoneFeatureComputer`):
- [7–13] density and [14–20] queue per car approach **lane** (7 lanes, `per_lane_density_queue`:
  `lane.getLastStepVehicleNumber` / `getLastStepHaltingNumber` over the whole lane, normalised by
  lane capacity). Lane-level counts only: **no head-vehicle next movement, no per-movement
  counts** (on Meltem the lane index implicitly carries the lane's permitted movements; on the
  one-lane Baha approaches every movement shares one lane).
- [21–24] Baha N/S upstream density and queue (`upstream_density_queue`): vehicles on the
  upstream zone edges are counted **only if their route continues onto the approach edge**
  (`vehicle.getRoute`). So the RL **does use route information**, but only as this aggregate
  route filter for the two short Baha approaches; it never sees any vehicle's next movement.
- No outgoing-lane features (`obs_outgoing` off), no vehicles beyond the 200 m zone.
- `mp:headlink` additionally reads each lane's **head vehicle's next link** (`pressure._head_link`,
  via its route) and assigns the lane's count to the phase serving that link. **The RL does not
  observe next-movement information.**

**Caveat (binding for reporting).** If the RL loses to `mp:headlink` at 3x (or at any density near
saturation), this must be reported together with an **information-parity caveat**: near saturation
`mp:headlink` has head-vehicle next-movement information that the RL observation lacks, and the
approach-level MP shows that this information can decide between gridlock and no gridlock there.
No hypothesis, comparison or decision rule changes.

## Amendment 3 addendum (2026-12-07) — CPU record

- **Every Phase B training ran on `Intel(R) Xeon(R) CPU @ 2.20GHz`** (4 logical CPUs): all 32
  `phase_b/<run>/summary.json` files on branch `kaggle-runs` record it (lane 0 session
  20261206-153029: 11 runs; lane 1 session 20261206-144333: 11 runs; lane 2 session
  20261206-144344: 10 runs; all at code head 7add2c8).
- The **first lane-0 session (20261206-144323) landed on `AMD EPYC 7B12`** and was rejected by the
  determinism gate before any training (`kaggle-runs` commit **bacd3bd** "phase B gate lane 0/3:
  FAIL": the two concurrent smoke copies agreed with each other, but differed from the Kaggle
  reference at log row 6, td_loss 3.273780584335327 vs 3.273780345916748, and in all policy
  hashes). The gates of the sessions that trained all PASSED on Intel Xeon: lane 2 **2aa5f13**,
  lane 1 **d78544c**, lane 0 (re-run session) **8a31846**.
- **Training-health check session (commit ac1dafe): CPU unknown.** It was not recorded in any
  artefact pushed to `kaggle-runs` (`phase_b/health/` holds only TRAINING_HEALTH.md,
  health_episodes.csv and health_models.csv; the stage's session log stays on the Kaggle machine).
  The health check is inference-only (no gradient updates) and diagnostic only (Amendment 2 d); it
  never enters selection or any decision.
- **Requirement for Phase C:** every Phase C session must record its CPU model in a pushed
  artefact and verify `Intel(R) Xeon(R) CPU @ 2.20GHz` (the Phase B training CPU) **before** running
  any episode; a session on another CPU runs nothing and is restarted.

---

## Amendment 4 (2026-12-07) — design v2, after the Phase B v1 health check and diagnosis, before any use of evaluation seeds

Committed together with the updated COMPUTE_ESTIMATE.md and nothing else, **before any v2 code is
written and before any v2 run**. Evaluation seeds 10001–10020 have not been used by any run of this
study.

**A. Disclosure.**
- **Phase B v1 health check** (Amendment 2 d; branch `kaggle-runs`, commit ac1dafe,
  `phase_b/health/TRAINING_HEALTH.md`; validation seeds 101/102 × 1x/2x/3x, window 0809):
  - RL: **164 / 192 episodes gridlocked** (eps arm 70 / 96: 1x 20, 2x 22, 3x 28; faithful arm
    94 / 96: 1x 30, 2x 32, 3x 32). Models with ≥ 1 gridlock: 30 / 32 (the two without: eps_4101,
    eps_4110). Collapsed (raw-argmax D10 rule) 8 / 32; never PT when detected 3 / 32; with 60 s
    force firings 7 / 32.
  - Frozen baselines (replica:3:20, mp:headlink, fixed): **0 / 18** gridlocked; car E3 means
    26.46 / 37.27 / 70.80 s.
- **Diagnosis:** `diagnosis/DIAGNOSIS.md`, commit **1d97260**. No code bug. Design flaw: nothing
  stopped the RL from starving a one-lane Baha approach (starving P3 locks the network through exit
  `336112873#8` → `91763930#1`), the baselines cycle or serve by construction, the lock forms outside
  what the observation and reward can see (Baha features at the clip in 81–90 % of decisions;
  insertion backlog invisible; the exit-lane `out` term rises when vehicles are stuck), and
  deadlocked training episodes fill 71 % (eps) / 98 % (faithful) of the replay buffer.
- **The 32 v1 models are retained unchanged** (`kaggle-runs`, `phase_b/`). In Phase C they are
  evaluated **descriptively only**, labelled **"v1: unconstrained 5-action design"**, and never
  enter eligibility, candidate selection or any decision test.
- **Pre-check that shaped item B (disclosed).** Before this amendment was committed, a read-only
  shadow run of the unchanged v1 code (validation seeds 101/102 only: the 112-episode tuning
  selection set and the 18 health baseline episodes) counted the decision points at which the
  max-red rule below *would* have restricted the mask. It would have changed the frozen baselines
  (actions differ in 6/6 fixed-time, 10/14 mp:headlink and 2/14 replica:3:20 episodes), because the
  fixed-time and replica give the PT-interrupted phase a fresh green and MP is not sequence-bound.
  The user therefore decided that max-red restricts the **RL only** (item B). R_p was not changed.

**B. Max-red service guarantee — RL action set only.**
- Rationale. Each baseline already has a structural service guarantee: the municipal replica by its
  fixed sequence P1→P4 (with demand-based skipping), fixed-time by its cycle, MP by pressure (a
  phase with a growing queue gains pressure). The v1 RL had none, and every cycling policy in D6
  was gridlock-free. Max-red gives the RL an equivalent guarantee. It **only restricts the RL's
  action set**; it never writes the signal and adds no information.
- Definitions, for each vehicle phase p ∈ {P1, P2, P3, P4}:
  - **r_p** = seconds since the end of p's last green (its following yellow and all-red included,
    i.e. counted from the decision that switched away from p). A phase not yet served in the episode
    counts from t = 0 (P1 is green at t = 0, so r_P1 starts at its first switch).
  - **R_p** = Σ over the other vehicle phases q of (max green_q + 6 s) + (PT cap 30 s + 6 s), with
    max green 55/45/30/30 s (§2) and 6 s = yellow 3 + all-red 3:
    - **R_P1** = (45+6) + (30+6) + (30+6) + 36 = **159 s**
    - **R_P2** = (55+6) + (30+6) + (30+6) + 36 = **169 s**
    - **R_P3** = (55+6) + (45+6) + (30+6) + 36 = **184 s**
    - **R_P4** = (55+6) + (45+6) + (30+6) + 36 = **184 s**
  - **Demand** = at least one vehicle in p's approach zone on the shared detector interface
    (`DetectorInterface.phase_demand(p) > 0`, the 200 m zone count already used by the replica's
    skip rule).
- Rule. At a decision point (never before 8 s of green, so minimum green is respected), p is
  **overdue** if p is not the current phase, r_p ≥ R_p and p has demand. If any phase is overdue,
  the RL mask allows only the overdue phase with the largest r_p − R_p (ties → lower phase index).
- Precedence: the shared 60 s tram force (Amendment 1 b) first; max-red applies only when the force
  does not restrict the mask at that decision point. Phases without detected demand are never forced.
- **Firing** = a decision point at which max-red restricted the RL mask. Counted per episode
  (`maxred_firings`) and per phase.
- **Baselines (descriptive).** The same r_p / R_p / demand state is computed for every controller in
  **shadow mode**: it never changes the mask of a baseline. Per episode, the shadow counts are the
  decision points at which max-red *would* have fired and those at which the baseline's action
  differed from the forced phase. They are reported descriptively in the v2 health check and in
  Phase C. **Baselines keep `frozen_baselines.yaml` and must remain byte-identical to v1** (every v1
  output field and the green log), verified before any training (tests, item J).
- **Limitation (declared).** The guarantee is asymmetric: the RL gets max-red, the baselines keep
  their own structural guarantees, which can leave a phase red for longer than R_p (pre-check
  above). Every RL-vs-baseline comparison is reported with this caveat.
- Consequences for the RL implementation (the RL must act and learn under the mask it is actually
  given; max-red depends on r_p, which is not in the observation):
  - training greedy actions use the scheduler's exact mask (v1 used the observation-derived mask,
    which cannot see max-red);
  - the replay buffer stores the **executed** action (after any replacement of an invalid warm-up
    action) and the **exact mask of the next state**, and the bootstrap target maximises over the
    actions valid under that stored mask (v1: the observation-derived mask of s'). This also removes
    the v1 PT re-lock-guard approximation (VERIFICATION.md) for v2;
  - the SB3 warm-up (first 1 000 steps, uniform over all 5 actions, invalid actions replaced by the
    environment) is unchanged.

**C. Observation scaling (same information, new scale).** No new sensor and no new feature: the
31-dimensional layout, the vehicles counted by each feature, and the phase / elapsed / tram
features [0–6], [25–30] are unchanged. Every count/occupancy feature is divided by the **jam
capacity of its detection zone** (zone length / 7.5 m per vehicle, per lane) and clipped at 1:
- [7–13] lane density and [14–20] lane queue (one feature per car approach lane; counted: vehicles
  / halting vehicles on that lane). Detection zone = the §3 sensing zone of 200 m per lane, so the
  normaliser is 200 / 7.5 = **26.667** for every lane.
  - Old: lane length / (2.5 m + mean length of the vehicles on the lane), ≥ 1. With the
    passenger-only demand (5 m) this is lane length / 7.5: Baha N `336112873#4_0` **7.853**,
    Meltem E `91763916#5_{0,1,2}` **19.403**, Baha S `91763930#2_0` **17.343**, Meltem W
    `963338738#0_{0,1}` **27.765**.
- [21–22] Baha N upstream density / queue (counted: vehicles on the upstream zone edges whose route
  continues onto the approach, unchanged). Detection zone = the counted region of the three
  one-lane upstream edges (`336112873#3` 120.0 m, `91763900#0` from 55.1 m = 148.59 m,
  `91763930#6` 58.68 m; total 327.27 m): **43.636**. Old: (200 − 58.9) / 7.5 = **18.813**.
- [23–24] Baha S upstream density / queue: counted region `336128150` from 42.5 m = 69.93 m +
  `91763930#1` 11.36 m = 81.29 m: **10.839**. Old: (200 − 130.1) / 7.5 = **9.320**.
- (Lengths from `sumo/v2s/osm.net.xml.gz`; the implementation reads them from the network at run
  time.) Note: a lane cannot hold more vehicles than its own jam capacity, so beyond a full lane the
  information comes only from the upstream features; the rescale removes the clip of the per-lane
  features but adds no sensing beyond the 200 m zone.

**D. Reward v2.**
- Removed: the exit-lane term `out` (vehicles within 200 m downstream on the departure lanes; it
  rose when vehicles were stuck on a blocked exit, D4 finding 3).
- Added: the **insertion backlog** B = number of cars scheduled but not yet inserted
  (`traci.simulation.getPendingVehicles()`, trams excluded), each weighted like one halting vehicle
  on an approach lane (weight 1, as each vehicle in the `in` count).
- **Full v2 reward** (sampled once at the end of each decision step, as v1):

  r = [ − in − B − (w − 1) · n_tram ] / σ_v2, with w = 30 (unchanged)

  where `in` = vehicles (cars and trams) within 200 m upstream of the stop lines (v1 definition,
  `ZoneFeatureComputer._incoming_zone_count(200)`), n_tram = trams within 200 m upstream
  (`tram_zone_count(200)`). (v1: r = [out − in − (w − 1) · n_tram] / σ.)
- **σ_v2** is re-derived with the pre-registered probe procedure (§4a D5): pooled std (ddof 1) of
  the raw v2 per-step reward over the 5 probe episodes (1x–3x, demand seeds 1 100 000–1 100 004,
  window 0809, main scenario, 3600 s) under the **fixed-time controller as frozen** (no max-red; its
  trajectory is identical to v1, only the reward differs). Written to `sigma_v2.json`.

**E. Training-only deadlock termination.**
- At the end of every training decision step: if **no car has arrived for ≥ 300 s** (since the last
  car arrival, or since t = 0 if none) **and** cars in the network + insertion backlog ≥ **20**, the
  episode ends as **terminal** (`terminated=True`: no bootstrap).
  - Cars, not trams: trams run on their own track and keep arriving during a car lock, so counting
    them would hide the lock.
- The terminal step's reward = its normal reward r_T **plus a penalty r_T × n_rem**, where n_rem =
  ⌈(3600 − t) / 5⌉ = the number of remaining decision steps if every remaining step were a 5 s
  hold (the shortest step).
- Logged per training episode: terminated flag, end time, backlog and max-red firings.
- **Evaluation episodes (validation, health, Phase C) are never terminated early.**

**F. Training.** Arms **eps** (primary) and **faithful** (secondary), as Amendment 2 b; the same 16
seeds 4101–4116; the same hyperparameters (§4a), the same training-demand range and the same
200 000-step budget as v1. Kaggle **Intel(R) Xeon(R) CPU @ 2.20GHz** only (each training session
verifies the CPU before anything else; a session on another CPU runs nothing). Outputs under
`phase_b_v2/`. v2 is selected by an explicit design flag (`--design v2`); v1 code paths remain the
default and stay reproducible.

**G. No iteration.** v2 is the **final design**. After this amendment, changes are allowed only to
fix demonstrable implementation bugs, each documented with its evidence. The design is never tuned
on validation, health or pilot results. **Phase C runs on the v2 models whatever their health
results.**

**H. Health check v2 (diagnostic only).** The same 210 episodes (32 v2 models × seeds 101/102 ×
1x/2x/3x, window 0809, main + the 18 frozen-baseline episodes). The **collapsed** flag is redefined
on **executed** actions (after the mask): one executed action in ≥ 95 % of the model's decisions;
the raw-argmax share is still reported. Added: RL max-red firings per model and phase; baselines'
shadow max-red counts. The CPU is recorded and verified. It is never used for selection,
eligibility or exclusion. (The per-run D10 collapse probe records both shares; the §4a eligibility
rule itself is not changed by this amendment.)

**I. Phase C.** Evaluation seeds 10001–10020 for the v2 models of both arms, the frozen baselines
(with shadow max-red counts) and the 32 v1 models (descriptive, item A). Kaggle Intel only, the CPU
recorded and verified in every session before any episode (Amendment 3 addendum). Decision tests
(§9, Amendment 2 b) use the v2 primary arm only.

**J. Pre-training tests (before any Kaggle v2 run; validation seeds 101/102 and training seeds only).**
Max-red unit tests and the D6 skip policies under v2; baseline byte-identity (the 112-episode
tuning selection set and the 18 health baseline episodes, max-red never enforced for them); reward
checks (D4 branching states: Spearman of the discounted reward return vs true waiting, v1 vs v2;
exit spillback no longer raises the reward; backlog lowers it); observation clip fractions v1 vs
v2; deadlock-termination unit and scripted tests; σ_v2; determinism (same seed twice, 1 vs 4
workers) and kill-and-resume equality for both arms. Reported in `PHASE_B_V2_TESTS.md`. Any failure
stops the study before Kaggle.

**K. Mac pilot (declared here; pipeline check only).** One eps v2 training (seed 4101, 50 000
steps) on the Mac and its evaluation on validation seed 101 at 1x/2x/3x, labelled "PILOT — pipeline
check, not a study result". It is never pooled with Kaggle results, and by item G no design
parameter may change because of it; only a demonstrable implementation bug may be fixed (documented,
affected tests re-run).

## Amendment 4 corrigendum (2026-12-07, before any v2 training run)

Committed alone, after the STEP 3 deadlock-termination test (commit f593e7c, `PHASE_B_V2_TESTS.md`)
and before any v2 training run. Evaluation seeds 10001–10020 remain unused.

1. **Amendment 4 E (training-only deadlock termination) is WITHDRAWN.**
   - Evidence: in a scripted locked v2 training episode (Meltem-only policy, max-red disabled for the
     test; 256/731 arrived, backlog 212) cars kept arriving on movements that avoid the blocked exit
     (longest gap between car arrivals 137 s), so the pre-registered trigger "no car arrival for
     ≥ 300 s" never fired (`phase_b_v2_tests/deadlock.json`, `deadlock_arrival_gaps.json`).
   - Rationale: the max-red guarantee (B) already prevents the starvation lock (the scripted skip-P3
     and skip-P3+P4 policies no longer gridlock under v2: 455/483 and 449/483 arrived), and the v2
     reward (D) penalises the insertion backlog. Redesigning the trigger after seeing a test result
     would be design tuning, which Amendment 4 G excludes.
   - Implementation: the termination code is kept but disabled (flag, default off). All v2 training
     episodes run to 3 600 s with truncation and bootstrap, as v1.
   - The deadlock-termination test is marked **"N/A — E withdrawn"**; its log is kept as the evidence
     for this withdrawal.
   - Training-episode gridlock rates and backlog are logged and reported **descriptively** in the v2
     health check.
2. **D10 collapse rule for v2 = EXECUTED actions.** For the v2 models, the collapse flag of the §4a D10
   probe (and therefore v2 Phase C eligibility, "not collapsed") is: one **executed** action (after the
   mask) in ≥ 95 % of the probe decisions, consistent with Amendment 4 H. Rationale: the raw argmax often
   points at PT while PT is masked out, so it does not describe behaviour (v1 example: eps_4101 was
   flagged collapsed with 0 health gridlocks). The raw-argmax share is reported descriptively. The v1
   models keep the original raw-argmax definition in the descriptive v1 report.

## Amendment 5 (2026-12-09) — exploratory follow-up "v3" (NOT confirmatory)

**Status: exploratory, hypothesis-generating only.** v3 was designed **after** the Phase C results were
known: the select stage gave k_eps = 0 and k_faithful = 0, so RL failure criterion (i) is met
(`phase_c/RESULTS_PHASE_C.md`). Because v3 is designed after seeing those results, **nothing v3 produces
can overturn, qualify or re-open the Phase C verdict** ("no eligible RL candidate"), and no v3 result may
be presented as a confirmatory test of §9. This amendment changes no earlier section, amendment, protocol,
job list, model or result. It is committed alone, before any v3 code exists. **v3 is reported whatever
its outcome.**

### 5.1 Motivation (post hoc)

The study author's reading of the Phase C outputs at ≥ 2x demand: when the RL-only max-red rule
(Amendment 4 B; R_P1..R_P4 = 159 / 169 / 184 / 184 s) forces service of a starved phase, that phase only
gets the 8 s minimum green before the agent may switch away again. The queue is not cleared and the
one-lane exit `336112873#8` locks (the mechanism of DIAGNOSIS.md D3). **Limit of the evidence:** the
committed Phase C outputs do not record which greens were started by the max-red rule (the green logs
have no "forced" flag, and the max-red events are only counted per episode). The mechanism therefore
cannot be checked from committed data alone. 8 s greens are common for every controller (in the Phase C
green logs at main 2x, 58–72 % of the replica's vehicle-phase greens and 64–75 % of the v2 eps greens
last exactly 8 s). v3 records forced greens explicitly (5.6), so the mechanism becomes measurable.

### 5.2 The single change vs v2: actuated forced green

Everything is as in v2 (Amendment 4 + corrigendum), except what happens **after** the max-red rule has
forced a phase.

- **v2 (unchanged reference):** the max-red rule restricts the mask to the overdue phase p. The agent's
  switch to p runs yellow 3 s + all-red 3 s, then green p. At p's first decision point (8 s) the
  ordinary mask returns, so the agent may end p after the 8 s minimum.
- **v3:** a green of p that was **started by an enforced max-red restriction** (a "forced green") is
  **actuated**:
  1. It starts like any green (yellow 3 s + all-red 3 s, then green p). The first decision point comes
     after the 8 s minimum green. The decision schedule is unchanged (8 s, then every 5 s; the last step
     is shortened so the green ends exactly at max green).
  2. At every decision point of the forced green, the **extension test of the municipal replica** is
     applied, with the **same code and the same frozen parameters** as the `replica:3:20` baseline
     (`rp_controllers.MunicipalReplica`; `frozen_baselines.yaml`: g_p = **3 s**, d_det = **20 m**).
     The test is: extend iff a vehicle crossed one of p's virtual point detectors 20 m upstream of
     the stop line within the last 3 s (`DetectorInterface.seconds_since_crossing(p, 20) < 3`), and
     elapsed < max green of p. No new parameter is introduced.
  3. **Extension:** the mask becomes {hold p} only. Every other action is masked, PT included. The
     agent's (forced) hold is executed and recorded as an executed action, exactly like a max-red
     forced step in v2.
  4. **End of the forced actuation:** at the first decision point where the test fails — gap-out, or
     max green reached (P1 **55** / P2 **45** / P3 **30** / P4 **30 s**, where hold is invalid as in
     v2) — the forced actuation ends. **Normal control resumes** at that same decision point with the
     ordinary v2 mask (every v2 rule, including max-red for another overdue phase, the 60 s tram force
     and PT availability).
- **Precedence:** 60 s tram force (Amendment 1 b) > forced-green extension > max-red selection of
  another overdue phase.
  - If the 60 s force restricts the mask during a forced green, the force mask applies unchanged, and
    the forced actuation ends when p's green ends.
  - While an extension holds p, the max-red rule is not applied to another phase. It is evaluated
    again at the decision point where the extension ends. The thresholds R_p already budget every other
    phase's full max green + 6 s, and the extension never exceeds p's max green.
- **Unchanged:** the PT cap (30 s) and all PT rules. PT is never a max-red phase, so it is never
  extended by this rule. Greens the agent chooses freely are ordinary v2 greens.
- **Sensing:** the extension test reads the replica's 20 m virtual point detectors, so the v3 RL
  episode registers that detector distance (the v2 RL episode had none). This is pre-registered
  replica sensing (§3). It feeds only the scheduler rule, never the agent. The agent's observation
  (31 features, v2 scaling) is unchanged and does not include the forced-green state.

**Everything else identical to v2:**
- phases P1–P4 + PT; yellow 3 s + all-red 3 s; min/max greens; the 60 s tram force and the PT
  re-lock guard;
- the max-red thresholds R_p = 159 / 169 / 184 / 184 s and their demand condition;
- the v2 observation;
- the v2 reward r = (−in − backlog − 29·n_tram)/σ_v2 with **σ_v2 = 12.9444** (`sigma_v2.json`). It is
  not re-derived: the σ probe runs the fixed-time controller without max-red, where a forced green
  never occurs, so the procedure would give the same value;
- the network and the training demand range;
- the DQN hyperparameters (§4a), **200 000 steps**, checkpoints every 10 000;
- the masked replay target and the executed-action replay buffer (Amendment 4 B);
- deadlock termination off (corrigendum 1);
- the **D10 collapse rule on executed actions** (corrigendum 2), with the probe episode run under the
  v3 mask.

**Baselines are byte-identical to the study.** Max-red is never enforced for a baseline (shadow mode,
Amendment 4 B/J), so a forced green never occurs for one. Baselines run the unchanged `rp_run.run_one`
code path with `design="v2"` exactly as in Phase C.

**Implementation:** behind an explicit flag (`forced_green="actuated"`; default `"fixed"` = v2), with
v1/v2 code paths unchanged. Before any Kaggle run, tests on the Mac (validation/training seeds only)
must show:
- (a) with the flag off, v2 is byte-identical to an existing v2 reference;
- (b) a forced green extends past 8 s while detector demand is present, and ends by gap-out or at
  max green;
- (c) actions are masked during a forced actuated green;
- (d) baselines are byte-identical;
- (e) a short v3 training smoke run is deterministic across two runs.

### 5.3 Arm and training

- **Arm: eps only** (masked epsilon-greedy, Amendment 2 b). The faithful arm is **dropped to halve the
  compute**. No v3 faithful result exists, and no v3 statement covers the faithful arm.
- **Training seeds: 5101–5116** (16 runs). They have never been used as SB3, torch or SUMO seeds.
  **Note:** the integers 5101–5116 *were* used in Phase B as the seeds of the environment's
  demand-draw generator (`default_rng(1000 + seed)` for seeds 4101–4116; PREREGISTRATION §7,
  Amendment 1 a). A v3 run with seed s draws its training demand from `default_rng(1000 + s)` =
  6101–6116, and its SB3/torch/SUMO streams are seeded with s. No v3 random stream is identical to a
  Phase B stream (different generator types and seeds). Training demand seeds are drawn from the same
  range 1 100 005–1 599 999 as v1/v2, so individual training demand files can coincide with Phase B
  draws, as they already do between Phase B runs.
- **Platform:** Kaggle, `Intel(R) Xeon(R) CPU @ 2.20GHz` only, CPU verified before anything else in
  every session (Amendment 3 addendum). Outputs on branch `kaggle-runs` under
  `rl/results/real_plan_study/v3_exploratory/`. No v3 training on the Mac beyond the short smoke and
  test runs of 5.2.

### 5.4 Evaluation

- **Seeds 20001–20020** (fresh; never used), × windows 0809 / 1700 = 40 episodes per cell. Scenarios
  main and sens, densities 1x / 2x / 3x: the Phase C grid. SUMO seed = demand seed = evaluation seed.
  **The Phase C evaluation seeds 10001–10020 are not used by v3** (the v3 runner refuses them).
- **Controllers:**
  - the 16 v3 eps models (final model at 200 000 steps), all cells;
  - the baselines `fixed`, `mp:headlink` and `replica:3:20`, re-run on 20001–20020 in all cells, so
    every comparison is seed-matched;
  - the **16 v2 eps models of Phase B** (`phase_b_v2/eps_4101..4116/final.zip`, sha256 as in
    `phase_c/jobs.json`), re-evaluated on 20001–20020, **main scenario only**, in their own v2 mode
    (max-red enforced, fixed forced green). This gives the seed-matched v3-vs-v2 comparison.
- **Validation (for eligibility):** each v3 model on validation seeds 101/102 × windows 0809/1700 ×
  1.5x/2x, main (8 episodes), in v3 mode. `replica:3:20` and `mp:headlink` are re-run on the same 8
  episodes. Their means must equal `frozen_baselines.yaml` (|Δ| ≤ 0.0005, 0 gridlocks) as in the
  Phase C select check, otherwise the analysis stops and reports the mismatch.

### 5.5 Reporting (all labelled EXPLORATORY; PROVISIONAL demand and network; 3x = "3x demand stress test")

- **Eligibility and candidates:** the Phase C rule (PHASE_C_PLAN.md §1.1), unchanged, applied to the
  16 v3 models:
  - eligible = not collapsed (D10 probe of the final model, executed actions, under the v3 mask) ∧
    0 validation gridlocks ∧ 0 validation collisions ∧ 0 teleports;
  - candidates = eligible and Pareto non-dominated on the validation means (car E3, tram) against the
    eligible v3 models and {replica:3:20, mp:headlink}, at most 3 (lowest car E3, ties by tram, then
    name);
  - alternation-like flag from the final probe;
  - k_v3 = the number of candidates.
- **C1 / C2 / C3**, computed exactly as PHASE_C_PLAN.md §4, with the same thresholds:
  - C1: car E3 paired difference, CI upper bound < +0.5 s;
  - C2: tram paired difference, CI upper bound < 0;
  - C3: gridlock count over the 40 episodes ≤ the comparator's;
  - pairing by (seed, window); confidence level 1 − 0.05/k_v3;
  - H1 / H1-rev vs `replica:3:20`, H2 / H2-rev vs `mp:headlink`; main 1x/2x, sens 1x/2x, and 3x with
    its gridlock share.
  
  They are reported **descriptively**: they are not decision tests. If k_v3 = 0, this is reported
  as "no eligible v3 candidate", and only seed robustness (below) is given. Seed robustness
  (per-episode C1 ∧ C2 ∧ C3 fractions over the 40 seed-windows) is reported for all 16 v3 models,
  plus Clopper–Pearson safety and gridlock tables, as Phase C.
- **v3 vs v2** (main 1x/2x/3x; v2 = the 16 v2 eps models re-evaluated on 20001–20020). Models are not
  paired by training seed (the seeds differ), so the comparison is at group level:
  - (i) the distribution of the 16 per-model 40-episode means (median, min, max) of car E3 and tram
    delay, v3 vs v2;
  - (ii) the paired difference over the 40 (seed, window) pairs of the across-model means
    (v3 mean over 16 − v2 mean over 16), with a 95 % t CI;
  - (iii) gridlock episodes /640 per group with Clopper–Pearson 95 %, and the number of models with
    0 gridlocks;
  - (iv) k_v3 next to the Phase C k_eps = 0 (context only: the Phase C select stage, a different
    model set).
- **Forced-green diagnostics (descriptive):** per cell, the number of forced greens, the share
  extended past 8 s, gap-out vs max-out vs ended by the tram force, the forced-green duration
  distribution, and max-red firings per phase.
- **Caveats printed with the results:**
  - max-red asymmetry (Amendment 4 B "Limitation"). It is stronger in v3: the RL mask now borrows the
    replica's actuation for forced greens, so v3 is partly a hybrid of the agent and the replica's
    extension rule. A v3-vs-replica difference reflects both;
  - the information-parity caveat (Amendment 2a addendum);
  - PROVISIONAL demand and network.

### 5.6 Logging added for v3 (v3 rows only; v1/v2 output layouts unchanged)

- per episode: forced greens started, decision points held by an extension, gap-outs, max-outs, ends
  by the tram force, total forced-green seconds;
- per forced green: phase, start, duration, end reason;
- in training: the same counts per episode and the number of steps whose action was forced by an
  extension.

### 5.7 Rules

- No design change, parameter tuning or re-run after seeing v3 results under this amendment. Only
  demonstrable implementation bugs may be fixed, each documented with its evidence. Any positive v3
  finding is a hypothesis for a future, separately pre-registered study with fresh seeds.
- **Order:**
  1. This amendment and `v3_exploratory/V3_PLAN.md` (same content), committed alone.
  2. v3 code behind the flag, and the tests (a)–(e) on the Mac.
  3. The Kaggle runner and the frozen v3 job list (`v3_exploratory/jobs_v3.json`; its sha256 is
     recorded in V3_PLAN.md before any Kaggle v3 run), plus the Mac reference values for the Kaggle
     gates.
  4. Kaggle `v3train` (3 lanes).
  5. Kaggle `v3eval` (3 lanes).
  6. The analysis script, committed before the v3 evaluation outputs are imported or read.
