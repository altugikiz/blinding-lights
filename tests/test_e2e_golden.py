"""
test_e2e_golden.py — end-to-end test scenario: the golden regression, run through its existing
entry point `python rl/evaluation.py` (which calls golden_check(verbose=True, force=True)).

The scenario is the whole evaluation chain: T3 tram route generation (rl/make_tram_routes.py),
one SUMO 1.27.1 episode under TraCI (actuated(y3+skip) controller, 1x demand, seed 42,
08:00-09:00, sumo/osm.net.xml.gz), tripinfo parsing and the junction-zone delay tracker, then
the comparison with the recorded golden values (GOLDEN in rl/evaluation.py):
arrived 821 (tolerance 0), tram_delay_mean 20.65 s (± 0.05), e3_mean 8.73 s (± 0.05).

Skipped (not failed) when SUMO is not installed: SUMO_HOME unset or no sumo binary found.
The expected values are read from rl/evaluation.py and pinned below; this file does not change them.
"""
from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
EVALUATION = REPO / "rl" / "evaluation.py"

# The values the project's records refer to as "821 / 20.65 / 8.73" (SETUP.md §4).
DOCUMENTED = {"arrived": (821, 0), "tram_delay_mean": (20.65, 0.05), "e3_mean": (8.73, 0.05)}


def _sumo_bin():
    """rl/sumo_bin.py, the resolver the launch code uses (loaded by path: rl/ is not put on sys.path)."""
    spec = importlib.util.spec_from_file_location("sumo_bin", REPO / "rl" / "sumo_bin.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def _sumo_binary():
    """The binary the episode starts (SUMO_HOME is required: evaluation.py imports SUMO's tools)."""
    if not os.environ.get("SUMO_HOME"):
        return None
    sb = _sumo_bin()
    return Path(sb.sumo_binary("sumo")) if sb.sumo_available("sumo") else None


SUMO = _sumo_binary()
needs_sumo = pytest.mark.skipif(SUMO is None, reason="SUMO is not installed (SUMO_HOME unset or no "
                                                     "sumo binary found); see SETUP.md §3")


def _golden_constants() -> dict:
    """GOLDEN from rl/evaluation.py (importing it needs SUMO_HOME, so only after the skip check)."""
    spec = importlib.util.spec_from_file_location("evaluation_for_golden_test", EVALUATION)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.GOLDEN


@needs_sumo
@pytest.mark.req("FR-14", "NFR-01", "NFR-02")
def test_golden_regression_end_to_end():
    g = _golden_constants()
    expected = {"arrived": (g["arrived"], g["arrived_tol"]),
                "tram_delay_mean": (g["tram_delay_mean"], g["tram_delay_tol"]),
                "e3_mean": (g["e3_mean"], g["e3_tol"])}
    assert expected == DOCUMENTED, "GOLDEN in rl/evaluation.py differs from the documented values"

    r = subprocess.run([sys.executable, str(EVALUATION)], cwd=REPO, capture_output=True, text=True,
                       encoding="utf-8", timeout=900, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    out = r.stdout + r.stderr
    assert r.returncode == 0, f"rl/evaluation.py exited {r.returncode}:\n{out[-2000:]}"
    assert "GOLDEN: PASS" in r.stdout, out[-2000:]

    got = {}
    for name in expected:
        m = re.search(rf"^\s*{name}\s+(\S+)\s+\S+\s+\S+\s+(PASS|FAIL)\s*$", r.stdout, re.MULTILINE)
        assert m, f"no '{name}' row in the golden table:\n{r.stdout[-2000:]}"
        got[name] = float(m.group(1))
    for name, (value, tol) in expected.items():
        assert abs(got[name] - value) <= tol, f"{name}: got {got[name]}, expected {value} ± {tol}"
