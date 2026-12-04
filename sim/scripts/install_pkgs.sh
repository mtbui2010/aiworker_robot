#!/bin/bash
# sim/scripts/install_pkgs.sh <kind> <python>   what `make install USE_CURRENT=1` does that is the AI Worker's own
#   kind = link    link the code folders the robot imports with one .pth file
#          mujoco  the MuJoCo sim tools (sim/requirements/mujoco.txt)
# The robot list and Isaac Lab are installed by robot_body (mk/sh/pip_into.sh, mk/isaac/setup_issac.sh into).
# Env: ROS_DISTRO (humble), DRY_RUN=1 (print the commands, run nothing, touch nothing), AIWORKER_CODE (folder that holds the
#      repos robot_agent, embodiplan, aiworker_robot; default the parent folder of this checkout).
# The robot repos are linked with aiworker_code.pth in the python's site-packages: nothing is written into the repos
# (pip install -e would put egg-info there).
set -eo pipefail

KIND=${1:-}
PYBIN=${2:-}
case "$KIND" in link|mujoco) ;; *) echo "usage: $0 <link|mujoco> <python>"; exit 2 ;; esac
[ -n "$PYBIN" ] || { echo "usage: $0 <link|mujoco> <python>"; exit 2; }
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
ROS_DISTRO=${ROS_DISTRO:-humble}
ENV_FILE=$HERE/../docker/ros/$ROS_DISTRO.env
DRY=${DRY_RUN:-0}
CODE=${AIWORKER_CODE:-$(cd "$HERE/../../.." && pwd)}
# each repo folder holds the package of the same name; the skills and the e-stop hook import
# robot_body
REPOS=(robot_agent embodiplan aiworker_robot robot_body)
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

install_link() {
    local r pth purelib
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

"install_$KIND"
