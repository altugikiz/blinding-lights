# Phase B failure diagnosis (real-plan study) — 2026-12-07

**Scope.** Diagnosis only: no code fix, no retraining, **evaluation seeds 10001–10020 untouched**
(every diagnostic script refuses them). Inputs: the 32 Phase B runs and the training-health check
on branch `kaggle-runs` (health commit ac1dafe; copied to a scratch dir, not merged), validation
seeds 101/102, and the training demand (re-generated from the logged seeds where needed). PROVISIONAL
network and demand (CLAUDE.md). Code: `rl/real_plan_study/diag/`; outputs: this directory.
Mac re-simulation (Apple silicon) of Kaggle-trained models — see D2 for reproduction.

**Short answer.** The cause is **not a code bug**. It is a **design flaw of the 5-action adaptation**,
made worse by **poor exploration**. The real plan gives each approach its own phase. A policy can
therefore **starve one one-lane Baha approach**, and starving Baha south (P3) triggers a
**network lock**. Its spillback blocks the one-lane exit `336112873#8`, and that blocks the Meltem
movements into it. The lock develops **outside what the RL observes or is rewarded for**: the Baha
features clip at 1.0, Baha south's 112 m feeder is outside the zone, and insertion backlog is
invisible. Exploration stopped too early to escape this (faithful: none after warm-up; eps: 5 %).
Gridlock is **not** an exploitable optimum of the reward (it is clearly worse in return), but the
reward gives only a weak action signal before the lock.

---

## D1 — Learning curves (32 runs, training logs)

Figures: `d1_curves_eps.png`, `d1_curves_faithful.png` (8 panels: return per decision, car E3, tram
delay, arrived/scheduled, gridlock rate, TD loss, ε, action shares; grey = run, blue = median).
Per-run table: `d1_summary.csv`. **Insertion backlog is not logged in training** (unknown per
training episode; measured in D3 traces instead).

Classification rule (fixed before reading the table; thresholds are diagnostic choices; rolling
gridlock rate over 40 episodes, all levels pooled; "post" = after 20 000 steps, when the eps arm's
ε has reached 0.05):
OK: last-quarter gridlock ≤ 0.25 and 0 health gridlocks · LEARNED_BUT_BRITTLE: last-quarter ≤ 0.25
but ≥ 1 health gridlock · LEARNED_THEN_DEGRADED: best post rolling rate ≤ 0.25, last quarter > 0.25
· NEVER_LEARNED: best post rolling rate > 0.25.

| arm | OK | LEARNED_BUT_BRITTLE | LEARNED_THEN_DEGRADED | NEVER_LEARNED |
|---|---|---|---|---|
| eps | 0 | 1 (eps_4115) | 1 (eps_4105) | 14 |
| faithful | 0 | 0 | 0 | 16 |

Observations:
- **Training episodes gridlock from the start.** Faithful: 91–94 % of episodes in the first 20 000
  steps, ~98 % overall; **98.4 % of its replay transitions come from gridlocked episodes**. Eps:
  gridlock ≈ 0 during warm-up and high ε, then it **rises as ε decays** (median ~0.8 by 30 k steps,
  ~0.6–0.7 afterwards); **71 %** of its transitions come from gridlocked episodes. For comparison,
  the 3-phase Study D (w30) trained with 4.9 % gridlocked episodes overall (0 % in the last quarter).
- Curves are **flat from ~40 k to 200 k steps** (return, car E3, gridlock); the TD loss grows
  steadily (median ~1 → ~7.5). No run converges to a gridlock-free policy.
- **Action shares:** P3/P4 (the one-lane Baha phases) fall from ~20 % each under exploration to
  1–6 % (faithful) and ~10–20 % (eps) of decisions; P2 (Meltem east) dominates, often by holding.
- eps_4101 and eps_4110 have 0 health gridlocks but still gridlock in 18–22 % of their *1x*
  training episodes (last quarter) and 56–64 % pooled. They are NEVER_LEARNED by the pooled rule,
  and their health result is partly luck of the two validation seeds.
- `invalid_actions_after_warmup_episodes` = 0 in all 32 runs (the observation-derived training mask
  never produced an invalid greedy action).

## D2 — Reproduction on the Mac

| episode | health (Kaggle) car E3 / tram / gridlock / arrived / raw a0..a4 | Mac re-run | reproduces? |
|---|---|---|---|
| eps_4110 1x 101 | 27.48 / 4.67 / 0 / 474 / 0,3,83,27,249 | 27.48 / 4.67 / 0 / 474 / 0,3,83,27,249 | **exactly** |
| eps_4102 1x 101 | 503.23 / 1.88 / 1 / 201 / 7,0,0,0,537 | 503.23 / 1.88 / 1 / 201 / 7,0,0,0,537 | **exactly** |
| faithful_4116 1x 101 | 466.95 / 72.95 / 1 / 208 / 554,0,0,0,0 | 466.95 / 72.95 / 1 / 208 / 554,0,0,0,0 | **exactly** |
| replica:3:20 1x 101 | 16.67 / 4.24 / 0 / 474 | 16.67 / 4.24 / 0 / 474 | **exactly** |

(My first replica re-run differed, 17.17 / 5.98 / 476, because my diagnostic runner forgot to pass the
replica's loop-detector distances. This was a bug in the diagnostic code, fixed before any other
run; the study code is not affected.) Float-level platform differences did not change any
decision in these episodes. **All D3–D6 Mac results are therefore on the same trajectories as
Kaggle.**

## D3 — Failure anatomy

Traces (`traces/trace_<tag>_{sec,dec,greens,snap,row}`): per-second phase/mode/elapsed, TLS state,
per-approach vehicles and halting (approach + zone-upstream edges), insertion backlog per approach,
junction-internal vehicles, reward terms; per decision the exact mask, the observation-derived
mask, Q-values, raw argmax and its validity, the executed action, the 31-dim observation.
First-jam table: `d3_first_jam.csv`.

**Action semantics (verified in `rp_scheduler.py`, `rp_detectors.PHASE_APPROACH`).** a0 = P1
(Meltem west, `963338738#0`), a1 = P2 (Meltem east, `91763916#5`), a2 = P3 (Baha south,
`91763930#2`, 1 lane), a3 = P4 (Baha north, `336112873#4`, 1 lane, 58.9 m), a4 = PT. **Hold** =
choosing the current phase; the next decision is 5 s later, capped at the phase max (55/45/30/30;
PT 30). At max, hold is invalid. PT hold is valid only while a tram is detected and before 30 s.
A switch runs yellow 3 s + all-red 3 s, then the first decision comes after 8 s of new green. A
switch step is therefore **14 s**, a hold step **5 s**. **Invalid raw argmax:** in evaluation the
exact mask is applied to the Q-values before the argmax (masked argmax, no "hold" fallback). In
training the greedy action is the argmax under the observation-derived mask (identical to the exact
mask except under the PT re-lock guard); only an action invalid under the exact mask (warm-up only;
0 after warm-up) is replaced by hold-if-valid-else-lowest-valid.

**eps_4102 1x 101 (collapsed, gridlock).**
- Raw argmax = PT in 537/544 decisions, but PT is valid in only 2.9 % of them. The executed action
  is the masked argmax among the vehicle phases.
- Q-values are almost equal: mean −484.6 / −484.4 / −486.4 / −486.7 for P1–P4. P3/P4 are about 2
  below P1/P2 on a scale of −500 (**0.4 %**), so tiny systematic differences decide the policy.
- Executed: P1 266, P2 267, **P3 1, P4 0**, PT 10; holds 432/544. Greens: P1 52 × 27.6 s,
  P2 50 × 28.1 s, **P3 once (8 s), P4 never**. It is a Meltem-only policy, not rapid switching
  and not "held to max" in every phase.
- Timeline:
  - Baha N and S queue from the start (7 + 7 halted at 300 s).
  - South backlog (vehicles that cannot be inserted) from **898 s**.
  - The front vehicle on exit `336112873#8` (g24_84, route `… → 336112873#8 → 91763930#1`) waited
    1 100 s at t = 1 803, i.e. it was stopped from about **703 s**. It cannot enter the 11.4 m edge
    `91763930#1`, which is full of the starved south-approach queue (`91763930#2` holds 18 stopped
    vehicles).
  - The one-lane exit `#8` then fills (20 stopped vehicles at 1 803 s). Every movement into it backs
    up. At 1 803 s the Meltem-east lane-2 head is stopped with its link green (`next_open = 1`)
    behind a vehicle on `#8`. The Meltem-west lane-0 head (link red at that second) has its leader
    on `#8`, 12.5 m ahead.
  - Meltem queues grow from ~2 200 s while Meltem is green. Arrivals stall: < 5 arrivals per
    300 s from 3 085 s.
  - End state: 201/483 arrived, backlog 45, r_in 129.
- The exit-lane facts come from a `probe_edges.py` dump (kept in scratch, not committed) and from
  `trace_eps_4102_1x_101_snap.csv`.
- **faithful_4116 1x 101** (never PT) is the same mechanism with P1 instead of PT as raw argmax.
  Executed P1 501 / P2 43 / P3 0 / P4 0. The queue timeline is nearly identical, and PT is served
  only by the 60 s force (10 firings, tram 72.95 s).

**eps_4113 1x 101 (non-collapsed, gridlock).**
- Raw argmax is valid in 80.7 % of decisions. Executed: P1 431, P2 61, P3 15, **P4 0**, PT 10.
- P3 is served 15 times (8 s each), fading out (6 → 4 → 2 → 2 → 1 → 0 per 10 min).
- Baha north is never served: 20 halted at 1 267 s, backlog from 1 435 s, 25 vehicles not
  inserted at the end. The south approach jams from 1 721 s (backlog).
- 331/483 arrived. The Q spread over the vehicle phases is a median **0.71** on −355.

**Mechanism.** The failing policies **starve one or both one-lane Baha approaches**. The cascade is:
- the south-approach queue spills back over the 11.4 m `91763930#1`;
- vehicles leaving on exit `336112873#8` that continue onto `91763930#1` block that one-lane exit;
- the Meltem movements into `#8` then back up across their lanes, and the junction locks
  (`time-to-teleport -1`, so the lock never clears unless P3 is served).

Starving the north approach alone gives a milder lock (skip_P4: 364 arrived, D6). **It is not:**
- rapid switching (the gridlocked models hold most of the time);
- a forced-PT trap;
- an invalid-action mapping problem;
- U-turn or junction-internal blocking (at most 1 vehicle on an internal lane per snapshot, none stopped; trace `n_internal` ≈ 0);
- collisions (0).

## D4 — Reward audit

Reward (code): `r = [out − in − (w−1)·n_tram] / σ` with w = 30, **σ = 12.4186 > 0**, applied as a
division in `rp_env.step` (`sigma.json`, fixed-time reference policy). It is sampled **once at the
end of each decision step** (a snapshot, not integrated over the 5 s or 14 s step). `in` counts
cars and trams within 200 m upstream of the stop lines (Baha upstream edges only if their route
continues onto the approach); `out` counts vehicles within 200 m downstream on the 9 departure lanes.

**Per-decision components** (`traces/*_dec.csv`, `r_in`, `r_out`, `r_ntram` at each decision; the
reward of decision k is the value at decision k+1):

| episode | mean r_in | mean r_out | mean reward / decision (scaled) | end r_in / r_out | end waiting (halting + backlog) | end backlog |
|---|---|---|---|---|---|---|
| replica 1x 101 | 3.8 | 1.4 | −0.24 | 7 / 2 | 3 | 0 |
| eps_4110 1x 101 (good) | 5.2 | 1.4 | −0.39 | 5 / 4 | 1 | 0 |
| eps_4113 1x 101 (gridlock) | 40.5 | 6.1 | −2.91 | 65 / 25 | 97 | 28 |
| eps_4102 1x 101 (gridlock) | 64.3 | 17.0 | −3.87 | 129 / 29 | 196 | 45 |

Findings:
1. **Sign and monotonicity: correct inside the zone.** The reward falls as zone queues grow
   (corr(r_in, waiting) per second 0.73–0.99). Gridlocked episodes have **much lower returns**:
   training logs at 1x give −1 369 gridlocked vs −439 not, per step −2.96 vs −1.20; the same holds
   at every level.
   **So gridlock is not an exploitable optimum of this reward.**
2. **Saturation and invisibility (design flaw).** The reward does *not* keep worsening once queues
   leave the sensing region:
   - vehicles not inserted (backlog 45 for eps_4102, 28 for eps_4113) contribute 0;
   - queues beyond 200 m contribute 0, and so does Baha south's main feeder `91763930#0` (112 m,
     not in the zone), where the lock forms;
   - at the end of eps_4102, 196 vehicles are waiting while r_in = 129.
   The observation saturates earlier still. Baha-north lane density/queue (obs 7, 14) is at the
   1.0 clip in **90 %** of decisions, Baha-south lane density/queue (obs 11, 18) in **81 %**
   (eps_4102), and Baha-north upstream (obs 21–22) in ~49 %. After a few minutes of starvation
   the agent cannot tell 8 waiting Baha vehicles from 60.
3. **Exit spillback is rewarded (+).** Vehicles stuck on the departure lanes count as `out` and
   *raise* the reward. In eps_4102, the blocked exit `#8` adds up to +27 raw (r_out 29 vs ~2 for
   the replica), offsetting ~20 % of the in-count increase. It does not make gridlock better than
   free flow (finding 1), but the reward under-penalises the lock exactly where it forms.
4. **Counterfactual branching** (`d4_branch.csv`, `rl/real_plan_study/diag/d4_branch.py`).
   - Method: each valid action at a decision, then 600 s of MP-headlink, by deterministic replay.
     traci saveState/loadState was rejected because it loses read-ahead vehicles (checked).
   - Discounted reward return G vs true waiting (halting + backlog, veh·s), Spearman over actions:
     - eps_4102 state t = 308: **0.2**; t = 910: **−0.6**; t = 1 508 (starvation severe): **1.0**.
     - At t = 1 508, serving P3 gives G −85.9 vs −104…−109 and true waiting 15 074 vs 19 502–21 904.
     - MP state t = 600: **0.9**; t = 1 502: near ties.
   - Before the lock, the reward's action signal is **weak and noisy**: the G spread across actions
     is 1–4 units on −18…−36, and the ordering can be wrong. Once starvation is severe the reward
     ranks correctly.
   - The decisive consequence (the lock) appears **~600–1 400 s** after starvation starts. That is
     longer than the effective horizon, γ = 0.99 per decision ≈ 100 decisions ≈ 500–700 s at
     5 s holds.
5. **Metrics for vehicles that never arrive.**
   - **car_e3 / tram delay:** vehicles still on an approach lane at the end are included with their
     delay up to 3 600 s (`JunctionControlDelayTracker.flush_active`). Vehicles queued upstream of
     the approach lanes or never inserted are **not** in car_e3.
   - **Gridlock flag:** uses arrivals (tripinfo) against the demand-file count, so it does see them.
   - **total_delay:** includes them through `delay_unfinished` and `delay_backlog` (the backlog part
     counted from depart time). This is not in the training logs.
   - Consequence: car_e3 understates gridlocked episodes; it is already 350–590 s.

**D4 verdict:** the reward is correctly signed and penalises gridlock overall. It is **not
exploitable into gridlock**, but it is a **weak, saturating proxy** for the failure that matters:
backlog, upstream and exit spillback are invisible or even rewarded, and the action signal before
the lock is a few % of |G|.

## D5 — Training setup vs the 3-phase final configuration

| item | 3-phase final config (Study D, `train_study_d.py`) | real-plan Phase B (`rp_train.py`, `rp_env.py`) |
|---|---|---|
| phases / actions | 3: Meltem-through, tram+rights, Baha-through (**both Baha approaches together**) | **5: P1 Meltem W, P2 Meltem E, P3 Baha S, P4 Baha N, PT** (each approach alone) |
| can one approach be starved by phase choice | Baha N and S served together; P1 also gives Baha rights | **yes**: P3 or P4 can be skipped indefinitely; no max-red guard |
| training demand | levels {1,1.5,2,2.5,3}, generated v2s demand | same levels and generator; seeds 1 100 005–1 599 999 |
| eval densities (health) | — | 1x / 2x / 3x (inside the training range) |
| episode length | 3 600 s, truncation + bootstrap | same |
| decision timing | 5 s steps, green_only (switch step = 6 s transition, then decisions every 5 s with hold forced until min green 10) | first decision at 8 s of green, then every 5 s; **switch step = 6 s + 8 s = 14 s**; reward is a snapshot per decision (not duration-weighted), γ per decision |
| decisions per episode (mean) | 678 | eps 372, faithful 497 (fewer when switching) |
| decisions per run / gradient updates | 200 000 / ≈ 49 750 (train_freq 4, after 1 000) | same |
| learning_starts / buffer / target update / γ / lr / batch | 1 000 / 50 000 / 500 updates / 0.99 / 1e-4 / 32 | same |
| exploration | none after the 1 000-step warm-up (ERRATA E7) | faithful: same (none); eps: masked ε 1.0 → 0.05 over 20 000 steps, then 0.05 |
| σ | 13.3839 (V3mg40_s0 reference) | 12.4186 (fixed-time reference) |
| observation | 29 dims; elapsed / single max green; tram distance over the whole approach lane (/600) | 31 dims; one-hot 5; min-green flag at 8 s; elapsed / max green **of the current phase** (55/45/30/30/30, so the same seconds read differently per phase); tram features only within 100 m (detected → 0–0.167, absent → 1.0); car features **unchanged** (clip at lane capacity: Baha N lane ≈ 7 vehicles) |
| 60 s force / mask trap | force via tram mask | force → {PT}; never traps: ≥ 3 vehicle phases are valid at any non-forced decision; "never PT" models rely on the force (tram ~72 s) without gridlock (D6 never_pt) |
| training gridlock | 4.9 % of episodes (0 % in the last quarter) | **eps 66.7 %, faithful 98.1 %** of episodes |
| handling of a gridlocked training episode | runs to 3 600 s, truncation (no penalty, no early end) | same; with time-to-teleport −1 the lock persists, so the buffer fills with deadlocked, action-insensitive transitions (71 % / 98 % of transitions) |

## D6 — Scripted policies (validation seed 101, 1x, window 0809)

`d6_scripted.csv`; per-second traces `traces/trace_s-*`.

| policy | car E3 [s] | tram [s] | gridlock | arrived / 483 |
|---|---|---|---|---|
| hold until max green, then cycle P1→P4 (PT on detection) | 63.64 | 0.79 | 0 | 469 |
| switch at every decision (8 s greens, cycle) | 23.93 | 5.08 | 0 | 474 |
| never choose PT (hold-to-max cycle; PT only by the 60 s force) | 57.22 | 72.35 | 0 | 470 |
| random switch (random other vehicle phase every decision) | 36.16 | 5.08 | 0 | 473 |
| **skip P3** (never serve Baha S) | 479.08 | 1.67 | **1** | 214 |
| **skip P4** (never serve Baha N) | 152.99 | 1.67 | **1** | 364 |
| **skip P3 + P4** (Meltem only) | **502.35** | 4.24 | **1** | **201** |
| (reference) replica:3:20 / eps_4110 / eps_4102 | 16.67 / 27.48 / 503.23 | | 0 / 0 / 1 | 474 / 474 / 201 |

Every policy that **cycles through all approaches** avoids gridlock at 1x, including rapid
switching (6 s lost per change), holding every phase to max, random switching and never choosing
PT. **Only starving a Baha phase gridlocks.** "Skip P3 + P4" reproduces eps_4102 almost exactly
(201 arrived, 502.35 vs 503.23 s, near-identical first-jam times in `d3_first_jam.csv`: south backlog 898 s, north halting ≥ 20 at 1 267 s, east 2 196 vs 2 194 s).

---

## Root-cause classification

| cause | class | confidence | evidence |
|---|---|---|---|
| Phase structure lets RL starve a one-lane Baha approach; starvation of Baha S locks the network via exit `336112873#8` → `91763930#1` | **DESIGN_FLAW** (action/mask design: no max-red / service guarantee in the RL mask; baselines cycle by construction) | **high** | D3 timeline and blocking vehicle; D6 skip policies reproduce RL numbers; all cycling policies gridlock-free |
| Lock forms outside sensing: Baha obs features clip (90 % / 81 % of decisions at 1.0), `91763930#0` outside zone, backlog invisible to obs and reward; exit spillback raises the reward | **DESIGN_FLAW** (observation/reward) | **high** that it exists; **medium** for how much it causes the failure | D4 findings 2–3 |
| Exploration: faithful never explores after 1 000 steps (E7); eps explores at 5 % after 20 k steps; gridlock rises exactly as ε decays; 71 % / 98 % of replay from deadlocked episodes | **DESIGN_FLAW / BUDGET** (exploration + no early end of deadlocked episodes) | **high** for faithful, **medium-high** for eps | D1 curves; transition shares |
| Weak action signal and long lag: Q gaps 0.2–0.4 % of \|Q\|; G spread 1–4 units before the lock; consequence lag 600–1 400 s vs ~500–700 s effective horizon | **GENUINE_DIFFICULTY** (credit assignment), amplified by the snapshot-per-decision reward with 5 s vs 14 s steps | **medium** | D3 Q-values; D4 branching |
| More steps of the same setup | **BUDGET** | **low** (curves flat 40 k → 200 k; TD loss rising) | D1 |
| Code defect in env / scheduler / mask / reward / evaluation | **BUG** | **none found** (high confidence there is no decisive one) | D2 exact reproduction; mask semantics verified; σ and sign correct; 0 invalid greedy actions after warm-up |

Minor items, not root causes:
- **TraCI "Vehicle … is not known" errors.** Each training stdout log has 1 076–2 548 of them
  (~2–4 per episode). They are lookups swallowed by `try/except` in the reward/upstream counting
  (`tls_env.ZoneFeatureComputer`). Their exact origin was **not determined**; the effect is at most
  a few vehicles per episode.
- **The D10/health "collapsed" flag is misleading for this action space.** It uses the *unmasked*
  argmax, and here the argmax is often the usually-invalid PT: eps_4102 has 99.6 % PT raw argmax
  while executing P1/P2. eps_4101 is "collapsed" (raw PT 99.3 %) yet has 0 health gridlocks.

## Candidate remedies (none implemented; each needs a pre-registration amendment before any retraining)

1. **Service guarantee in the shared mask (RL only, or all controllers).** Example: a phase with
   detected demand that has been red for ≥ R s (e.g. one replica cycle) becomes mandatory at the
   next decision (a max-red rule, like the 60 s tram force). Expected effect: removes the
   starvation path. D6 shows every cycling behaviour is gridlock-free at 1x. Amendment: §4a D2 mask
   change (if applied to all controllers, the frozen baselines' behaviour must be re-verified;
   they cycle anyway).
2. **Observation: stop the saturation and cover the feeder.** Do not clip Baha counts at lane
   capacity (normalise by a larger cap or log-scale). Add the `91763930#0` / `91763930#1` and exit
   `336112873#8` occupancy, and an insertion-backlog or spillback indicator. Expected: the agent
   can see starvation and the forming lock. Amendment: §3 information parity (baselines must get
   the same sensing, or the asymmetry must be declared) and §4a D3.
3. **Reward.** Drop or cap the `+out` term (or count only moving outgoing vehicles), add the
   backlog / upstream queue, or use a waiting-time or delay reward. Make the reward and discount
   duration-aware (integrate over the step; γ^Δt) so 14 s switch steps and 5 s holds are
   comparable. Expected: a monotone penalty for spillback and a larger action signal. Amendment:
   §4a reward and σ re-derivation (D5).
4. **Training episodes: end a deadlocked episode early** (e.g. when arrivals stall for N s) with a
   terminal penalty, instead of 3 600 s of action-insensitive transitions. Expected: the buffer
   stops being 71–98 % deadlock; clearer signal. Amendment: §4a time-limit handling.
5. **Exploration.** Keep the eps arm as primary, with a longer or higher ε (or a curriculum starting
   at 1x). Expected: avoids the faithful-arm failure mode; on its own unlikely to be enough (the eps
   arm also starves). Amendment: Amendment 2 b schedule.
6. **More steps only.** Low expected effect given the flat curves; not recommended alone.

## Is a Phase C evaluation of the current 32 models meaningful as-is?

**Procedurally valid, scientifically not informative about the research question.** The test seeds
are untouched and the pre-registered pipeline (eligibility → candidates → H1/H2, §11 unconditional
reporting) would run correctly. But:
- 30/32 models gridlock on validation and none is OK in training. At most 1–2 models (eps_4110;
  eps_4101 is flagged collapsed) could pass eligibility, so the likely outcome is "no or one
  eligible RL candidate".
- Any RL-vs-baseline difference would mostly measure the **starvation/lock design flaw** and the
  exploration failure, not the RL controller's ability under the real plan.
- The baselines cannot starve an approach by construction, so the comparison is not like for like
  on this failure mode.

Because no evaluation seed has been used, an amendment (remedies 1–4, possibly 5) followed by
retraining is still clean: the change is motivated by validation-seed and training-seed evidence
only. If Phase C is run on the current models anyway, it must be reported with this diagnosis as
a caveat and framed as a negative result of the current design, not of RL in general.

## Could not determine

- Insertion backlog per *training* episode (not logged).
- The exact origin of the swallowed "Vehicle … is not known" TraCI errors.
- The health-check session's CPU (not recorded; PREREGISTRATION Amendment 3 addendum).
- How much each design factor (starvation path, saturation, `+out`, exploration) contributes on its
  own. That needs ablation training, which was out of scope (no training).

## Files

- Code (`rl/real_plan_study/diag/`):
  - `diag_core.py`: runner, read-only recording, scripted policies;
  - `d2_d3_trace.py`, `probe_edges.py`, `d4_branch.py`, `d6_scripted.py`, `d1_curves.py`.
- Outputs:
  - `d1_summary.csv`, `d1_curves_{eps,faithful}.png`;
  - `traces/` (D2/D3/D6 traces);
  - `d3_first_jam.csv`, `d4_branch.csv` (+ the base action sequences `d4_branch_*_actions.json`);
  - `d6_scripted.csv`.
- Golden regression PASS (821 / 20.65 / 8.73) at start and end.
