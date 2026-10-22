# Demo replays — index

> **A single fixed demo episode does not reflect the study result.** Each row below is
> **one deterministic episode**; percentiles locate it inside its stored test cell for
> context only. The pre-registered statistical conclusions live in
> `rl/results/RESULTS.md` and `rl/results/ambulance_final/`.

There are **26 demo replays**: **18 pre-fixed demos** (episodes fixed in advance), **4
representative (median-improvement) demos**, and **4 benefit-conditional demos** (median among
episodes where the rule helped). See "Demo groups" below.

## The 18 pre-fixed demos
> These are the originally fixed demo episodes. **They are atypical for the RL ambulance case:**
> the RL `ambulance_2x` episode's ON−OFF improvement sits at the **~97th percentile** of the
> study's RL 2x paired improvements (see the A4 table) — i.e. an unusually large reduction, not a
> typical one. For a typical within-controller effect use the representative demos below.

## All replays
| scenario | controller | car E3 (s) | tram (s) | amb time-loss (s) | amb halt (s) | gridlock | coll | tele | int.warn | notclr | car-E3 %ile | tram %ile | valid | stored cmp (m/na/mm) | size |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| normal_1x | RL | 8.32 | 3.7 |  |  | 0 | 0 | 0 | 0 | 0 | 27.5 | 7.5 | PASS | 11/2/0 | 409.0 KB |
| dense_2x | RL | 9.29 | 5.4 |  |  | 0 | 0 | 0 | 3 | 4 | 20.0 | 52.5 | PASS | 11/2/0 | 810.2 KB |
| high_3x | RL | 10.93 | 3.1 |  |  | 0 | 0 | 0 | 0 | 16 | 22.5 | 0.0 | PASS | 11/2/0 | 1232.8 KB |
| ambulance_2x_off | RL | 9.607 | 4.0 | 39.2 | 27.0 | 0 | 0 | 0 | 0 | 2 | 53.8 | 19.4 | PASS | 8/5/0 | 815.3 KB |
| ambulance_2x_on | RL | 9.662 | 4.0 | 15.7 | 7.0 | 0 | 0 | 0 | 0 | 3 | 52.5 | 17.5 | PASS | 8/5/0 | 815.2 KB |
| ambulance_1x_on_baha_north | RL | 8.904 | 4.9 | 14.8 | 8.0 | 0 | 0 | 0 | 0 | 0 | 76.2 | 36.9 | PASS | 8/5/0 | 413.8 KB |
| ambulance_1x_on_meltem_east | RL | 8.899 | 4.9 | 10.8 | 4.0 | 0 | 0 | 0 | 0 | 0 | 75.6 | 36.9 | PASS | 8/5/0 | 413.8 KB |
| ambulance_1x_on_baha_south | RL | 8.817 | 4.9 | 7.2 | 0.0 | 0 | 0 | 0 | 0 | 0 | 65.0 | 36.9 | PASS | 8/5/0 | 412.6 KB |
| ambulance_1x_on_meltem_west | RL | 8.873 | 4.9 | 1.9 | 0.0 | 0 | 0 | 0 | 0 | 0 | 71.9 | 36.9 | PASS | 8/5/0 | 413.2 KB |
| normal_1x | MPpTSP | 7.05 | 1.88 |  |  | 0 | 0 | 0 | 0 | 0 | 50.0 | 25.0 | PASS | 11/2/0 | 399.3 KB |
| dense_2x | MPpTSP | 8.64 | 3.18 |  |  | 0 | 0 | 0 | 0 | 2 | 5.0 | 25.0 | PASS | 11/2/0 | 798.0 KB |
| high_3x | MPpTSP | 10.64 | 5.36 |  |  | 0 | 0 | 0 | 0 | 8 | 7.5 | 62.5 | PASS | 11/2/0 | 1218.5 KB |
| ambulance_2x_off | MPpTSP | 9.374 | 2.49 | 15.8 | 1.0 | 0 | 0 | 0 | 0 | 3 | 69.4 | 12.5 | PASS | 8/5/0 | 801.9 KB |
| ambulance_2x_on | MPpTSP | 9.281 | 2.6 | 15.2 | 0.0 | 0 | 0 | 0 | 0 | 1 | 59.4 | 13.1 | PASS | 8/5/0 | 801.8 KB |
| ambulance_1x_on_baha_north | MPpTSP | 7.501 | 5.18 | 5.7 | 0.0 | 0 | 0 | 0 | 0 | 0 | 75.0 | 93.8 | PASS | 8/5/0 | 406.2 KB |
| ambulance_1x_on_meltem_east | MPpTSP | 7.513 | 5.18 | 5.3 | 0.0 | 0 | 0 | 0 | 0 | 0 | 76.2 | 93.8 | PASS | 8/5/0 | 406.5 KB |
| ambulance_1x_on_baha_south | MPpTSP | 7.569 | 5.18 | 7.8 | 0.0 | 0 | 0 | 0 | 0 | 0 | 80.0 | 93.8 | PASS | 8/5/0 | 406.5 KB |
| ambulance_1x_on_meltem_west | MPpTSP | 7.194 | 4.47 | 1.2 | 0.0 | 0 | 0 | 0 | 0 | 0 | 48.1 | 86.2 | PASS | 8/5/0 | 405.1 KB |

## Ambulance demos — A4 percentiles
Absolute time-loss percentile is within the matching controller × density × rule cell.
Paired ON−OFF improvement (s) = stored OFF − demo ON time-loss for this exact
(seed, window, approach); its percentile is among the study's paired improvements.

| scenario | controller | amb time-loss (s) | abs. %ile in cell | ON−OFF improve (s) | improve %ile (pooled) | improve %ile (approach) |
|---|---|---|---|---|---|---|
| ambulance_2x_off | RL | 39.2 | 98.1 | 23.5 | 96.9 | 97.5 |
| ambulance_2x_on | RL | 15.7 | 96.9 | 23.5 | 96.9 | 97.5 |
| ambulance_1x_on_baha_north | RL | 14.8 | 98.8 | 0.0 | 0.6 | 2.5 |
| ambulance_1x_on_meltem_east | RL | 10.8 | 94.4 | 0.0 | 0.6 | 0.0 |
| ambulance_1x_on_baha_south | RL | 7.2 | 85.6 | 0.0 | 0.6 | 0.0 |
| ambulance_1x_on_meltem_west | RL | 1.9 | 13.8 | 22.0 | 96.2 | 97.5 |
| ambulance_2x_off | MPpTSP | 15.8 | 65.0 | 0.6 | 56.9 | 35.0 |
| ambulance_2x_on | MPpTSP | 15.2 | 98.1 | 0.6 | 56.9 | 35.0 |
| ambulance_1x_on_baha_north | MPpTSP | 5.7 | 80.0 | 0.0 | 0.0 | 0.0 |
| ambulance_1x_on_meltem_east | MPpTSP | 5.3 | 79.4 | 0.0 | 0.0 | 0.0 |
| ambulance_1x_on_baha_south | MPpTSP | 7.8 | 88.8 | 0.0 | 0.0 | 0.0 |
| ambulance_1x_on_meltem_west | MPpTSP | 1.2 | 0.0 | 0.0 | 0.0 | 0.0 |

## The demo is one episode, not the study result
In the **pre-registered study** (`rl/results/ambulance_final/summary.csv`) **both** controllers
reduce ambulance zone time-loss by about **64–68%** at 1x/2x: RL 10.64→3.44 s (−67.6%) at 1x, 11.95→4.07 s (−66.0%) at 2x; MP+pTSP 10.27→3.60 s (−64.9%) at 1x, 12.68→4.59 s (−63.8%) at 2x.
In **this single 2x demo episode** (seed 9021, window 0809, baha_north) the reduction is atypical: MP+pTSP 15.8→15.2 s (small), RL 39.2→15.7 s (large). A single episode is not the paired study mean — see the A4 percentiles above for where this episode sits.

## Observed max speed / lane-limit ratio per vehicle class (all demos)
| class | max speed/limit |
|---|---|
| emergency | 1.0 |
| passenger | 1.366 |
| tram | 1.0 |

SUMO's default `speedFactor` (passenger `norm(1.0, 0.1)`) lets drivers exceed the posted
limit by design; the recorder's speed check uses lane limit × the vehicle's own
`speedFactor` + 1 m/s (see `../CONTRACT.md`). Ambulance departs follow PROTOCOL_AMBULANCE_FINAL
and are identical for the OFF/ON pair. See `../README.md` and `../CONTRACT.md`.

## Representative (median-improvement) demos
Four demos added later (`select_representative.py` + `make_representative.py`), selected
**mechanically** from the stored ambulance-final per-episode data (`representative_selection.json`):
for each controller independently at 2x, the (seed, window, approach) pair whose OFF−ON ambulance
zone time-loss improvement is **closest to that controller's 2x median** (ties → lowest seed, then
window 0809<1700, then approach baha_north<meltem_east<baha_south<meltem_west).

> **Representative episodes are selected independently per controller to illustrate a typical
> within-controller ambulance ON/OFF effect; they are not a matched RL-versus-MP+pTSP comparison.**

Selected pairs (tie-break used for RL):
- **RL `V3bD_w30_mg60_s0`**: seed 9021, window 0809, **baha_south** (depart 932.2 s).
- **MP+pTSP mg60 D100 (`MPpTSP`)**: seed 9021, window 0809, **meltem_east** (depart 1720.8 s).

| folder | amb time-loss OFF→ON (s) | ON−OFF improve (s) | abs. time-loss %ile (ON) | improve %ile (pooled) |
|---|---|---|---|---|
| ambulance_2x_representative_{off,on}_RL | 16.0 → 16.0 | 0.0 | 97.5 | 0.0 |
| ambulance_2x_representative_{off,on}_MPpTSP | 7.2 → 7.2 | 0.0 | 77.5 | 0.0 |

**Correction — these median demos are NOT "unobstructed".** At 2x the **median paired improvement
is 0 s for both controllers** (`rl/results/ambulance_final/EFFECT_DISTRIBUTION.md`: V3bD 2x
51.2 % zero / 48.8 % positive / 0 % negative; MP+pTSP 2x 56.9 % / 43.1 % / 0 %), so a
median-selected pair shows **no rule effect by construction**. The RL representative episode has
time-loss **16.0 s both OFF and ON** — the ambulance is **delayed but not helped** (its 16.0 s ON
time-loss is the 97.5th percentile of the RL 2x ON cell, i.e. among the *most* delayed), not
unobstructed. MP+pTSP's is **7.2 s both ways**. For episodes where the rule *does* help, see the
**benefit-conditional demos** below.

**Study result (not the demo).** In the pre-registered study
(`rl/results/ambulance_final/summary.csv`) **both** controllers reduce **mean** ambulance zone
time-loss by **≈64–68% at 1x/2x**: RL 10.64→3.44 s (−67.6%) at 1x, 11.95→4.07 s (−66.0%) at 2x;
MP+pTSP 10.27→3.60 s (−64.9%) at 1x, 12.68→4.59 s (−63.8%) at 2x (paired A1 verdict passes). The
mean is pulled up by the ~44–49 % of episodes where the rule helps (2x positive-improvement mean
≈16–19 s); the median is 0 because the other ~51–57 % are unaffected. A single demo episode — of
any group — is not that paired study mean.

## Demo groups — what each shows
| group | folders | selection | what it shows |
|---|---|---|---|
| **pre-fixed** | 18 (the first demo set) | episodes fixed in advance | general playback; the RL `ambulance_2x` improvement is **atypically large** (~97th percentile of the RL 2x positive improvements) |
| **median-representative** | 4 | median over **all** 2x pairs | at 2x the median improvement is **0 s** → **no rule effect** (RL delayed-but-not-helped 16.0 s both ways; MP+pTSP 7.2 s both ways) |
| **benefit-conditional** | 4 | median among 2x pairs where the rule **helped** (improvement > 0) | a **typical helped** episode: RL 28.7→12.5 s (−16.2 s), MP+pTSP 19.2→2.1 s (−17.1 s) |

## Benefit-conditional demos
Four demos (`select_benefit_example.py` + `make_benefit_example.py`) selected **mechanically** from
the stored per-episode data (`benefit_example_selection.json`): per controller at 2x, among pairs
with improvement > 0.1 s, the pair whose improvement is **closest to the median of those positive
improvements** (ties → lowest seed, then window 0809<1700, then approach order).

> **Example selected among episodes where the priority rule helped (improvement > 0): median of
> positive improvements. Visualisation choice made after inspecting results; episodes where the
> rule did not help are deliberately excluded; not a statistical result.**

Selected pairs:
- **RL `V3bD_w30_mg60_s0`**: seed 9023, window 0809, **baha_north** (depart 1735.0 s); positive
  median 16.2 s; tie-break used.
- **MP+pTSP (`MPpTSP`)**: seed 9031, window 0809, **baha_north** (depart 2469.3 s); positive
  median 17.1 s.

| folder | amb time-loss OFF→ON (s) | ON−OFF improve (s) | abs. time-loss %ile (ON) |
|---|---|---|---|
| ambulance_2x_benefit_example_{off,on}_RL | 28.7 → 12.5 | 16.2 | — |
| ambulance_2x_benefit_example_{off,on}_MPpTSP | 19.2 → 2.1 | 17.1 | — |
