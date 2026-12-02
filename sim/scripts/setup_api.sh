#!/bin/bash
# sim/scripts/setup_api.sh [setup|check]   inside the sim container: make (setup) or only check (check) the Python
# environment of the robot_agent API: /sim/.aiworker_venv (the scene server needs none of it, it uses the image's python).
#
# setup: create the venv (with the image's packages visible: numpy, mujoco), pip install what robot_agent needs, and link the
#        three code folders found in $AIWORKER_CODE (default /aiworker_parent: the parent of the checkout, mounted read-only)
#        into the venv with one .pth file. Nothing is written into the repos (pip install -e would put egg-info there).
# check: exit 0 when the venv exists, imports what the API needs and links the code; else 1 with the command that fixes it.
# Needs the network for pip only (API_PIP="" skips pip). Idempotent: what exists is kept.
# Env: SIM_ROOT (/sim), AIWORKER_CODE (/aiworker_parent), PYTHON (python3), API_PIP (the pip packages), API_IMPORTS (names to import).
set -eo pipefail

MODE=${1:-setup}
case "$MODE" in setup|check) ;; *) echo "usage: $0 [setup|check]"; exit 2 ;; esac
SIM=${SIM_ROOT:-/sim}
CODE=${AIWORKER_CODE:-/aiworker_parent}
PY=${PYTHON:-python3}
VENV=$SIM/.aiworker_venv
VENV_PY=$VENV/bin/python
REPOS=(robot_agent embodiplan aiworker_robot)            # the repo folders; each holds the package of the same name
PIP_PKGS=${API_PIP-fastapi "uvicorn[standard]" pydantic numpy msgpack pyyaml Pillow requests}   # empty value = no pip
IMPORTS=${API_IMPORTS:-fastapi uvicorn pydantic msgpack yaml PIL}
MISS=()

miss() { MISS+=("$1"); }

# the .pth file text for the repos found (one folder per line); empty when none is found
pth_text() {
    local r
    for r in "${REPOS[@]}"; do [ -d "$CODE/$r" ] && echo "$CODE/$r"; done
    return 0
}

# the path of the .pth file inside the venv (empty when the venv has no site-packages yet)
pth_file() { { ls -d "$VENV"/lib/python*/site-packages 2>/dev/null || true; } | head -n 1 | sed 's|$|/aiworker_code.pth|'; }

step_venv() {
    [ -x "$VENV_PY" ] && return 0
    [ "$MODE" = setup ] || { miss "venv $VENV: bash scripts/setup_api.sh setup"; return 0; }
    "$PY" -m venv --system-site-packages "$VENV" && echo "[setup_api] venv made: $VENV" \
        || miss "could not create $VENV (python3 -m venv failed)"
}

step_pip() {
    [ -x "$VENV_PY" ] && [ -n "$PIP_PKGS" ] || return 0
    local bad
    bad=$("$VENV_PY" - $IMPORTS <<'PY'
import importlib.util, sys
print(" ".join(m for m in sys.argv[1:] if importlib.util.find_spec(m) is None))
PY
) || bad="(its python does not run)"
    [ -z "$bad" ] && return 0                            # everything importable: nothing to install
    if [ "$MODE" != setup ]; then miss "venv lacks: $bad: bash scripts/setup_api.sh setup (pip, network)"; return 0; fi
    # shellcheck disable=SC2086
    if "$VENV_PY" -m pip install $PIP_PKGS; then echo "[setup_api] pip installed: $PIP_PKGS"
    else miss "pip install failed (network?): $PIP_PKGS"; fi
}

step_code() {
    local r want pth
    for r in "${REPOS[@]}"; do [ -d "$CODE/$r" ] || miss "code folder $CODE/$r not found (put the repos next to this checkout; the container mounts that folder as /aiworker_parent)"; done
    pth=$(pth_file)
    [ -n "$pth" ] || { [ "$MODE" = setup ] && miss "no site-packages in $VENV"; return 0; }
    want=$(pth_text)
    [ -n "$want" ] || return 0
    if [ -f "$pth" ] && [ "$(cat "$pth")" = "$want" ]; then return 0; fi
    if [ "$MODE" != setup ]; then miss "code not linked into the venv: bash scripts/setup_api.sh setup"; return 0; fi
    printf '%s\n' "$want" > "$pth" && echo "[setup_api] code linked: $(echo $want) (aiworker_code.pth)" \
        || miss "could not write $pth"
}

step_venv; step_pip; step_code
if [ ${#MISS[@]} -eq 0 ]; then echo "[setup_api] ready: $VENV"; exit 0; fi
for m in "${MISS[@]}"; do echo "[setup_api] MISSING: $m"; done
exit 1
