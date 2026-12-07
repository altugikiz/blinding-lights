# Compute estimate for the real-plan study (TRUBA application)

Written 2026-12-06 on branch `real-plan-study`. **All projected numbers are ESTIMATES**, and the
arithmetic is shown. Measurements come from existing artefacts of the final configuration (Study D)
and of the real-plan capacity check. The only new run was **one** timed evaluation episode. No
training was run. Study design: `rl/results/real_plan_study/PREREGISTRATION.md` (commit 4134609).

## 1. Measurements

| quantity | value | source |
|---|---|---|
| RL training wall-clock per run (200 000 steps, final config) | min 63.6 / **median 66.0** / mean 65.8 / max 76.3 min (n = 30) | `rl/results/study_d_logs/V3bD_*.out`, line "DONE … in X min" |
| concurrency during that training | 10 runs at once on this 10-core Mac; 3 batches of 10, each 67–77 min wall-clock (21:58→23:15, 23:15→00:25, 00:25→01:32) | `rl/results/study_d_logs/_sequence.log` |
| training runs in the final-config protocol (Study D) | **30** (w ∈ {10, 30, 100} × mg ∈ {40, 60} × seeds 0–4) | `rl/configs/PROTOCOL_STUDY_D.md` |
| evaluation episode, final config, **single process on an idle machine** | **9.1 s** wall-clock (3.25 s user + 2.39 s sys CPU) | `/usr/bin/time -l python rl/eval_study_d_run.py --label V3bD_w30_mg60_s0 --density 2x --seed 101 --window 0809` (run 2026-12-06); reproduced the stored validation row exactly (E3 10.37, tram 4.8, 951 arrived; `rl/results/study_d/val/per_episode/V3bD_w30_mg60_s0_2x_101_0809_episode.csv`) |
| evaluation episode, **8 in parallel** | 12.2–23.0 s; real-plan TraCI runner 12–23 s; sumo-rl Max-Pressure path 21.9 s | birth→last-write time of `rl/results/real_plan_prep/logs/*.log` (140 episodes, 8 workers, 301 s wall-clock in total) |
| peak memory, evaluation episode | **326 MB** max RSS (peak footprint 270 MB) | same `/usr/bin/time -l` run. On macOS this is the largest single process (Python); the SUMO subprocess's own peak was not separately measured (**unknown**) |
| peak memory, training process | **unknown** (not logged in any training log) | see the estimate in §3 |
| GPU | **not used**: the loaded final model reports `device=cpu`; `torch.cuda.is_available()=False`; SB3 `device="auto"` does not select Apple MPS; the policy is a 2×64 MLP (`Linear 29→64→64→3`) | python check, 2026-12-06 |

## 2. Projected study budget

Assumptions (estimates):
- **20 s CPU per evaluation episode.** This is roughly the upper end of the episode times measured
  under parallel load; the idle single-process time is 9.1 s. 3x episodes and the 5-phase
  controllers may be slower; 20 s is chosen as conservative.
- **Training ≈ 66 min per run**, upper bound 77 min. This assumes the 5-phase training costs about
  the same as the 3-phase one: same 200 000 steps and 3600 s episodes; the decision schedule
  (8 s, then 5 s) gives a similar number of decisions per episode.
- **1 core per run.** SUMO runs as a separate process, but each run is serial.

| block | count | arithmetic | core-hours (estimate) |
|---|---|---|---|
| RL training | 5 runs (seeds 4101–4105, main scenario only) | 5 × 66 min = 330 min (upper 5 × 77 = 385 min) | **5.5** (upper 6.4) |
| σ probe | 5 episodes | 5 × 20 s | 0.03 |
| collapse probe | 5 runs × 20 checkpoints = 100 episodes | 100 × 20 s = 2000 s | 0.56 |
| baseline tuning + RL validation | replica 12 × 8 + MP 2 × 8 + RL 5 × 8 = 152 episodes | 152 × 20 s = 3040 s | 0.84 |
| test evaluation | 8 controllers (5 RL runs incl. candidates, replica, MP+pTSP, fixed-time) × 2 scenarios × 3 densities × 40 episodes = **1920 episodes** | 1920 × 20 s = 38 400 s | **10.7** |
| platform checks on TRUBA | golden + 3-episode determinism spot-check | ≈ 4 × 20 s | < 0.1 |
| **total (pre-registered study)** | | 5.5 + 0.03 + 0.56 + 0.84 + 10.7 + 0.1 | **≈ 17.7** (upper ≈ 18.6) |
| with a 2× margin (smoke tests, reruns after crashes or power loss, debugging) | | 2 × 18.6 | **≈ 37 core-hours** |

**Optional larger variant (NOT pre-registered; only to size the application).** Study D-scale RL:
- w ∈ {10, 30, 100} × 5 seeds × 2 scenarios = 30 training runs = 30 × 77 min ≈ **38.5 core-hours**.
- Evaluating all 30 runs: 30 × 2 × 3 × 40 × 20 s ≈ 40 core-hours.
- Together ≈ 80 core-hours, or ≈ 160 with the 2× margin.

### Wall-clock

| | Mac (10 cores) | 40-core node |
|---|---|---|
| RL training (5 runs in parallel) | ≈ 66–77 min. One run cannot be parallelised; 10 concurrent runs took 64–76 min each in Study D | ≈ 66–77 min (same bound: the length of one run) |
| probes + tuning + validation (257 episodes) | 257 × 20 s / 10 ≈ 8.6 min | 257 × 20 s / 40 ≈ 2.1 min |
| test (1920 episodes) | 1920 × 20 s / 10 ≈ 64 min | 1920 × 20 s / 40 ≈ 16 min |
| **total** | **≈ 2.4 h** (77 + 9 + 64 min) | **≈ 1.6 h** (77 + 2 + 16 min) |
| optional larger variant (30 runs + 7200 test episodes) | 3 training batches ≈ 3.9 h + test ≈ 4 h ≈ **8 h** | 1 batch ≈ 1.3 h + test ≈ 1 h ≈ **2.3 h** |

- **Unknown:** per-core speed of TRUBA CPUs relative to this Apple-silicon Mac. A TRUBA core may be
  slower, so the times above may need scaling. The planned determinism spot-check (§10 of the
  pre-registration) will also give a timing sample there.
- The study is small enough to run on the Mac alone. The value of TRUBA is the optional larger
  variant and robustness re-runs, not a necessity for the pre-registered design.

## 3. Memory

- Evaluation: 326 MB max RSS (Python process), measured. SUMO subprocess: **unknown**, not
  measured separately.
- Training: **unknown**, not logged. Estimate: same order as evaluation (Python + torch + SUMO
  client ≈ 0.3–0.5 GB). The replay buffer adds about 50 000 × (2 × 31 obs + action + reward) ×
  4 B ≈ 13 MB (estimate).
- Per 40-core node, 40 runs × ≈ 0.5 GB ≈ **20 GB** (estimate), plus SUMO processes, whose size is
  unknown.

## 4. Disk

| item | size | source / arithmetic |
|---|---|---|
| one training run in the repo | ≈ 3.8 MB = models (20 checkpoints + final) 2.6 MB + train CSV 40 KB + stdout log 1.1 MB | `du` of `rl/models/study_d/V3bD_w30_mg60_s0/`, `rl/results/study_d_V3bD_w30_mg60_s0_train.csv`, `rl/results/study_d_logs/V3bD_w30_mg60_s0.out` |
| one training run, temporary demand files | ≈ 44 MB per run (≈ 277 episodes × ≈ 160 KB) **outside the repo** (`tempfile.mkdtemp`, not deleted by `rl/train_study_d.py:93`) | episode count from PROTOCOL_ALLRED_B.md (277 episodes / 200 k steps); file size of `gen_2.0_101.rou.xml` = 160 KB |
| one evaluation episode with event logging | ≈ 20 KB | `rl/results/study_d/test/` = 149 MB / 7600 episodes |
| demand files (evaluation) | 160–240 KB each (2x–3x); 20 seeds × 3 densities × 2 scenarios ≈ 120 files ≈ 24 MB | file sizes in `rl/results/real_plan_prep/demand/` |
| **whole pre-registered study** | ≈ 5 × 3.8 MB + 2400 × 20 KB + 24 MB ≈ **0.1 GB** in the repo, + ≈ 0.22 GB temporary | estimate |
| optional larger variant | ≈ 30 × 3.8 MB + 7400 × 20 KB + 24 MB ≈ 0.3 GB, + ≈ 1.3 GB temporary | estimate |

## 5. Software stack (exact versions, `rl/venv`)

- Platform (reference): macOS 27.2.1, arm64 (Apple silicon), 10 cores.
- **Python 3.12.12** (`rl/venv/bin/python`).
- **Eclipse SUMO 1.27.1**: `sumo --version` gives "Build features: Darwin-23.6.0 arm64 AppleClang
  16.0.0.16000026 Release FMI Proj GUI FMT Intl SWIG Parquet Eigen GDAL GL2PS JuPedSim". This is
  a framework install, not pip; `SUMO_HOME=/Library/Frameworks/EclipseSUMO.framework/Versions/Current/EclipseSUMO/share/sumo`.
  On TRUBA, SUMO 1.27.1 must be provided separately (module or build). traci/sumolib must match.
- Direct dependencies imported by the code (`rl/`, `rl/analysis/`, `replay/`):

  | package | version |
  |---|---|
  | torch | 2.14.0 (CPU use only) |
  | stable_baselines3 | 2.9.0 |
  | sumo-rl | 1.4.5 |
  | gymnasium | 1.3.0 |
  | numpy | 2.5.3 |
  | pandas | 3.0.6 |
  | scipy | 1.18.1 |
  | traci | 1.27.1 |
  | sumolib | 1.27.1 |
  | PyYAML | 6.0.3 |
  | cloudpickle | 3.1.2 (imported directly in 3 files; also SB3 model I/O) |

  pytest 9.1.1 is installed, but no file in `rl/` or `replay/` imports it.
- Full `pip freeze` (37 packages): `rl/requirements-lock.txt`.
- **No GPU is needed.**


---

## Amendment 1 update (2026-12-06): 16 RL training seeds, at most 4 workers

The design otherwise stays as in §2. Same per-unit assumptions, all **estimates**: 66 min per
training run (upper 77), 20 s CPU per episode, 1 core per run.

| block | count | arithmetic | core-hours |
|---|---|---|---|
| RL training | 16 runs (4101–4116) | 16 × 66 min = 1056 min (upper 16 × 77 = 1232 min) | **17.6** (upper 20.5) |
| σ probe | 5 episodes | 5 × 20 s | 0.03 |
| collapse probe | 16 runs × 20 checkpoints = 320 episodes | 320 × 20 s = 6400 s | 1.78 |
| validation, selection set (1.5x/2x) | replica 12 × 8 + MP 2 × 8 + RL 16 × 8 = 240 episodes | 240 × 20 s = 4800 s | 1.33 |
| descriptive tuning densities (Amendment 1 g: 1x/2.5x/3x) | (12 + 2) configs × 2 seeds × 2 windows × 3 densities = 168 episodes | 168 × 20 s = 3360 s | 0.93 |
| test evaluation | 19 controllers (16 RL + replica + MP+pTSP + fixed-time) × 2 scenarios × 3 densities × 40 = **4560 episodes** | 4560 × 20 s = 91 200 s | **25.3** |
| platform checks | | | < 0.1 |
| **total** | | 17.6 + 0.03 + 1.78 + 1.33 + 0.93 + 25.3 + 0.1 | **≈ 47.1** (upper ≈ 50.0) |
| with the 2× margin | | 2 × 50.0 | **≈ 100 core-hours** |

**Wall-clock at MAX_WORKERS = 4** (estimate):
- **Training:** 16 runs / 4 = 4 sequential batches × 66–77 min = **4.4–5.1 h**. This assumes one
  run's duration does not grow at 4 concurrent runs; Study D's 66 min was measured with 10
  concurrent runs on this machine.
- **Episodes:** 5 + 320 + 240 + 168 + 4560 = 5293 episodes × 20 s / 4 = 26 465 s = **7.4 h**.
- **Total ≈ 11.8–12.5 h** of machine time, excluding thermal throttling. The fanless machine may
  throttle under sustained load: **unknown**, to be measured in the smoke training.
- At 40 cores: training ≈ 66–77 min (one batch), episodes 5293 × 20 s / 40 ≈ 44 min, total ≈ 2 h.


---

## Amendment 2/3 update (2026-12-06): Kaggle execution, 32 training runs

Measured on Kaggle (platform check, branch `kaggle-runs` @ eb9096e,
`rl/results/platform_check/kaggle/timing.json`): Intel Xeon @ 2.20 GHz, 4 logical CPUs (2
physical), Python 3.12.12, eclipse-sumo 1.27.1, torch 2.14.0+cpu. Batch ("Save Version") sessions
are capped at **12 h**.

| quantity | value | source |
|---|---|---|
| evaluation episode, 1 worker | 13.03 s (156.4 s / 12 episodes) | timing.json `eval.1` |
| evaluation episode, 4 workers | **4.59 s** effective (55.1 s / 12 episodes) | timing.json `eval.4` |
| training, 1 run alone | 20.1 steps/s | smoke.json (10 000 steps in 496.7 s) |
| training, 4 concurrent runs | **15.8 steps/s per run** (63.3 aggregate) | timing.json `train.4` |

Projections (all **ESTIMATES**: training throughput comes from a 10 000-step smoke run with an
early, untrained policy; later throughput may differ):

- **One run** (200 000 steps, 4 in parallel): 200 000 / 15.8 = 12 658 s = **3.52 h**.
- **Training, 32 runs (Amendment 2: 2 arms × 16 seeds), one session lane** (4 runs at a time):
  32 / 4 = 8 waves × 3.52 h = **28.1 h** → 3 sessions of ≤ 12 h (3 + 3 + 2 waves; 3 waves =
  10.55 h fit in one 12 h session with ≈ 0.2 h for the gate and a 0.75 h margin).
- **Three lanes** (round-robin, 11 / 11 / 10 runs): ⌈11 / 4⌉ = 3 waves × 3.52 h = **10.5 h**, one
  session per lane.
- **Determinism gate** at each lane session start: 2 concurrent smoke runs of 10 000 steps at
  ≈ 15.8–20.1 steps/s → 10 000 / 15.8 = 633 s ≈ **0.18 h** (plus bootstrap; its duration is
  **unknown**, not timed in the platform check).
- **Training-health check** (Amendment 2 d): 32 × 2 × 3 + 18 = 210 episodes × 4.59 s = 964 s =
  **0.27 h** on one lane.
- **Phase C test** (for planning; not changed by this update except the RL model count): (32 RL +
  replica + MP+pTSP + fixed-time) = 35 controllers × 2 scenarios × 3 densities × 40 episodes =
  8 400 episodes × 4.59 s = 38 556 s = **10.7 h** on one lane (≈ 3.6 h on three lanes).
- Training core-hours (for reference): 32 × 3.52 h = 112.5 run-hours on 4-run sessions.
- **Unknown:** throughput later in training (episode length grows from ≈ 357 decision steps under the
  untrained policy towards 604 under fixed-time; wall-clock per simulated hour is roughly constant,
  so steps/s may change), Kaggle queueing delays, and whether every Kaggle session gets the same
  CPU type.


---

## Amendment 4 update (2026-12-07): design v2 (Kaggle)

Measured in Phase B v1 (branch `kaggle-runs`, `phase_b/<run>/summary.json`, Intel Xeon @ 2.20 GHz,
4 runs in parallel per session): training **10 967–12 139 s** per 200 000-step run (16.5–18.2
steps/s per run; e.g. eps_4101 11 022.8 s, faithful_4101 12 139.4 s, eps_4110 10 966.6 s,
faithful_4116 11 400.3 s) plus **333–445 s** for the 21-episode collapse probe. So about **3.1–3.5 h
per run**, consistent with the 3.52 h prior.

| block | arithmetic | Kaggle wall-clock (ESTIMATE) |
|---|---|---|
| v2 training, 32 runs (2 arms × 16 seeds), 3 lanes | ⌈11 / 4⌉ = 3 waves × ≈ 3.5 h | **≈ 10.5 h** per lane, one session per lane |
| v2 gate per lane session | CPU check + 2 concurrent 10 000-step v2 smoke runs | ≈ 0.2 h (included in the session above) |
| v2 health check | 32 × 2 × 3 + 18 = 210 episodes × 4.59 s (4 workers) | ≈ 0.3 h (one session) |
| Phase C | (32 v2 + 32 v1 descriptive + 3 baselines) = 67 controllers × 2 scenarios × 3 densities × 40 = 16 080 episodes × 4.59 s | ≈ 20.5 h on one lane, **≈ 6.9 h on 3 lanes** |

- **Unknowns:** v2 steps/s (the deadlock termination shortens deadlocked training episodes, max-red
  adds a few TraCI reads per decision; direction of the net effect unknown until measured);
  evaluation-episode time of gridlocked v1 models (they run the full 3 600 s); Kaggle queueing; CPU
  assignment per session (sessions on a CPU other than Intel Xeon @ 2.20 GHz run nothing and are
  restarted).
- The Mac pilot (Amendment 4 K) and the pre-training tests run on the Mac and are not counted here.
