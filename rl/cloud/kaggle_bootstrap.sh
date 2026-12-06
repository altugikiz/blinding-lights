#!/usr/bin/env bash
# kaggle_bootstrap.sh — idempotent Kaggle (Linux x86_64, CPU) setup for the real-plan study.
#
#   * uv + CPython 3.12.12 (exact, via uv) in a venv at $VENV (default /kaggle/temp/venv)
#   * rl/requirements-lock.txt at its pinned versions, --no-deps (the lock is a full freeze);
#     torch==2.14.0 from the PyTorch CPU index
#   * eclipse-sumo==1.27.1 (the SUMO binaries; traci/sumolib come pinned from the lock)
#   * prints python, sumo, torch, numpy, stable-baselines3, gymnasium and sumo-rl versions and
#     exits non-zero if any installed version differs from the lock file / the pins above
#
# Usage (from anywhere): bash rl/cloud/kaggle_bootstrap.sh
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOCK="$REPO/rl/requirements-lock.txt"
VENV="${VENV:-/kaggle/temp/venv}"
PY_VERSION="3.12.12"
TORCH_VERSION="2.14.0"
SUMO_VERSION="1.27.1"
TORCH_INDEX="https://download.pytorch.org/whl/cpu"
export UV_PYTHON_INSTALL_DIR="${UV_PYTHON_INSTALL_DIR:-/kaggle/temp/uv-python}"
export UV_CACHE_DIR="${UV_CACHE_DIR:-/kaggle/temp/uv-cache}"

# ── uv ────────────────────────────────────────────────────────────────────────────────────────
if ! command -v uv >/dev/null 2>&1; then
  python3 -m pip install -q uv
fi
UV="$(command -v uv || echo "$(python3 -m site --user-base)/bin/uv")"
echo "uv: $("$UV" --version)"

# ── Python 3.12.12 + venv ─────────────────────────────────────────────────────────────────────
"$UV" python install "$PY_VERSION"
if [ ! -x "$VENV/bin/python" ] || [ "$("$VENV/bin/python" -c 'import platform; print(platform.python_version())')" != "$PY_VERSION" ]; then
  rm -rf "$VENV"
  "$UV" venv --python "$PY_VERSION" "$VENV"
fi
PY="$VENV/bin/python"

# ── packages ──────────────────────────────────────────────────────────────────────────────────
LOCK_NO_TORCH="$(mktemp)"
grep -v -E '^\s*(#|$)' "$LOCK" | grep -v -i -E '^torch==' > "$LOCK_NO_TORCH"
"$UV" pip install --python "$PY" --no-deps --index-url "$TORCH_INDEX" "torch==$TORCH_VERSION"
"$UV" pip install --python "$PY" --no-deps -r "$LOCK_NO_TORCH"
"$UV" pip install --python "$PY" --no-deps "eclipse-sumo==$SUMO_VERSION"
rm -f "$LOCK_NO_TORCH"

# ── version check against the lock ────────────────────────────────────────────────────────────
"$PY" - "$LOCK" "$PY_VERSION" "$SUMO_VERSION" <<'EOF'
import os, platform, re, subprocess, sys
from importlib import metadata
lock, py_want, sumo_want = sys.argv[1], sys.argv[2], sys.argv[3]
want = {}
for ln in open(lock):
    ln = ln.strip()
    if ln and not ln.startswith("#") and "==" in ln:
        n, v = ln.split("==", 1)
        want[n] = v
want["eclipse-sumo"] = sumo_want
bad = []
def norm(v):                      # drop a local label such as "+cpu" (PyTorch CPU wheel)
    return v.split("+", 1)[0]
for n, v in want.items():
    try:
        got = metadata.version(n)
    except metadata.PackageNotFoundError:
        got = None
    if got is None or norm(got) != v:
        bad.append(f"{n}: want {v}, got {got}")
py = platform.python_version()
if py != py_want:
    bad.append(f"python: want {py_want}, got {py}")
import sumo
home = os.path.dirname(sumo.__file__)
out = subprocess.run([os.path.join(home, "bin", "sumo"), "--version"], capture_output=True, text=True).stdout
sumo_line = out.splitlines()[0] if out else "unknown"
if sumo_want not in sumo_line:
    bad.append(f"sumo binary: want {sumo_want}, got '{sumo_line}'")
print(f"python             {py}")
print(f"sumo               {sumo_line}  (SUMO_HOME={home})")
for n in ("torch", "numpy", "stable_baselines3", "gymnasium", "sumo-rl", "traci", "sumolib"):
    print(f"{n:<18} {metadata.version(n)}")
if bad:
    print("VERSION MISMATCH:\n  " + "\n  ".join(bad))
    sys.exit(1)
print(f"all {len(want)} pinned packages + python match the lock")
EOF
