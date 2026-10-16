# Study D — explicit tram weight in the RL reward (branch `study-d`)

Frozen and committed **before any training run**. Branch only; **not merged.** This protocol
**copies PROTOCOL_ALLRED_C.md and both addenda (PROTOCOL_ALLRED_C_ADDENDUM.md and, transitively,
PROTOCOL_ALLRED_B_ADDENDUM.md) in full** — eligibility, candidate selection (max 3), Bonferroni
(1 − 0.05/k), the MP+pTSP D re-selection rule, hypotheses H1/H1-reverse/H2 with C1/C2/C3 reported
separately, secondary H3 and seed robustness, safety, total delay, 1x/3x descriptive, and all
interpretation rules — **with only the differences below.** Golden (all_red_s=0, decision_mode
legacy, tram_weight=1.0) PASS before/after. Follows CLAUDE.md provenance/metric policy.

## Motivation

Study C restored trainable, gridlock-free RL under all-red via green_only, but produced **no
tram-serving RL**: the k=1 candidate (V3bARC_mg60_s3) served trams only via the 60 s mask
(tram ≈ 68–73 s) and failed the tram condition C2 against MP+pTSP/MP+TSP. Across the 16 prior
training runs only V3bmg60_s0 learned genuine tram service. **Trams currently enter the reward
with weight 1.0** — and because trams sit on separate tram lanes (not in the car-approach
incoming-pressure count), weight 1.0 makes a waiting/approaching tram **invisible** to the reward.
Study D gives trams an explicit weight so the controller has a reward incentive to serve them.

## The ONE change vs C

**`tram_weight` w ∈ {10, 30, 100}** in the existing zone-pressure reward (the exact mechanism
`reward -= (w − 1)·n_tram`, where n_tram = trams within 200 m of the two tram stop lines; no new
reward term). Each w uses **its own σ_w** (reward scale), re-derived by the original procedure
(`analysis/study_d_sigma.py`: reference policy V3mg40_s0 ck_40000, seeds 500000–500004 one per
level 1x–3x, window 0809, green_only + all_red_s=3, raw per-step reward std):
**σ₁₀ = 5.6238, σ₃₀ = 13.3839, σ₁₀₀ = 43.1059** (`rl/results/study_d/sigma_w.csv`). Everything else
identical to C: green_only, all_red_s=3, stage-3b recipe, obs 29-dim, 200 000 steps, checkpoint
10 000, seeds 0–4, max_green 40 and 60. **30 runs, names `V3bD_w{10,30,100}_mg{40,60}_s{0..4}`**
(`train_study_d.py`, out `rl/models/study_d/`). Old models untouched; promote + sha256 + backup as
in C.

## Selection treats w like the classical D

**w is selected only through validation.** Candidates are chosen among **all 30 models** by the
existing eligibility (not collapsed, 0 validation gridlock, 0 validation collisions/teleports;
alternation-like eligible but flagged) and non-dominance rules (non-dominated on validation mean
car E3 & tram delay vs all eligible models and the baseline set; if > 3, keep the 3 lowest
validation car E3; ties per B-addendum §4; if none, "no eligible RL candidate"). The selected
models' w is **reported**. **Test seeds are never used for selection.** Validation seeds stay
**101/102** (both windows, 1.5x and 2x). MP+pTSP D is re-selected on these validation runs
(PTSP rule, per mg), under green_only + all_red_s=3.

## Test

Fresh block **8001–8020** (verified unused across protocols, demand files, result CSV seed
columns and training configs). Both windows, densities 1x/1.5x/2x/2.5x/3x, **n=40 per cell**, all
under **green_only + all_red_s=3**, safety overlay (`--collision.check-junctions true
--collision.action warn`, dynamics-identical) and event logging on. Controllers: RL candidates,
**all 30 V3bD models** (secondary, seed robustness by w), the **C candidate V3bARC_mg60_s3** and
**zero-shot V3bmg60_s0** (references, not candidates), MP+pTSP (re-selected D) mg40/mg60,
MP+TSP mg40/mg60, plain MP headlink mg40/mg60. Verify model sha256 before; episode counts after.

## Hypotheses (unchanged from C; primary at 1.5x/2x/2.5x per candidate × classical mg)

H1 (RL candidate dominates MP+pTSP), H1-reverse (MP+pTSP dominates the candidate), H2 (RL
candidate dominates MP+TSP). Dominance = C1 (car E3 paired CI upper < +0.5 s) ∧ C2 (tram paired CI
upper < 0) ∧ C3 (gridlock ≤), each reported separately; k candidates → paired (1 − 0.05/k)
Bonferroni CIs. Secondary: H3 (each candidate vs zero-shot V3bmg60_s0 and vs the C candidate
V3bARC_mg60_s3), seed robustness for all 30 models, safety, total delay with decomposition. 1x/3x
descriptive only. No reruns or changes after seeing test results.

## Secondary addition — H4 (descriptive)

Per w ∈ {10,30,100}: the **share of the 5 seeds (×2 mg) that learn tram service**, defined as a
model whose **validation mean tram delay is below plain MP headlink's of the same mg** — to
quantify how reliably each weight induces tram service. Descriptive only; reported per w × mg.

## Interpretation additions (fixed now)

- If **H1 passes for a candidate**: RL with an explicit tram weight **dominates tuned proactive
  TSP** under the reference configuration for these controllers, demand and seeds — stated with
  the candidate's seed-robustness result alongside.
- If **H1-reverse passes**: tuned classical TSP remains superior **even when the RL is given the
  tram objective**.
- **Otherwise**: report the trade-off per condition (C1/C2/C3) without an overall winner.
- All C/B interpretation rules carry over (seed robustness stated next to every claim; "fewer
  detected conflicts are not proof of safety"; H3 context).
