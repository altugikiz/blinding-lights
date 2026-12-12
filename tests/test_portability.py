"""
test_portability.py — guards for the Windows issues found in the PR #20 review (Windows 11,
core.autocrlf=true, SUMO from pip with only SUMO_HOME set). They run on every platform.

1. Every input file whose sha256 replay/record_realplan.py records (jobs_v3.json,
   frozen_baselines.yaml, the network, both real-plan program add-files, both tram files, every
   model in eval/MODELS.json) has the git attribute `-text`, and its committed blob has no CRLF.
   Otherwise core.autocrlf=true checks it out with CRLF and its sha256 changes.
2. The demand generator (rl/make_v2_demand.py) writes LF only: the file is generated at run time,
   so .gitattributes cannot protect it, and its sha256 is recorded in the replay manifest.
3. A manifest written by the recorder has no backslash in any string (relative paths are written
   with as_posix()), and the demand file the recorder generated has no CRLF.

Test 3 records the replica demo episode once (about 20 s); it is skipped without SUMO, using the
same SUMO resolver as the launch code (rl/sumo_bin.py).
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
RECORDER = REPO / "replay" / "record_realplan.py"
REPLICA = REPO / "replay" / "demo" / "realplan_replica-3-20_main2x_20011_0809"

# Prints the repo-relative paths of every input file record_realplan.py hashes, from its own constants.
_LIST_INPUTS = r"""
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import record_realplan as R
V, C, REPO = R.V, R.C, R.REPO
paths = [V.JOBS_V3, C.FROZEN_BASELINES_YAML, C.NET]
paths += [sc["add"] for sc in C.SCENARIOS.values()]
paths += list(C.TRAM_FILES.values())
paths += [REPO / m["model_path"] for m in json.load(open(R.MODELS_JSON))["models"].values()]
print(json.dumps(sorted({Path(p).resolve().relative_to(REPO).as_posix() for p in paths})))
"""


def _sumo_bin():
    """rl/sumo_bin.py, the resolver the launch code uses (loaded by path: rl/ is not put on sys.path)."""
    spec = importlib.util.spec_from_file_location("sumo_bin", REPO / "rl" / "sumo_bin.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _git(*args) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout


def _is_git_checkout() -> bool:
    try:
        return _git("rev-parse", "--is-inside-work-tree").strip() == "true"
    except (OSError, subprocess.CalledProcessError):
        return False


def _strings(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)
    elif isinstance(obj, str):
        yield obj


@pytest.mark.skipif(not os.environ.get("SUMO_HOME"),
                    reason="SUMO_HOME not set (the recorder's modules import traci from SUMO's tools)")
@pytest.mark.skipif(not _is_git_checkout(), reason="not a git checkout")
@pytest.mark.req("NFR-05")
def test_recorder_hashed_inputs_are_not_eol_converted():
    r = subprocess.run([sys.executable, "-c", _LIST_INPUTS, str(REPO / "replay")], cwd=REPO,
                       capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
    files = json.loads(r.stdout.strip().splitlines()[-1])
    assert len(files) >= 8, files            # 1 jobs + 1 yaml + 1 net + 2 add + 2 tram + models

    attrs = {}
    for line in _git("check-attr", "text", "--", *files).splitlines():
        path, _, value = line.rpartition(": text: ")
        attrs[path] = value
    assert {f: attrs.get(f) for f in files if attrs.get(f) != "unset"} == {}, \
        "hashed inputs without a -text rule in .gitattributes"

    eol = {}
    for line in _git("ls-files", "--eol", "--", *files).splitlines():
        info, _, path = line.partition("\t")
        eol[path] = info.split()[0]          # i/lf, i/-text (binary), i/crlf, ...
    assert set(eol) == set(files), set(files) ^ set(eol)
    assert {f: e for f, e in eol.items() if e not in ("i/lf", "i/-text")} == {}, "committed with CRLF"


@pytest.mark.req("NFR-05")
def test_demand_generator_writes_lf_only(tmp_path):
    spec = importlib.util.spec_from_file_location("make_v2_demand", REPO / "rl" / "make_v2_demand.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = tmp_path / "gen_1.0_1.rou.xml"
    mod.generate(1.0, 1, str(out))
    data = out.read_bytes()
    assert data.count(b"\n") > 10
    assert b"\r\n" not in data


@pytest.mark.skipif(not (os.environ.get("SUMO_HOME") and _sumo_bin().sumo_available("sumo")),
                    reason="SUMO is not installed (SUMO_HOME unset or no sumo binary); see SETUP.md §3")
@pytest.mark.req("NFR-02", "NFR-05")
def test_recorder_manifest_paths_are_posix(tmp_path):
    man = json.loads((REPLICA / "manifest.json").read_text(encoding="utf-8"))
    out, work = tmp_path / "out", tmp_path / "work"
    args = ["--label", man["study"]["label"], "--scenario", man["study"]["scenario_key"],
            "--density", man["density"], "--seed", str(man["seed"]), "--window", man["window"]["key"],
            "--out", str(out), "--work", str(work)]
    r = subprocess.run([sys.executable, str(RECORDER), *args], cwd=REPO, capture_output=True, text=True,
                       encoding="utf-8", timeout=1200, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert r.returncode == 0, f"record_realplan.py exited {r.returncode}:\n{r.stdout[-3000:]}{r.stderr[-3000:]}"

    got = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert [s for s in _strings(got) if "\\" in s] == []
    pv = got["provenance"]
    for k in ("net_file", "tls_add_file", "tram_file"):
        assert (REPO / pv[k]).is_file() and pv[k] == pv[k].strip("/"), (k, pv[k])
    for name in ("manifest.json", "metrics.json"):
        assert b"\r\n" not in (out / name).read_bytes(), name

    demand = list(work.rglob(pv["demand_file_name"]))
    assert len(demand) == 1, demand
    assert b"\r\n" not in demand[0].read_bytes()
