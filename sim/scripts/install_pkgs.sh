#!/bin/bash
# sim/scripts/install_pkgs.sh <kind> <python>   install the pip packages of one kind into the given python (no venv, no docker here).
#   kind = robot   the robot software: what setup_api.sh pip-installs for the API, plus the code folders linked with one .pth file
#          mujoco  the MuJoCo sim tools: what sim/docker/Dockerfile.sim pip-installs (pins from sim/docker/ros/<ROS_DISTRO>.env)
#          issac   Isaac Lab (torch, Isaac Sim, Isaac Lab), for `make install SIM=issac USE_CURRENT=1`: ISSAC_SPEC (+ ISSAC_TORCH_SPEC,
#                  ISSAC_TORCH_INDEX, ISSAC_LAB_SPEC): from make (robot_body mk/isaac.mk); see the notes below
# The caller (make install, or the container steps) chooses the python and creates any venv; this script only installs into it.
# This file is the ONE source of the robot and mujoco lists (the Makefile and the container venv steps call it);
# the Isaac pip lines are robot_body's mk/isaac/pip_lines.sh (ROBOT_BODY_DIR, else importable, else next door).
# Env: ROS_DISTRO (humble), DRY_RUN=1 (print the commands, run nothing, touch nothing), AIWORKER_CODE (folder that holds the
#      repos robot_agent, embodiplan, aiworker_robot; default the parent folder of this checkout), ISSAC_SPEC, ISSAC_PYTHON.
# The robot repos are linked with aiworker_code.pth in the python's site-packages (same mechanism as setup_api.sh): nothing is
# written into the repos (pip install -e would put egg-info there).
# Isaac Lab in the CURRENT python: possible only when ISSAC_SPEC is given, the python is the version ISSAC_PYTHON names, and
# the python does not see system site packages (Isaac must not share them with ROS and the MuJoCo tools); otherwise it is refused.
set -eo pipefail

KIND=${1:-}
PYBIN=${2:-}
case "$KIND" in robot|mujoco|issac) ;; *) echo "usage: $0 <robot|mujoco|issac> <python>"; exit 2 ;; esac
[ -n "$PYBIN" ] || { echo "usage: $0 <robot|mujoco|issac> <python>"; exit 2; }
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROS_DISTRO=${ROS_DISTRO:-humble}
ENV_FILE=$HERE/../docker/ros/$ROS_DISTRO.env
DRY=${DRY_RUN:-0}
CODE=${AIWORKER_CODE:-$(cd "$HERE/../../.." && pwd)}
# each repo folder holds the package of the same name; the skills and the e-stop hook import robot_body
REPOS=(robot_agent embodiplan aiworker_robot robot_body)
# the packages robot_agent's API needs (the same list as setup_api.sh API_PIP)
ROBOT_PKGS=(fastapi "uvicorn[standard]" pydantic numpy msgpack pyyaml Pillow requests
            "visionserve>=0.3,<0.4")  # the detector client a vision `find` calls through robot_agent

# value of KEY in the release file (empty when the key or the file is missing)
env_value() { grep -h -E "^$1=" "$ENV_FILE" 2>/dev/null | head -n 1 | cut -d= -f2-; }

# run one pip line, or only print it when DRY_RUN=1
pip_run() {
    # shell-safe quoting, so a printed line can be pasted
    printf '[install_pkgs] %q -m pip install' "$PYBIN"; printf ' %q' "$@"; echo
    [ "$DRY" = 1 ] || "$PYBIN" -m pip install "$@"
}

install_robot() {
    local r pth purelib
    pip_run "${ROBOT_PKGS[@]}"
    if [ "$DRY" = 1 ]; then
        echo "[install_pkgs] link ${REPOS[*]} from $CODE into <site-packages of $PYBIN>/aiworker_code.pth"; return 0
    fi
    purelib=$("$PYBIN" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
    pth=$purelib/aiworker_code.pth
    : > "$pth.new"
    for r in "${REPOS[@]}"; do
        if [ -d "$CODE/$r" ]; then echo "$CODE/$r" >> "$pth.new"
        else echo "[install_pkgs] NOTE: code folder $CODE/$r not found (put the repos next to this checkout or set AIWORKER_CODE)"; fi
    done
    mv "$pth.new" "$pth" && echo "[install_pkgs] code linked: $(tr '\n' ' ' < "$pth")($pth)"
}

install_mujoco() {
    [ -f "$ENV_FILE" ] || { echo "[install_pkgs] no release file $ENV_FILE (ROS_DISTRO=$ROS_DISTRO)"; exit 1; }
    local flags
    flags=$(env_value PIP_EXTRA_FLAGS)
    # numpy is pinned in the same resolve so the builds keep the numpy of the ROS python bindings; setuptools >=80 breaks colcon
    # shellcheck disable=SC2086
    pip_run $flags "setuptools<$(env_value SETUPTOOLS_PIN)" "numpy==$(env_value NUMPY_PIN)" "mujoco>=3.3,<4" "trimesh>=4.5" coacd \
        "scipy<$(env_value SCIPY_PIN)" lxml pyyaml imageio imageio-ffmpeg rtree
}

# the shared list of the Isaac pip lines, from the robot_body given, else the importable one, else next door
load_isaac_pip_lines() {
    local found dir
    found=$(python3 -c 'import os, importlib.util as u; s = u.find_spec("robot_body"); print(os.path.dirname(os.path.dirname(s.origin)) if s and s.origin else "")' 2>/dev/null || true)
    for dir in "${ROBOT_BODY_DIR:-}" "$found" "$HERE/../../../robot_body"; do
        # shellcheck disable=SC1091
        if [ -n "$dir" ] && [ -f "$dir/mk/isaac/pip_lines.sh" ]; then . "$dir/mk/isaac/pip_lines.sh"; return 0; fi
    done
    echo "[install_pkgs] issac: robot_body's mk/isaac/pip_lines.sh not found: set ROBOT_BODY_DIR"; exit 1
}

install_issac() {
    load_isaac_pip_lines
    if [ -z "$ISSAC_SPEC" ]; then
        echo "[install_pkgs] issac: ISSAC_SPEC is not set (make fills it from robot_body's pins; Isaac Lab is jazzy only): nothing installed"; exit 1
    fi
    if [ "$DRY" = 1 ]; then
        echo "[install_pkgs] check: python is ${ISSAC_PYTHON:-any version} and does not see system site packages (else refused)"
        isaac_pip_lines pip_run; return 0
    fi
    local have sys
    have=$("$PYBIN" -c 'import sys; print("%d.%d" % sys.version_info[:2])')
    if [ -n "${ISSAC_PYTHON:-}" ] && [ "$ISSAC_PYTHON" != "$have" ]; then
        echo "[install_pkgs] issac: ISSAC_PYTHON=$ISSAC_PYTHON but $PYBIN is python $have: choose another python (e.g. PYTHON=<python $ISSAC_PYTHON venv>)"; exit 1
    fi
    # a venv made with --system-site-packages has include-system-site-packages = true in pyvenv.cfg
    sys=$("$PYBIN" -c 'import sys,os; c=os.path.join(sys.prefix,"pyvenv.cfg"); print("shared" if (not os.path.exists(c) or "include-system-site-packages = true" in open(c).read()) else "isolated")')
    if [ "$sys" = shared ]; then
        echo "[install_pkgs] issac: $PYBIN is not an isolated venv (system site packages visible, or not a venv): Isaac Lab must not share them"
        echo "                make one first: python$have -m venv <dir>, then PYTHON=<dir>/bin/python make install SIM=issac ISSAC_SPEC=..."; exit 1
    fi
    isaac_pip_lines pip_run
}

"install_$KIND"
