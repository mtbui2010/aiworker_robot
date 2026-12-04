#!/bin/bash
# sim/scripts/setup_api.sh [setup|check]   inside the container: make (setup) or only check (check) aiworker_venv, the Python
# environment of the robot software (robot_agent, aiworker_robot, embodiplan, robot_body): the sim API runs in it (the scene server uses mujoco_venv).
# It lives in the container's own filesystem: $VENV_ROOT/aiworker_venv (VENV_ROOT, default /venv), never in a mounted folder.
#
# setup: create the venv (with the system packages visible: rclpy), pip install the robot packages with install_pkgs.sh robot (the ONE
#        list of pip packages; it also links the four code folders found in $AIWORKER_CODE, default /aiworker_parent, the parent of the
#        checkout mounted read-only, into the venv with one .pth file: nothing is written into the repos).
# check: exit 0 when the venv exists, imports what the API needs and links the code; else 1 with the command that fixes it.
# Needs the network for pip only (API_PIP="" skips pip). Idempotent: what exists is kept.
# Env: SIM_ROOT (/sim), VENV_ROOT (/venv), AIWORKER_CODE (/aiworker_parent), PYTHON (python3), API_PIP (set empty: no pip), API_IMPORTS (names to import).
set -eo pipefail

MODE=${1:-setup}
case "$MODE" in setup|check) ;; *) echo "usage: $0 [setup|check]"; exit 2 ;; esac
SIM=${SIM_ROOT:-/sim}
CODE=${AIWORKER_CODE:-/aiworker_parent}
PY=${PYTHON:-python3}
VENV=${VENV_ROOT:-/venv}/aiworker_venv
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
INSTALL_PKGS=$HERE/install_pkgs.sh                       # the one source of the pip lists (kind robot)
VENV_PY=$VENV/bin/python
REPOS=(robot_agent embodiplan aiworker_robot robot_body) # the repo folders; each holds the package of the same name
PIP_ON=1; [ -z "${API_PIP-unset}" ] && PIP_ON=0          # API_PIP set to an empty value = no pip (tests, offline)
IMPORTS=${API_IMPORTS:-fastapi uvicorn pydantic msgpack yaml PIL visionserve}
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
    [ -x "$VENV_PY" ] && [ "$PIP_ON" = 1 ] || return 0
    local bad
    bad=$("$VENV_PY" - $IMPORTS <<'PY'
import importlib.util, sys
print(" ".join(m for m in sys.argv[1:] if importlib.util.find_spec(m) is None))
PY
) || bad="(its python does not run)"
    [ -z "$bad" ] && return 0                            # everything importable: nothing to install
    if [ "$MODE" != setup ]; then miss "venv lacks: $bad: bash scripts/setup_api.sh setup (pip, network)"; return 0; fi
    if AIWORKER_CODE="$CODE" ROS_DISTRO="${ROS_DISTRO:-humble}" bash "$INSTALL_PKGS" robot "$VENV_PY"; then echo "[setup_api] pip installed (install_pkgs.sh robot)"
    else miss "install_pkgs.sh robot failed (network?)"; fi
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
