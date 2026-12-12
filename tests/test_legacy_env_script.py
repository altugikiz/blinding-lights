"""
test_legacy_env_script.py — runs `python rl/test_h.py` as a script and asserts exit code 0.

The pytest functions in rl/test_h.py print PASS/FAIL and return a bool that pytest ignores, so
under pytest they only show that the code runs. Run as a script, rl/test_h.py exits with the
number of failed checks (A2, A4, B3, C4, D1, D2), so exit code 0 means every check passed.
Needs SUMO (legacy network sumo/osm.*). On Windows the same SUMO crash as in rl/test_h.py applies.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


def _sumo_bin():
    """rl/sumo_bin.py, the resolver the launch code uses (loaded by path: rl/ is not put on sys.path)."""
    spec = importlib.util.spec_from_file_location("sumo_bin", REPO / "rl" / "sumo_bin.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def _sumo_installed():
    """SUMO_HOME set (rl/test_h.py imports SUMO's tools) and $SUMO_HOME/bin/sumo present."""
    return bool(os.environ.get("SUMO_HOME")) and _sumo_bin().sumo_available("sumo")


@pytest.mark.skipif(not _sumo_installed(), reason="SUMO is not installed (SUMO_HOME unset or no sumo binary)")
@pytest.mark.xfail(
    condition=sys.platform == "win32",
    reason="SUMO 1.27.1 Windows build crashes under TraCI on the legacy osm network (see PR #16)",
    strict=False,
)
@pytest.mark.req("FR-25")
def test_test_h_script_exits_zero():
    r = subprocess.run([sys.executable, str(REPO / "rl" / "test_h.py")], cwd=REPO, capture_output=True,
                       text=True, encoding="utf-8", timeout=900, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert r.returncode == 0, f"{r.returncode} check(s) failed:\n{r.stdout[-3000:]}{r.stderr[-2000:]}"
    assert "All tests PASSED." in r.stdout
