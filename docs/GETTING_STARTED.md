# Getting started

This guide is for someone new to the project (jury member, teammate). For terms, see
[`GLOSSARY.md`](GLOSSARY.md).

**Rule:** every command here appears verbatim in a file in the repo; the source is given below
each command block. The complete, tested setup is in [`SETUP.md`](../SETUP.md); this guide is a
summary of it. If the two disagree, SETUP.md wins. This guide produces no results or numbers;
results are in `rl/results/RESULTS.md`.

## 1. What the project is

Reinforcement learning (RL) based adaptive traffic signal control for a real intersection in
Antalya (Baha Sürelsan Caddesi × Meltem Bulvarı). Graduation project, Akdeniz University,
Computer Engineering. The simulation runs on SUMO 1.27.1.
(Source: `README.md`)

Read first:
- `SETUP.md` → setup on a clean machine: cloning, Python, SUMO, golden regression.
- `CLAUDE.md` → data provenance rules, metric policy and the current state of the project.
- `rl/results/RESULTS.md` → the full experiment history and results.
- `rl/results/real_plan_study/PREREGISTRATION.md` → the pre-registered design of the study with
  the real signal plan.

## 2. Cloning the repo

The repo is **private**. You need a GitHub account with access and HTTPS authentication: Git
Credential Manager (ships with Git for Windows) or the GitHub CLI after `gh auth login`.

```bash
git clone https://github.com/altugikiz/blinding-lights.git
cd blinding-lights
```
(Source: `SETUP.md`, §1)

- The clone checks out the `main` branch. The download is about 180 MB. (Source: `SETUP.md`, §1)
- **Windows:** the SUMO install can hit the Windows 260-character path limit (see §4). One way
  to avoid this is to clone the repo to a short path, for example `C:\bl`. (Source: `SETUP.md`,
  §3 "Windows: long paths")
- **Windows line endings:** many files are compared byte for byte against recorded sha256
  values. The root `.gitattributes` keeps the line endings of these files. In a repo cloned
  before these entries were added, `git pull` is not enough; run the "re-create" commands in
  SETUP.md §1 once, or clone again. These commands delete untracked files at those paths.
  (Source: `SETUP.md`, §1 "Windows: line endings")

## 3. Python environment

Install with **`rl/requirements-lock.txt`**. This file is the full `pip freeze` output of the
environment on the reference Mac (37 packages, Python 3.12.12, macOS arm64). (Source: `SETUP.md`,
§2)

```bash
python3 -m venv rl/venv              # tested with Python 3.12.12
source rl/venv/bin/activate          # Windows: rl\venv\Scripts\activate
pip install -r rl/requirements-lock.txt
```
(Source: `SETUP.md`, §2)

- **`rl/requirements.txt` is not enough.** It lists only a few main packages; in an environment
  installed from it, the golden regression stops with
  `ModuleNotFoundError: No module named 'yaml'`. Do not use it. (Source: `SETUP.md`, §2;
  `README.md`, "Getting started")
- On Kaggle, the same lock file is installed by `bash rl/cloud/kaggle_bootstrap.sh` (see §7).

## 4. SUMO 1.27.1

The code needs the **`SUMO_HOME`** environment variable. If it is not set, `rl/evaluation.py`
and the other scripts stop with `KeyError: 'SUMO_HOME'`. `SUMO_HOME` also decides which SUMO
runs. (Source: `SETUP.md`, §3)

**Option A: pip** (with the venv active). Pin the versions of both packages; if `sumo-data` is
not pinned, a newer version comes in and `sumo` does not run on macOS. (Source: `SETUP.md`, §3)

```bash
pip install eclipse-sumo==1.27.1 sumo-data==1.27.1
export SUMO_HOME="$(python -c 'import sumo; print(sumo.SUMO_HOME)')"   # inside the activated venv
sumo --version                                                         # Eclipse SUMO sumo 1.27.1
```
(Source: `SETUP.md`, §3 "Option A")

Windows PowerShell:

```powershell
pip install eclipse-sumo==1.27.1 sumo-data==1.27.1
$env:SUMO_HOME = python -c "import sumo; print(sumo.SUMO_HOME)"
```
(Source: `SETUP.md`, §3 "Option A")

- The `export` / `$env:` lines apply only to that terminal; run them again in each new terminal
  or add them to your shell profile. (Source: `SETUP.md`, §3)
- **Windows long path limit:** with default settings, `pip install eclipse-sumo` can hit the
  260-character limit and stop half-way. Fix: either turn on long path support in Windows (needs
  administrator rights; the command is in SETUP.md), or clone the repo to a short path (`C:\bl`).
  (Source: `SETUP.md`, §3 "Windows: long paths")
- **Option B: macOS framework install.** This is the reference Mac's setup; details are in
  SETUP.md §3 "Option B". pip SUMO and framework SUMO give the same result on the golden run.
  (Source: `SETUP.md`, §3)

**Tried on Windows (2026-12-11, PR #16 review):** Windows 11, Turkish locale, Python 3.12.10,
repo at the short path `C:\bl`. The pip SUMO install completed and `sumo --version` gave
`Eclipse SUMO sumo 1.27.1`. (Source: PR #16 comments)

## 5. Golden regression test

**What:** one recorded scenario is run again and its results are compared with the recorded
values. Scenario: actuated(y3+skip) controller, 1x density, seed 42, 08:00–09:00, with trams.
Checked values: number of arrived vehicles, mean tram delay, mean E3 (junction-zone car delay).
(Source: `SETUP.md`, §4; `rl/results/RESULTS.md`, "L3 — Consolidated module")

**When it runs:** `golden_check()` runs automatically at the start of every evaluation entry
point. (Source: `rl/results/RESULTS.md`, "L3")

**Running it by hand** (venv active, `SUMO_HOME` set). It works from the repo root or from
inside `rl/`:

```bash
python rl/evaluation.py          # from the repo root
# or: cd rl && python evaluation.py
```
(Source: `SETUP.md`, §4)

**Expected end of the output:**

```
── GOLDEN regression: actuated(y3+skip), 1x, seed 42, 08:00-09:00, w/ trams ──
  metric                   got    golden    tol   status
  arrived                  821       821      0   PASS
  tram_delay_mean        20.65     20.65   0.05   PASS
  e3_mean                 8.73      8.73   0.05   PASS
  GOLDEN: PASS
```
(Source: `SETUP.md`, §4)

- Checked values (`rl/evaluation.py`, `GOLDEN`): `arrived` = 821 (exact), `tram_delay_mean`
  = 20.65 s ± 0.05, `e3_mean` = 8.73 s ± 0.05. A mismatch raises `AssertionError: GOLDEN
  regression FAILED`. (Source: `SETUP.md`, §4)
- A passing run also shows SUMO's `Step #…` lines, `Retrying in 1 seconds` and one
  `Error: Answered with error to command 0xa4: Vehicle 'veh555' is not known.` line. These are
  normal. (Source: `SETUP.md`, §4)
- The project's records refer to the golden result as "821 / 20.65 / 8.73". Before running on
  another platform, the golden regression must pass there too. (Source:
  `rl/results/real_plan_study/PREREGISTRATION.md`, §10)
- **Windows, Turkish locale:** the code now reads and writes files as UTF-8. If an encoding error
  still appears (`UnicodeDecodeError`, `'charmap' codec`, SUMO's `invalid byte` error), run this
  in the terminal and try again (Source: `SETUP.md`, §4):

  ```powershell
  $env:PYTHONUTF8 = "1"
  ```

  On Windows 11 (Turkish locale, `C:\bl` clone) the golden run gave PASS **without** this setting
  (821 / 20.65 / 8.73). (Source: PR #16 comments)

**Optional checks:**

```bash
python rl/verify_env.py                                   # ends with "All checks passed."
python -m pytest -q rl/real_plan_study rl/test_h.py       # 69 passed, 1 skipped
```
(Source: `SETUP.md`, §4)

- Do not run plain `pytest rl`: some `rl/analysis/test_*.py` files are standalone scripts and
  stop pytest. (Source: `SETUP.md`, §4)
- **The expected pytest result is different on Windows:** `64 passed, 1 skipped, 5 xfailed`.
  Five legacy tests in `rl/test_h.py` are marked `xfail` on Windows because `sumo.exe` crashes.
  (Source: `SETUP.md`, §4 "Known issue (Windows)")

## 6. Folder structure

| Folder / file | In one line |
|---|---|
| `sumo/` | SUMO network, route (traffic demand) files and signal programs; `v2/`, `v2s/` are junction-focused networks, `data/` holds the real signal plan and source data |
| `rl/` | RL environment, training and evaluation scripts, controllers, models (`models/`), results (`results/`), Kaggle runners (`cloud/`) |
| `replay/` | Recording layer for playing the simulation in Unity: data contract, network export, demo replays |
| `unity/` | Unity project that plays the replays (skeleton) |
| `field_checks/` | Online imagery checks of the junction's lane counts and U-turns (neither could be verified) |
| `thesis/` | Thesis chapter drafts and the literature table |
| `docs/` | This guide and the glossary |
| `README.md` | Short project introduction, current state, folder structure |
| `SETUP.md` | Setup steps on a clean machine and expected outputs |
| `CLAUDE.md` | Data provenance rules, metric policy, current state of the project |

(Sources: `README.md` "Project Structure", `replay/README.md`, `field_checks/*/REPORT.md`,
folder contents)

## 7. How runs work on Kaggle (summary)

Source: `rl/cloud/README.md`. Details and the full cell text are there.

**Why Kaggle:** training and evaluation for the real plan study run on Kaggle CPU notebooks
instead of the reference Mac. A platform check first tests whether Kaggle reproduces the Mac
results.

**What one notebook session does:**
1. It reads the `GITHUB_TOKEN` secret from Kaggle "Secrets". The token is used only at run time
   through a git credential helper; it is not written to a file or log. The platform-check cell
   puts it into the clone URL briefly and then removes it from the git config with `set-url`
   (`rl/cloud/README.md`, lines 33–38).
2. It clones the repo (`real-plan-study` branch) under `/kaggle/temp`.
3. `bash rl/cloud/kaggle_bootstrap.sh` sets up the environment: exactly CPython 3.12.12 via
   `uv`, the `rl/requirements-lock.txt` versions (`torch==2.14.0` from the PyTorch CPU index) and
   `eclipse-sumo==1.27.1`. If an installed version differs from the lock file, the script fails.
4. The relevant runner runs.

**Runners and phases:**

| Script | What |
|---|---|
| `platform_check.py` | Whether Kaggle reproduces the Mac reference: golden, validation episodes, selection, smoke training, timing. Result: IDENTICAL / NUMERIC_DRIFT / DIFFERENT |
| `phase_b_kaggle.py` | Phase B training: 2 arms (eps, faithful) × 16 seeds, 200 000 steps each; `--design v2` for the v2 design |
| `phase_c_kaggle.py` | Phase C evaluation: first the `select` stage, then 3 `eval` lanes |
| `v3_kaggle.py` | v3 exploratory study: `v3train`, `v3eval`, `verify-only` |

**Shared rules:**
- Work is split into "lanes"; the README examples use 3 lanes, i.e. 3 separate notebooks.
- Each session plans around the 12-hour limit. Unfinished work resumes in the next session;
  finished work is verified by sha256 and skipped.
- From v2 on, a session first checks the CPU model (`Intel(R) Xeon(R) CPU @ 2.20GHz`); if it is
  different, the session exits without training.
- Before training, a **determinism gate** runs: the smoke command runs twice, and the results
  must equal each other and the reference.
- Results are pushed to the `kaggle-runs` branch, not to `real-plan-study`.

To see progress from your machine (Phase B):

```bash
git fetch origin kaggle-runs && git ls-tree --name-only origin/kaggle-runs rl/results/real_plan_study/phase_b/
```
(Source: `rl/cloud/README.md`, "Progress")

## 8. Not documented in this guide

- **Linux setup** is not tested. On Linux, `torch==2.14.0` from the default PyPI may be a CUDA
  build. The only Linux path in the repo is the Kaggle script. (Source: `SETUP.md`, §2)
- **Turning on long path support in Windows** was not tried; the tried path is the short clone
  path (`C:\bl`). (Source: `SETUP.md`, §3; PR #16 comments)
