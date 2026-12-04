#!/bin/bash
# aiworker_container.sh <verb>: what is the AI Worker's own about the container aiworker_<ROS_DISTRO> (docs/containers.md).
# The work (image, container, venvs, stale-mount refusal) is robot_body's mk/sh/container.sh; this file sets its parameters and calls it.
#   verbs of that script: up | image | check[-<mode>] | install[-<mode>] | ensure-<mode>
#   older names kept: venv-aiworker (= install), venv-mujoco|venv-issac (= install-<mode>); old-note (read-only, here)
# Every value comes from the environment (mk/container.mk), so a dry run or a test can read them:
#   DOCKER (docker)  ROS_DISTRO  AIWORKER_SIM_CONTAINER  IMAGE  COMPOSE_PROJECT  AIWORKER_PARENT  AIWORKER_DATA_ROOT  VENV_ROOT (/venv, in the container)
#   RUN_DOMAIN_ID RMW_IMPLEMENTATION (the container's ROS settings: sim/docker/ros/<distro>.env, ROS_ID overrides)
#   UID1000_USER (image build)  ISSAC_SPEC ISSAC_PYTHON ... (issac_venv)  (the pins of mujoco_venv are read by install_pkgs.sh from the release file)
#   AIWORKER_GPU (auto|1|0)  REBUILD=1  RECREATE=1
#   ROBOT_BODY_DIR (the folder that holds robot_body; else the importable one, else next to this checkout)
set -eo pipefail

CMD=${1:-}
DOCKER=${DOCKER:-docker}
: "${ROS_DISTRO:?ROS_DISTRO is required}"
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SIM_DIR=$(dirname "$HERE")                       # <checkout>/sim: the compose files and the Dockerfile are here
NAME=${AIWORKER_SIM_CONTAINER:-${SIM_CONTAINER:-aiworker_$ROS_DISTRO}}
AIWORKER_PARENT=${AIWORKER_PARENT:-$(dirname "$(dirname "$SIM_DIR")")}
AIWORKER_DATA_ROOT=${AIWORKER_DATA_ROOT:-$AIWORKER_PARENT/aiworker_data}
VENV_ROOT=${VENV_ROOT:-/venv}                    # inside the container's filesystem: no mount, `make install` makes the venvs

say() { echo "[aiworker_container] $*"; }

# the container of the earlier layout (aiworker_sim_<distro>): only looked at (a read-only inspect), never stopped, removed or entered
old_note() {
  local old=aiworker_sim_$ROS_DISTRO
  [ "$NAME" != "$old" ] || return 0
  "$DOCKER" container inspect "$old" >/dev/null 2>&1 || return 0
  say "note: the old container $old of the earlier layout exists (host network: it may hold the same ports and ROS domain); this stack runs in $NAME. Retire the old one yourself (docs/containers.md); everything it served is bind-mounted"
}

# value of KEY in the release file sim/docker/ros/<ROS_DISTRO>.env (empty when missing); only jazzy.env has the Isaac pins
env_value() { grep -h -E "^$1=" "$SIM_DIR/docker/ros/$ROS_DISTRO.env" 2>/dev/null | head -n 1 | cut -d= -f2- || true; }

# the Isaac pins: a value given (command line, environment) wins, else the recorded default of the release file, else empty
load_issac_pins() {
  local k
  for k in ISSAC_SPEC ISSAC_PYTHON ISSAC_TORCH_SPEC ISSAC_TORCH_INDEX ISSAC_LAB_SPEC; do
    [ -n "${!k:-}" ] || printf -v "$k" '%s' "$(env_value "$k")"
    export "$k"
  done
}

# Isaac Lab is version-specific and its wheels are several GB: the spec is checked before any docker command; it is never
# guessed here (command line, or the recorded default of the release file with its source)
need_issac_spec() {
  [ -n "$ISSAC_SPEC" ] || { say "ISSAC_SPEC is not set and sim/docker/ros/$ROS_DISTRO.env has no default (Isaac Lab is jazzy only): make install SIM=issac ISSAC_SPEC='<spec>' (docs/isaac.md)"; exit 1; }
}

# the older verb names are the shared ones
case "$CMD" in
  old-note)      command -v "$DOCKER" >/dev/null 2>&1 || exit 0; old_note; exit 0 ;;
  venv-aiworker) CMD=install ;;
  venv-mujoco | venv-issac) CMD=install-${CMD#venv-} ;;
  image | up | check | check-* | install | install-* | ensure-*) ;;
  *) echo "usage: $0 image|up|check[-<mode>]|install[-<mode>]|ensure-<mode>|venv-aiworker|venv-mujoco|venv-issac|old-note"; exit 2 ;;
esac
case "$CMD" in *-issac) load_issac_pins ;; esac
case "$CMD" in install-issac | ensure-issac) need_issac_spec ;; esac
case "$CMD" in up | install | install-* | ensure-*) ! command -v "$DOCKER" >/dev/null 2>&1 || old_note ;; esac

# the shared script: the robot_body given, else the importable one, else the one next to this checkout
shared_script() {
  local found dir
  found=$(python3 -c 'import os, importlib.util as u; s = u.find_spec("robot_body"); print(os.path.dirname(os.path.dirname(s.origin)) if s and s.origin else "")' 2>/dev/null || true)
  for dir in "${ROBOT_BODY_DIR:-}" "$found" "$(dirname "$(dirname "$SIM_DIR")")/robot_body"; do
    [ -n "$dir" ] && [ -f "$dir/mk/sh/container.sh" ] && { echo "$dir/mk/sh/container.sh"; return 0; }
  done
  say "robot_body's mk/sh/container.sh not found: set ROBOT_BODY_DIR=<folder that holds the package robot_body>" >&2
  return 1
}
SHARED=$(shared_script)

# what the compose file reads
: "${RUN_DOMAIN_ID:=$(env_value RUN_DOMAIN_ID)}"
export DOCKER ROS_DISTRO VENV_ROOT AIWORKER_PARENT AIWORKER_DATA_ROOT RUN_DOMAIN_ID
export AIWORKER_SIM_CONTAINER=$NAME RMW_IMPLEMENTATION=${RMW_IMPLEMENTATION:-rmw_fastrtps_cpp}

# the parameters of the shared script
export SIM_CONTAINER=$NAME IMAGE=${IMAGE:-aiworker:$ROS_DISTRO} SIM_PROJECT=${COMPOSE_PROJECT:-$NAME}
export SIM_REPO_DIR=$(dirname "$SIM_DIR") SIM_DOCKER_DIR=$SIM_DIR/docker SIM_COMPOSE=$SIM_DIR/docker-compose.yml
export SIM_COMPOSE_GPU=$SIM_DIR/docker-compose.gpu.yml SIM_GPU=${AIWORKER_GPU:-auto}
export SIM_BUILD_ARGS="UID1000_USER=${UID1000_USER:-}" SIM_HOST_DIRS="$AIWORKER_DATA_ROOT/hf_cache"
# the mounts that carry code (the data folders are not listed)
export SIM_MOUNTS=${SIM_MOUNTS:-"/sim:$SIM_DIR /aiworker_parent:$AIWORKER_PARENT"}
# the robot software's venv comes first; each sim adds its own (setup_api.sh and setup_mujoco.sh call install_pkgs.sh)
export SIM_SETUP=${SIM_SETUP:-/sim/scripts/setup_api.sh}
export SIM_SETUP_mujoco=${SIM_SETUP_mujoco:-/sim/scripts/setup_mujoco.sh}
export SIM_SETUP_issac=${SIM_SETUP_issac:-/sim/isaac/setup_issac.sh}
export SIM_SIZE_issac=${SIM_SIZE_issac:-"about 29 GB into $VENV_ROOT/issac_venv, with the NVIDIA GPU driver (${ISSAC_SPEC:-no spec}, ${ISSAC_TORCH_SPEC:-no torch pin}, ${ISSAC_LAB_SPEC:-no lab pin})"}

exec bash "$SHARED" "$CMD"
