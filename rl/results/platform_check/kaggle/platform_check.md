# Platform check — verdict: **DIFFERENT**

Machine: Intel(R) Xeon(R) CPU @ 2.20GHz, 4 logical CPUs, Linux-6.18.55+-x86_64-with-glibc2.39; Python 3.12.12; Eclipse SUMO sumo 1.27.1 (venv eclipse-sumo); torch 2.14.0+cpu, numpy 2.5.3, SB3 2.9.0. Repo HEAD `c0d00a8`. Workers 4.

| section | verdict | key facts |
|---|---|---|
| 1 golden | IDENTICAL | golden PASS; 38/38 fields exact |
| 2 verification (20) | IDENTICAL | 20/20 episodes; metric files byte-identical 20; columns exact 44/44; greens identical 20/20; 102.1 s; demand regen 15/15 byte-exact |
| 3 tuning selection (112) | IDENTICAL | 112/112 episodes; metric files byte-identical 112; columns exact 42/42; greens identical 112/112; 512.4 s; frozen selection identical (replica:3:20, mp:headlink), yaml values identical |
| 4 smoke training | DIFFERENT | log rows exact 5/27 (new 26); hashes equal 0/5; 505.5 s, 20.1 steps/s |
| 5 timing | DIFFERENT | best workers 4; concurrent smoke copies hash-equal 0/4 |

## Timing (measured)

| workers | s per evaluation episode (throughput) |
|---|---|
| 1 | 13.03 |
| 2 | 8.34 |
| 3 | 6.02 |
| 4 | 4.59 |

| workers | training steps/s per run | aggregate |
|---|---|---|
| 1 | 20.1 | 20.1 |
| 4 | 15.8 | 63.3 |

## Projections (ESTIMATES)

- training_32runs_1_session: runs=32, steps_per_run=200000, parallel_per_session=4, hours_per_run=3.52, waves=8, wall_h=28.1, 12h_sessions_needed_per_lane=3
- training_32runs_3_session: runs=32, steps_per_run=200000, parallel_per_session=4, hours_per_run=3.52, waves=3, wall_h=10.5, 12h_sessions_needed_per_lane=1
- training_16runs_1_session: runs=16, steps_per_run=200000, parallel_per_session=4, hours_per_run=3.52, waves=4, wall_h=14.1, 12h_sessions_needed_per_lane=2
- training_16runs_3_session: runs=16, steps_per_run=200000, parallel_per_session=4, hours_per_run=3.52, waves=2, wall_h=7.0, 12h_sessions_needed_per_lane=1
- training_32runs_1_session_1_worker: wall_h=88.4
- training_16runs_1_session_1_worker: wall_h=44.2
- health_check_1_session: episodes=210, workers=4, s_per_episode=4.59, wall_h=0.27
- health_check_3_session: episodes=210, workers=4, s_per_episode=4.59, wall_h=0.09

projections are estimates: training throughput from the 10 000-step smoke run (early, untrained policy); evaluation from 12 rl_random/mp:full episodes at 1x/2x/3x.

The 32-run figures depend on Amendment 2 (two arms, eps and faithful, x 16 seeds = 32 trainings; approved, to be committed as the first step of Phase B before any training). The 16-run figures are the committed pre-registration (Amendment 1 a). The health-check count (32 models x 2 seeds x 3 densities + 18) also assumes Amendment 2.

## Details

Per-section JSON files hold every comparison (mismatching columns with exact counts, max absolute and relative differences, differing green files, log rows, hashes, max parameter difference). `episodes.tar.gz` holds the re-run episode CSVs, green files and train logs; `logs.tar.gz` the console logs.

Tolerances (fixed before any non-Mac run): episode float columns abs <= 0.01 or rel <= 1e-06; integer columns, strings and green files exact; smoke log float rel {'ep_reward_scaled': 0.0001, 'td_loss': 0.001, 'car_e3': 1e-06, 'tram_delay': 1e-06}, other log fields exact; parameters abs <= 1e-05.
