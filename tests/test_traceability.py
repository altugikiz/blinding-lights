"""
test_traceability.py — checks docs/REQUIREMENTS.md against the test suite.

The pytest suite is collected in a subprocess (`python -m pytest --collect-only`, default
testpaths from pytest.ini) with the plugin tests/_req_collect.py, which records the
@pytest.mark.req(...) IDs of every collected test. Unity tests are read from
unity/Assets/Tests/EditMode/ReplayPlaybackTests.cs (they cannot run here).

Checks:
* every FR/NFR ID in the requirement tables is unique and well formed, with scope Main study or Legacy;
* every requirement whose verification method includes "Test" maps, in the traceability matrix,
  to at least one collected pytest test that carries its `req` marker, or to a Unity test that
  exists in the Unity test file;
* every `req` marker on a collected test refers to an ID defined in REQUIREMENTS.md;
* the matrix and the markers agree: every pytest test listed for an ID exists and carries that
  ID's marker, and every (test, ID) marker pair is listed in the matrix; every listed Unity test
  exists; every requirement has at least one matrix row.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
REQ_DOC = REPO / "docs" / "REQUIREMENTS.md"
UNITY_TESTS = REPO / "unity" / "Assets" / "Tests" / "EditMode" / "ReplayPlaybackTests.cs"

ID_RE = re.compile(r"^(FR|NFR)-\d{2}$")
PYTEST_REF = re.compile(r"`([\w./-]+\.py::\w+)`")
UNITY_REF = re.compile(r"Unity: `?ReplayPlaybackTests\.(\w+)`?")


def _sections(text: str) -> dict:
    """{level-2 heading: body}."""
    parts = re.split(r"^## +(.+?)\s*$", text, flags=re.MULTILINE)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def _rows(body: str):
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("|") and not re.match(r"^\|[\s:|-]+\|$", line):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if cells and re.match(r"^(FR|NFR)-", cells[0]):
                yield cells


def _section(secs: dict, prefix: str) -> str:
    hits = [b for h, b in secs.items() if re.sub(r"^\d+\.\s*", "", h).startswith(prefix)]
    assert len(hits) == 1, f"expected one '## … {prefix}' section in {REQ_DOC.name}, found {len(hits)}"
    return hits[0]


@pytest.fixture(scope="module")
def doc():
    secs = _sections(REQ_DOC.read_text(encoding="utf-8"))
    reqs = []                                            # (id, verification method)
    for prefix in ("Functional requirements", "Non-functional requirements"):
        for cells in _rows(_section(secs, prefix)):
            assert len(cells) == 5, f"requirement row needs 5 cells (ID, scope, statement, source, method): {cells}"
            assert cells[1] in ("Main study", "Legacy"), f"scope must be 'Main study' or 'Legacy': {cells[:2]}"
            reqs.append((cells[0], cells[4]))
    matrix = []                                          # (id, pytest refs, unity refs)
    for cells in _rows(_section(secs, "Traceability matrix")):
        assert len(cells) == 4, f"matrix row needs 4 cells (ID, test, type, status): {cells}"
        matrix.append((cells[0], PYTEST_REF.findall(cells[1]), UNITY_REF.findall(cells[1])))
    return reqs, matrix


@pytest.fixture(scope="module")
def collected(tmp_path_factory):
    """{nodeid without parameters: set of req IDs} over the default pytest suite."""
    out = tmp_path_factory.mktemp("req") / "collected.json"
    env = {**os.environ, "REQ_COLLECT_OUT": str(out), "PYTHONIOENCODING": "utf-8",
           "PYTHONPATH": os.pathsep.join([str(REPO / "tests"), os.environ.get("PYTHONPATH", "")])}
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "_req_collect",
                        "-p", "no:cacheprovider"], cwd=REPO, env=env, capture_output=True, text=True,
                       encoding="utf-8", timeout=600)
    assert r.returncode == 0 and out.is_file(), f"collection failed:\n{r.stdout[-3000:]}{r.stderr[-3000:]}"
    nodes = {}
    for nodeid, ids in json.loads(out.read_text(encoding="utf-8")).items():
        nodes.setdefault(nodeid.split("[", 1)[0], set()).update(ids)
    return nodes


@pytest.fixture(scope="module")
def unity_tests():
    src = UNITY_TESTS.read_text(encoding="utf-8")
    return set(re.findall(r"\[(?:Test|TestCaseSource\(.*?\))\]\s*public\s+void\s+(\w+)", src))


def test_ids_are_unique_and_well_formed(doc):
    reqs, _ = doc
    ids = [i for i, _ in reqs]
    assert ids, "no requirements found"
    assert all(ID_RE.match(i) for i in ids), [i for i in ids if not ID_RE.match(i)]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    assert not dup, f"duplicate requirement IDs: {dup}"


def test_every_requirement_has_a_matrix_row(doc):
    reqs, matrix = doc
    ids = {i for i, _ in reqs}
    in_matrix = {i for i, _, _ in matrix}
    assert not ids - in_matrix, f"requirements missing from the matrix: {sorted(ids - in_matrix)}"
    assert not in_matrix - ids, f"matrix rows with unknown IDs: {sorted(in_matrix - ids)}"


def test_requirements_verified_by_test_have_a_test(doc, collected, unity_tests):
    reqs, matrix = doc
    missing = []
    for rid, method in reqs:
        if "Test" not in method:
            continue
        py = [t for i, refs, _ in matrix if i == rid for t in refs if rid in collected.get(t, set())]
        un = [t for i, _, refs in matrix if i == rid for t in refs if t in unity_tests]
        if not py and not un:
            missing.append(rid)
    assert not missing, f"'Test' requirements without a marked pytest test or a Unity test: {missing}"


def test_markers_refer_to_defined_ids(doc, collected):
    ids = {i for i, _ in doc[0]}
    bad = {n: sorted(r - ids) for n, r in collected.items() if r - ids}
    assert not bad, f"req markers with IDs not in REQUIREMENTS.md: {bad}"


def test_matrix_and_markers_agree(doc, collected, unity_tests):
    _, matrix = doc
    listed = {(t, i) for i, refs, _ in matrix for t in refs}
    unknown = sorted(t for t, _ in listed if t not in collected)
    assert not unknown, f"matrix lists pytest tests that are not collected: {unknown}"
    unmarked = sorted(f"{t} ({i})" for t, i in listed if i not in collected[t])
    assert not unmarked, f"matrix lists tests without that req marker: {unmarked}"
    marked = {(t, i) for t, ids in collected.items() for i in ids}
    unlisted = sorted(f"{t} ({i})" for t, i in marked - listed)
    assert not unlisted, f"req markers not listed in the matrix: {unlisted}"
    bad_unity = sorted({t for _, _, refs in matrix for t in refs} - unity_tests)
    assert not bad_unity, f"matrix lists Unity tests that do not exist: {bad_unity}"
