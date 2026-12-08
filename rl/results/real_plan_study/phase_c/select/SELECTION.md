# Phase C select stage — DRY RUN, NOT FOR ANALYSIS

Rule: PHASE_C_PLAN.md §1.1 (PREREGISTRATION §4a → PROTOCOL_ALLRED_B + addendum §1–§7; Amendment 2 c; Amendment 4 corrigendum 2). CPU `Apple M4`. Validation seeds only. PROVISIONAL demand and network.

**Checks:** PASS

| baseline | car E3 | tram | gridlocks | collisions | teleports |
|---|---|---|---|---|---|
| replica:3:20 | 24.392 | 5.180 | 0 | 0 | 0 |
| mp:headlink | 22.386 | 5.511 | 0 | 0 | 0 |

## arm eps (PRIMARY): eligible 0, non-dominated 0, **k = 0** candidates []

| model | car E3 | tram | gridlocks | coll | tele | collapsed | alternation-like (share) | eligible | non-dominated | candidate | dominated by |
|---|---|---|---|---|---|---|---|---|---|---|---|
| eps_4101 | 154.779 | 6.790 | 8 | 0 | 0 | 0 |  (unknown (dry run: probe seed >= 10000 refused)) | 0 | 0 | 0 |  |
| eps_4102 | 180.197 | 4.180 | 8 | 0 | 0 | 0 |  (unknown (dry run: probe seed >= 10000 refused)) | 0 | 0 | 0 |  |

## arm faithful (secondary, descriptive): eligible 0, non-dominated 0, **k = 0** candidates []

| model | car E3 | tram | gridlocks | coll | tele | collapsed | alternation-like (share) | eligible | non-dominated | candidate | dominated by |
|---|---|---|---|---|---|---|---|---|---|---|---|
| faithful_4101 | 89.049 | 25.561 | 4 | 0 | 0 | 0 |  (unknown (dry run: probe seed >= 10000 refused)) | 0 | 0 | 0 |  |

**Primary arm: no eligible RL candidate** (§4a; RL failure criterion (i), §11). The evaluation still runs for every controller.
