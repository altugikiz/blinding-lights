# Kaggle self-determinism for RL training (read-only analysis, 2026-12-06)

Question: the Kaggle platform check (branch `kaggle-runs` @ eb9096e,
`rl/results/platform_check/kaggle/`) found Kaggle training **DIFFERENT from the Mac**. Are Kaggle
training runs at least **identical to each other** (self-deterministic), so that Phase B models
can be reproduced on Kaggle?

**Conclusion: SELF_DETERMINISTIC** with the current settings (on the evidence available, see
"Limits"). No Kaggle-only determinism setting is introduced. Every Phase B lane re-checks this at
its start with the determinism gate of `phase_b_kaggle.py` (two concurrent smoke runs, compared
with each other and with `reference/kaggle_smoke_reference.json` by log rows and policy-parameter
hashes).

## Material

From `episodes.tar.gz` / `logs.tar.gz` / `smoke.json` / `timing.json` on eb9096e:

| run | what | log rows |
|---|---|---|
| Kaggle `smoke/run_A` | the Phase A smoke command (`rp_train.py --seed 4101 --steps 10000 --ckpt-interval 2500`), alone | 26 |
| Kaggle `timing/train_k4/copy1..4` | the same command, 4 copies started concurrently | 26 each |
| Mac reference | `rl/cloud/reference/train_log.csv` (Phase A run_A) | 27 |

Policy-parameter hashes (`make_reference.params_sha256`) are recorded for the Kaggle run_A only
(`smoke.json` → `hashes.*.new`). For the 4 concurrent copies `timing.json` stores only
`hashes_equal` **against the Mac reference** (all false); their own hashes and model files were
not pushed, so copy-vs-copy hash equality is **unknown** from the artefacts.

## Kaggle vs Kaggle

All 10 pairs among {run_A, copy1, copy2, copy3, copy4}: **26/26 log rows identical** (all columns
except `wall_s`), incl. `td_loss` printed at full float32 precision (e.g. 3.1692895889282227) and
`ep_reward_scaled` at 6 decimals, `num_timesteps`, demand seed, tram window, metrics.

Because training diverges from the Mac at the first float difference (below) and becomes
macroscopically different within two episodes, an undetected parameter difference between Kaggle
copies would have changed the `td_loss` values or the episode boundaries within 10 000 steps. The
identical logs over 9 676 steps (≈ 2 170 gradient updates) are therefore strong evidence that the
copies were bitwise equal — but not a hash proof.

## Kaggle vs Mac (size of the divergence)

| log row (episode) | num_timesteps Mac / Kaggle | ep_reward_scaled | td_loss Mac / Kaggle |
|---|---|---|---|
| 1–4 | equal | equal | equal (row 4 = first loss, 3.0217912197113037) |
| **5 (first diverging row)** | 1936 / 1936 | equal (−3262.928182) | 3.1692893505096436 / 3.1692895889282227 (|Δ| 2.4e-7, rel 7.5e-8 ≈ 1 float32 ulp) |
| 6 | 2202 / 2202 | equal | equal (3.273780584335327) |
| 7 | 2576 / 2585 | −1540.59 / −1677.81 (|Δ| 137.2) | 3.525 / 2.845 |
| 8–26 | drift apart (Δ episode end up to 487 steps by row 22) | |Δ| 46–1462 per episode | rel |Δ| up to 0.86 |

So the first difference is a 1-ulp difference in one reported loss at ≈ 1 900 steps (≈ 225
gradient updates after `learning_starts` 1 000); by episode 7 a greedy action flips and the
trajectories separate. Mac has 27 episodes in 10 000 steps, Kaggle 26.

Max |Δ| of policy parameters Kaggle run_A vs Mac (`smoke.json` `params_max_abs_diff`):

| checkpoint | max abs param diff |
|---|---|
| ck_2500 | 7.36e-4 |
| ck_5000 | 3.20e-2 |
| ck_7500 | 9.85e-2 |
| ck_10000 | 1.43e-1 |
| final | 1.44e-1 |

Simulation, baselines, golden, demand and the tuning selection are byte-identical to the Mac
(platform check); only gradient arithmetic differs (different CPU: Intel Xeon x86_64 vs Apple
arm64; different BLAS/vectorised kernels). A Mac model and a Kaggle model of the same seed are
therefore different models; all study models must come from one platform (Amendment 3).

## Torch threading / determinism configuration (as of c0d00a8)

| where | setting |
|---|---|
| `rl/real_plan_study/rp_train.py` `main()` | `th.set_num_threads(1)` (one intra-op thread per run) |
| `rp_train.py` | no `torch.set_num_interop_threads`, no `torch.use_deterministic_algorithms`, no `torch.backends.*` flags (CPU only, no cuDNN) |
| `rp_train.py` / `rp_masked_dqn.py` | seeding through SB3 `seed=` (python, numpy, torch, action space); env generator `default_rng(1000 + seed)`; SUMO `--seed` = training seed |
| `rl/cloud/platform_check.py`, `rp_batch.py`, `kaggle_bootstrap.sh` | no `OMP_NUM_THREADS` / `MKL_NUM_THREADS` / `OPENBLAS_NUM_THREADS` set; `rp_batch.py` only reads `MAX_WORKERS` |
| evaluation (`rp_controllers.py`) | `predict(deterministic=True)`; no thread setting (inference only; evaluation is byte-identical to the Mac anyway) |

With one intra-op thread the reduction order of every torch op is fixed for a given CPU and
library build, which is consistent with the observed Kaggle-vs-Kaggle equality and with the Mac's
own 4-copy equality (`smoke/SMOKE_SUMMARY.md`).

## Decision

- SELF_DETERMINISTIC → **no Kaggle-only determinism setting**; Mac behaviour and the golden
  regression are untouched.
- The Kaggle smoke reference `rl/cloud/reference/kaggle_smoke_reference.json` is built from
  eb9096e (Kaggle run_A log rows and its 5 policy-parameter hashes).
- Because copy hashes were not recorded, the Phase B runner's gate verifies hash equality on
  Kaggle at the start of every lane session: two concurrent smoke runs must have identical log
  rows and identical hashes, and both must equal the reference. A lane whose gate fails stops
  without training and pushes the gate report.
- Fallback if a gate ever fails (not implemented; would need its own amendment): an opt-in
  environment variable setting `OMP_NUM_THREADS=MKL_NUM_THREADS=1`,
  `torch.set_num_interop_threads(1)` and `torch.use_deterministic_algorithms(True)` for Kaggle
  runs only, with a new Kaggle reference built by the first gate run.

## Limits

- Copy-vs-copy model hashes: unknown (not recorded on eb9096e); checked by the gate instead.
- Determinism over a full 200 000-step run (vs 10 000 steps) is not tested directly; resumes are
  not used across sessions (an incomplete run is re-run from scratch), and the gate repeats the
  10 000-step check in every session.
- Whether different Kaggle hosts (CPU stepping, kernel) give the same floats: the platform check
  ran on one host; each lane's gate compares against the eb9096e reference, so a different host
  that computes differently would fail the gate rather than mix models.
