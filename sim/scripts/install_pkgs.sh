#!/bin/bash
# sim/scripts/install_pkgs.sh <kind> <python>   install the pip packages of one kind into the given python (no venv, no docker here).
#   kind = robot   the robot software (sim/requirements/robot.txt), plus the code folders linked with one .pth file
#          mujoco  the MuJoCo sim tools (sim/requirements/mujoco.txt)
#          issac   Isaac Lab (torch, Isaac Sim, Isaac Lab), for `make install SIM=issac USE_CURRENT=1`: ISSAC_SPEC (+ ISSAC_TORCH_SPEC,
#                  ISSAC_TORCH_INDEX, ISSAC_LAB_SPEC): from make (robot_body mk/isaac.mk); see the notes below
# Used by `make install USE_CURRENT=1`: the caller chooses the python; this script only installs into it. The lists are the
# files in sim/requirements/, which robot_body's deps.sh also installs into the container's venvs.
# Env: ROS_DISTRO (humble), DRY_RUN=1 (print the commands, run nothing, touch nothing), AIWORKER_CODE (folder that holds the
#      repos robot_agent, embodiplan, aiworker_robot; default the parent folder of this checkout), ISSAC_SPEC, ISSAC_PYTHON.
# The robot repos are linked with aiworker_code.pth in the python's site-packages: nothing is written into the repos
# (pip install -e would put egg-info there).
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
REPOS=(robot_agent embodiplan aiworker_robot)     # each repo folder holds the package of the same name
NV_INDEX=https://pypi.nvidia.com
# the lines of one list of sim/requirements/, comments dropped
listed() { sed -E 's/(^|[[:space:]])#.*//; /^[[:space:]]*$/d' "$HERE/../requirements/$1.txt"; }

# value of KEY in the release file (empty when the key or the file is missing)
env_value() { grep -h -E "^$1=" "$ENV_FILE" 2>/dev/null | head -n 1 | cut -d= -f2-; }

# run one pip line, or only print it when DRY_RUN=1
pip_run() {
    # shell-safe quoting, so a printed line can be pasted
    printf '[install_pkgs] %q -m pip install' "$PYBIN"; printf ' %q' "$@"; echo
    [ "$DRY" = 1 ] || "$PYBIN" -m pip install "$@"
}

install_robot() {
    local r pth purelib packages
    mapfile -t packages < <(listed robot)
    # the detector client a vision `find` calls; in the container deps.sh adds it
    pip_run "${packages[@]}" "visionserve>=0.3,<0.4"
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
    local flags packages
    flags=$(env_value PIP_EXTRA_FLAGS)
    mapfile -t packages < <(listed mujoco)
    # shellcheck disable=SC2086
    pip_run $flags "${packages[@]}"
}

# one pip line per package group, in the order Isaac Lab needs: torch (its own index), Isaac Sim, then Isaac Lab (both with the NVIDIA index)
pip_issac_lines() {
    if [ -n "$ISSAC_TORCH_SPEC" ] && [ -n "$ISSAC_TORCH_INDEX" ]; then pip_run "$ISSAC_TORCH_SPEC" --index-url "$ISSAC_TORCH_INDEX"
    elif [ -n "$ISSAC_TORCH_SPEC" ]; then pip_run "$ISSAC_TORCH_SPEC"; fi
    pip_run "$ISSAC_SPEC" --extra-index-url "$NV_INDEX"
    if [ -n "$ISSAC_LAB_SPEC" ]; then pip_run "$ISSAC_LAB_SPEC" --extra-index-url "$NV_INDEX"; fi
}

install_issac() {
    if [ -z "$ISSAC_SPEC" ]; then
        echo "[install_pkgs] issac: ISSAC_SPEC is not set (make fills it from robot_body's pins; Isaac Lab is jazzy only): nothing installed"; exit 1
    fi
    if [ "$DRY" = 1 ]; then
        echo "[install_pkgs] check: python is ${ISSAC_PYTHON:-any version} and does not see system site packages (else refused)"
        pip_issac_lines; return 0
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
    pip_issac_lines
}

"install_$KIND"
