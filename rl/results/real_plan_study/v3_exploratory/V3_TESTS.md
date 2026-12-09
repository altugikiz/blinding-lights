# v3 exploratory — pre-Kaggle tests (PREREGISTRATION Amendment 5.2, tests (a)–(e))

Date 2026-12-09, reference Mac (Apple silicon, rl/venv, SUMO 1.27.1; on battery with `caffeinate`,
≤ 4 processes). **EXPLORATORY.** Validation seeds 101/102 and training seeds only. No evaluation
seed was used: neither 10001–10020 nor 20001–20020. Scratch training runs and scratch episodes
are **NOT FOR ANALYSIS**. Some of them drive Phase B v2 models in v3 mode: those are pipeline
checks, not v3 results.

- Harnesses: `rl/real_plan_study/v3/test_v3.py` and `test_v3_jobs.py` (pytest, no SUMO), and
  `v3_tests.py` (SUMO/training).
- Raw outputs: `tests/{a_smoke,a_eval,bc,d,e}.json`.

**Result: all tests PASS.**

| test | result |
|---|---|
| unit, pytest `test_v3.py` (14) + `test_v3_jobs.py` (13) | **27/27 PASS**. Covered: frozen replica parameters (3 s, 20 m) read from `frozen_baselines.yaml`; extension past 8 s then gap-out at 23 s; extension at 8/13/18/23/28 s, ending exactly at max 30 s (hold invalid there); no extension without detector demand; flag off = v2 mask; inert without enforcement; 60 s tram force has precedence and ends the forced green; another overdue phase is deferred, not fired, and fires after the gap-out; a freely chosen green is not actuated; episode end closes a forced green; eps-arm exploration draws only the forced hold (200/200); seed guard; frozen job list (hash, byte-exact regeneration, structure, v2 model hashes = Phase C, reference hashes, tamper refusal); runner CLI refusals |
| (a) v2 training, flag off (`a_smoke.json`) | **PASS**. `rp_train.py --seed 4101 --steps 10000 --ckpt-interval 2500 --design v2 --arm eps` with the current code, both with the flag absent and with `--forced-green fixed`, equals the reference run made from a clean worktree of the code **before any v3 change** (`tests/v2_pre_change_smoke_ref.json`): policy-parameter sha256 of ck 2 500/5 000/7 500/10 000 + final, train_log (26 rows, excl. wall-clock) and action_log identical |
| (a) v2 evaluation path (`a_eval.json`) | **PASS**. The 4 Phase C gate episodes (`eps_4101` 1x, `eps_4102` 3x, `faithful_4101` 3x, `replica:3:20` 1x; main, seed 101, 0809) equal `phase_b_v2/health/health_episodes.csv` @ kaggle-runs 831acc1 in all 33 fields each |
| (b) forced green extends and ends correctly (`bc.json`) | **PASS**. Scripted policy that wants to leave P3/P4 at every decision; v3 mode, main, seed 101, 0809. **2x:** 32 forced greens; 30 extended past 8 s; 88 extension decisions, all with a 20 m detector crossing < 3 s ago and elapsed < max; ends: 28 gap-outs (all with gap ≥ 3 s), 3 at max green (all exactly at max), 1 by the 60 s tram force; actuated length 8–30 s, mean 21.4 s. **3x:** 31 forced greens, 29 extended, 132 extension decisions (all detector-valid), 8 gap-outs, 21 max-outs, 1 tram force, 1 still running at 3 600 s; mean 27.2 s. 0 rule violations. Of the extension decisions, 85/88 (2x) and 132/132 (3x) also had a vehicle in the 200 m zone. The extension test is the replica's detector-gap test, so a vehicle that just crossed the 20 m detector and left the zone still extends, as in the replica. **Contrast, v2 mode (same policy and episodes):** every max-red forced green lasted exactly 8 s (34/34 at 2x, 34/34 at 3x), the mechanism v3 changes |
| (c) actions masked during an extension (`bc.json`) | **PASS**. Scripted episodes: at every extension decision (88 + 132) the mask was {hold} only (PT included in the masked actions), the policy wanted another phase, and hold was executed. **Training env** (`RPEnv`, v3 mode, Phase B v2 model `eps_4102`, main 2x, seed 101): at all 102 extension steps the mask was one-hot hold; the masked greedy choice was hold 102/102; a deliberately submitted switch was replaced by hold 102/102 and counted invalid. The eps-arm exploration test is in the unit tests |
| (d) baselines byte-identical (`d.json`) | **PASS**. The 112-episode tuning-selection set (14 controller specs incl. every replica variant, which now goes through the refactored `MunicipalReplica.extends`) with `design="v2"` through `rp_batch.py` vs the stored `tuning/selection/`: every v1 field equal 112/112, green logs byte-equal 112/112, enforced max-red firings 0. Shadow counts are unchanged from Phase B v2 (67 points / 30 differ). Flag inert: `replica:3:20` 2x, `mp:headlink` 3x and `fixed` 3x run with `forced_green="actuated"` and max-red not enforced equal the same episodes with the flag off (52 fields + green logs; 0 forced greens) |
| (e) v3 training smoke deterministic (`e.json`) | **PASS**. `rp_train.py --seed 5101 --steps 10000 --ckpt-interval 2500 --design v2 --arm eps --forced-green actuated`, twice concurrently: identical policy hashes (5 files), train_log (26 rows) and action_log. In those 26 scratch episodes the rule fired 738 times, with 2 241 extension decisions. Saved as the Mac reference `rl/cloud/reference/v3/mac_smoke_v3.json` |

Timing (Mac; for the compute estimate only): with the four smoke runs of (a) and (e) running
concurrently, the v2 pair took 209 s and the v3 pair 258 s (×1.23).

## Existing test suite (re-run on the v3 code, 2026-12-09)

All PASS. No tracked file changed (`git status` before/after identical except new v3 files).

| suite | result |
|---|---|
| golden regression (`rl/evaluation.py`) | PASS (821 / 20.65 / 8.73) |
| `phase_c/test_phase_c.py` (pytest) | 18/18. This includes `test_make_jobs_reproduces_frozen_file` with `$KAGGLE_RUNS` set to a worktree of `origin/kaggle-runs`: the frozen Phase C `jobs.json` is unchanged |
| `rl/test_h.py` (pytest) | 6/6 |
| `rp_v2_tests.py unit` (max-red scheduler unit tests) | 22/22 (`all_pass`). `phase_b_v2_tests/unit.json` was rewritten byte-identical |
| `rp_phase_b_tests.py` (shape, faithful, epsilon, determinism, resume; v1 path) | `all_pass` true. The faithful arm reproduces the Phase A smoke reference (hashes + log) |
| legacy scripts `test_v2_mask.py`, `test_tram_routes.py`, `analysis/test_{green_only,all_red,tram_weight,mp_tsp,mp_ptsp,ambulance_final,event_log}.py` | all PASS (every printed check PASS, 0 FAIL) |
| v3 pytest (`v3/test_v3.py`, `v3/test_v3_jobs.py`) | 27/27 |

Not re-run: `analysis/study_d_test.py`, `allred_b_test.py` and `allred_c_test.py`. They are
aggregation scripts that rebuild committed result CSVs of earlier studies, not tests, and they do
not touch the real-plan code.
