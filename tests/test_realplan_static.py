"""
test_realplan_static.py — conflict check of the two real-plan SUMO programs, through the existing
function rl/real_plan_study/rp_verify.py static_check() (VERIFICATION.md §A).

static_check() takes every state of both programs (main `real_plan_uturn_sens` and sensitivity
`real_plan`: 5 greens + 20 yellow + 20 all-red = 45 states each) and counts:
  * conflicts: pairs of moving links (G, g, y) that are foes in the junction's request table or in
    the TraCI internal foes (rp_episode.CONFLICTS, from rl/results/real_plan_prep/foes.json),
    excluding pairs that leave from the same lane. Permissive 'g' gets no exception: any foe pair
    moving at once counts;
  * transition issues: r->y, a link losing green without yellow, a continuing link not G during
    yellow, and all-red not equal to "G only for links green in both phases".
No SUMO process is started, but importing the study modules needs SUMO_HOME (traci on sys.path).
"""
from __future__ import annotations

import collections
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not os.environ.get("SUMO_HOME"),
                                reason="SUMO_HOME not set (the study modules import traci from SUMO's tools)")


@pytest.mark.req("FR-02", "FR-04")
def test_realplan_programs_have_no_conflicting_moving_links():
    sys.path.insert(0, str(REPO / "rl" / "real_plan_study"))
    import rp_verify

    assert len(rp_verify.rp_episode.CONFLICTS) > 0, "empty foe set: the check would be vacuous"
    res = rp_verify.static_check()
    assert collections.Counter(r["scenario"] for r in res) == {"main": 45, "sens": 45}
    bad = [r for r in res if r["conflicts"] or r["transition_issues"]]
    assert not bad, bad
