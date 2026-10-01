# Stage-2 Training Protocol (FROZEN)

Frozen before any stage-2 training. Supersede with a new dated protocol if a change is
needed; do not edit after launch. Builds on `rl/configs/PROTOCOL.md` (stage 1).

Date frozen: 2026-09-30
Evaluation module of record: `rl/evaluation.py` (golden check must PASS).

## Motivation (from stage-1 analysis; see RESULTS.md)

- RL and Max-Pressure lose to actuated only at 3x, through gridlock (S3: unfinished +
  backlog delay), not junction-zone delay.
- Tram service is LEARNABLE: V2_s2 serves trams proactively (~21 s, 0 mask-forced, S5);
  the cost of a tram phase is tiny (car halting +0.5, break-even weight ~2.1, S6).
- Yet V3 (w_tram=50, no mask) never serves the tram: T2 shows Q(Tram+rights) is the
  LOWEST of the three actions at 100% of tram-waiting steps although the action is valid
  86.6% of the time — a value-learning/exploration failure, not a weight-magnitude or
  masking failure.

Stage-2 hypothesis: training WITH the tram-service mask makes the agent EXPERIENCE the
tram phase and its (small) cost; combined with a person-equivalent weight, the learned
Q may then rank the tram phase competitively so that, WITHOUT the mask at inference, the
policy still serves trams.

## Variants (stage 2)

| variant | tram_service_mask (train) | T_max | w_tram | max_green | seeds | note |
|---|---|---|---|---|---|---|
| V2mg40 | ON | 60 s | 1 | 40 s | 0/1/2 | CONTROL: mask only, no weighting |
| V4a | ON | 60 s | 10 | 40 s | 0/1/2 | mask + moderate weight |
| V4b | ON | 60 s | 50 | 40 s | 0/1/2 | mask + strong weight (matches V3's weight) |

**V2mg40 (added 2026-09-30, before launch)** isolates the effect of `w_tram`: V4a/V4b use
max_green=40, but stage-1 V2 used max_green=60, so V2 is not a clean control for the
weight. V2mg40 = same mask (T_max=60) and max_green (40) as V4a/V4b but `w_tram=1` (no
weighting). Trainer variant `V2mg40` (`tram_service_mask=True, tram_reward_weight=1.0`),
launched with `--max-green 40`.

Config files: `configs/train_v4a.yaml`, `configs/train_v4b.yaml`.
Trainer support: `train_stage1.py` variants `V2mg40`/`V4a`/`V4b`
(`tram_service_mask=True`, `tram_reward_weight=1`/`10`/`50`). Reward remains total junction
pressure (in − out) with the tram counted w_tram× in the incoming term (no per-phase
attribution). w_tram label: **"hypothetical passenger-equivalent weighting, not Antalya
occupancy data" (PROVISIONAL)**.

## max_green for V4 = 40 s (from the T1 experiment)

Rule: lowest 3x total delay with no increase in 1x car E3 beyond +1 s vs 60 s.
T1 result (1x/3x, seeds 42-51, 08:00-09:00): at 1x, car E3 at max_green=40 is within
+0.3 s of 60 s for every masked/MP controller; at 3x, total delay/veh is lower at 40 s
for V2_s0 (78.6 vs 130.8), V2_s2 (93.8 vs 108.8) and Max-Pressure (97.1 vs 103.5), and
unchanged for V2_s1 (insensitive to max_green). 30 s was mixed (better for MP, worse for
V2_s2), so **40 s** is chosen. (If T1 had been inconclusive the fallback was 60 s.)
NOTE: V4 is TRAINED at max_green=40, so the T1 train/eval mismatch — where V2 (trained at
60) sees a time_in_phase_norm=elapsed/max_green distribution shift when evaluated at
30/40 — does NOT apply to V4.

## Common environment (unchanged from PROTOCOL.md except max_green)

obs v2 (29 features with the tram-wait feature, since the mask is on), masking
(min_green 10, **max_green 40**, yellow 3), reward zone 200 m, trams from the ANTALYAKART
timetable (random 1 h window 06:30-20:30), car density uniform 1x-3.5x (3.5x reuses 3x
route), tram_length_m 33 (PROVISIONAL), delta_time 5, episode 3600 s.

> NOTE (demand levels): the "3.5x" bin maps to the 3x route file
> (`train_stage1.py:38-39`, `"3p5x" -> osm.passenger.rush3x.rou.xml`, no real 3.5x file),
> so the effective sampled levels are {1, 1.5, 2, 2.5, 3, 3} — i.e. the 3x stress level is
> sampled in one third of episodes, not one sixth. The nominal uniform([1..3.5]) spec is
> left unchanged; only this mapping is documented. "3x" here is a demand stress test, not a
> measured rush hour (see CLAUDE.md "Demand provenance").

## Training (unchanged from PROTOCOL.md)

MaskedDQN, net_arch [64,64]; lr 1e-4, batch 32, buffer 50_000, learning_starts 1000,
train_freq 4, gradient_steps 1, target_update 500, gamma 0.99, tau 1.0; exploration
1.0→0.05 over the first 20_000 of 200_000 steps; no warm-start. 200k steps; training
seeds 0/1/2 (6 runs: V4a×3, V4b×3). Checkpoints every 10k; TD loss logged. Output
`models/stage2/<variant>_s<seed>/`. Launch command per run:
`python train_stage1.py --variant V4a --seed 0 --max-green 40 --out-dir models/stage2/V4a_s0`.

## Checkpoint selection (unchanged from PROTOCOL.md Q1)

Validation 1x/2x/3x × seeds 101/102, 08:00-09:00, WITH the mask active (matches
training). Among zero-gridlock checkpoints, lowest mean car E3. Tram delay is NOT a
selection criterion. If a run has no zero-gridlock checkpoint, it is not selected.

## Evaluation — each trained stage-2 model evaluated TWICE

1. **with the mask** (`tram_service_mask=True`, T_max=60) — the trained regime.
2. **without the mask** (`tram_service_mask=False`) — the primary question.

Final evaluation controller list (for later — not this launch):
- **V2mg40, V4a, V4b** — each evaluated WITH and WITHOUT the tram-service mask.
- **stage-1 V2 (selected)** — reference.
- **Max-Pressure (headlink) at max_green 40 AND 60** — reference at both max-green settings.
- **actuated(y3)** and **actuated(y3+skip)** — references.
- plus **dqn_domain_random_s1** (stage-1 reference).

Same grid/metrics as stage-1 final eval (PROTOCOL.md): 1x/2x/3x × seeds 42-51 × windows
08:00-09:00 and 17:00-18:00; metrics as in N1/S2 incl. the S3 delay decomposition and
mw_l1_blocked_frac; paired tests vs Max-Pressure and vs actuated(y3+skip); ambulance 8
hard scenarios (EPL off).

**Primary question:** without the mask, are trams served? (measured by tram junction
delay and phase-1 share of the no-mask evaluation vs the with-mask evaluation and vs V3).

NOTE (obs compatibility): V4 models are trained with the mask, so obs is 29-dim
(includes the tram-wait feature). The no-mask evaluation must keep the 29-dim obs
(feed the tram-wait feature) but NOT force phase 1; i.e. evaluate with the tram-wait
observation present but the forcing disabled. This requires a "mask off, feature on"
eval mode to be added to `evaluation.run_episode` before stage-2 evaluation (not needed
for training).

## DEFERRED — V2 T_max sweep

The optional V2 T_max sweep (T_max ∈ {30, 90} s, seed 0, max_green 40) is **DEFERRED**:
not part of stage 2. Revisit only after V2mg40/V4a/V4b are trained and evaluated.

## This launch (U1)

9 runs: {V2mg40, V4a, V4b} × seeds {0, 1, 2}, 200k steps, checkpoints every 10k, TD loss
logged, max_green=40, N_PAR=6, output `models/stage2/<variant>_s<seed>/`.
