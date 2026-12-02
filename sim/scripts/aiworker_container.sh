#!/bin/bash
# aiworker_container.sh <image|up|venv-aiworker|venv-mujoco|venv-issac|ensure-mujoco|check|old-note>
# The ONE container family aiworker_<ROS_DISTRO> (docs/containers.md). Called by mk/container.mk (make install, make run);
# every value comes from the environment, so a dry run or a test can read them:
#   DOCKER (docker)  ROS_DISTRO  AIWORKER_SIM_CONTAINER  IMAGE  COMPOSE_PROJECT  AIWORKER_PARENT  AIWORKER_DATA_ROOT  VENV_ROOT (/venv, in the container)
#   RUN_DOMAIN_ID RMW_IMPLEMENTATION (the container's ROS settings: sim/docker/ros/<distro>.env, ROS_ID overrides)
#   UID1000_USER (image build)  ISSAC_SPEC ISSAC_PYTHON (issac_venv)  (the pins of mujoco_venv are read by install_pkgs.sh from the release file)
#   AIWORKER_GPU (auto|1|0)  REBUILD=1  RECREATE=1
# What each does:
#   image          build $IMAGE (aiworker:<distro>) from sim/docker/Dockerfile when it is missing (REBUILD=1: again)
#   up             image, the host folders, then the container: created when missing, started when stopped, kept when running
#   venv-aiworker  up, then aiworker_venv inside the container (setup_api.sh: robot_agent, aiworker_robot, embodiplan; robot and sim API)
#   venv-mujoco    up, aiworker_venv when absent, then mujoco_venv (setup_mujoco.sh: mujoco, trimesh, coacd). Never for the real robot.
#   venv-issac     up, aiworker_venv when absent, then issac_venv (isaac/setup_issac.sh; ISSAC_SPEC is required, never guessed)
#   ensure-mujoco  what `make run SIM=mujoco` needs: up, aiworker_venv and mujoco_venv made when missing
#   check          exit 0 when the container runs and aiworker_venv exists, else says what is missing
#   old-note       say (read-only) when the old container aiworker_sim_<distro> of the earlier layout exists
# It only ever touches the container named $AIWORKER_SIM_CONTAINER and its compose project: never another container.
set -eo pipefail

CMD=${1:-}
DOCKER=${DOCKER:-docker}
: "${ROS_DISTRO:?ROS_DISTRO is required}"
NAME=${AIWORKER_SIM_CONTAINER:-aiworker_$ROS_DISTRO}
IMAGE=${IMAGE:-aiworker:$ROS_DISTRO}
PROJECT=${COMPOSE_PROJECT:-$NAME}
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SIM_DIR=$(dirname "$HERE")                       # <checkout>/sim: the compose files and the Dockerfile are here
AIWORKER_PARENT=${AIWORKER_PARENT:-$(dirname "$(dirname "$SIM_DIR")")}
AIWORKER_DATA_ROOT=${AIWORKER_DATA_ROOT:-$AIWORKER_PARENT/aiworker_data}
VENV_ROOT=${VENV_ROOT:-/venv}                    # inside the container's filesystem: no mount, `make install` makes the venvs
AIWORKER_GPU=${AIWORKER_GPU:-auto}

say() { echo "[aiworker_container] $*"; }

# docker must exist and answer; a clear message otherwise
docker_ok() {
  command -v "$DOCKER" >/dev/null 2>&1 || { say "docker not found: the container $NAME needs it"; return 1; }
  local out
  out=$("$DOCKER" info 2>&1 >/dev/null) || { say "docker does not answer: $out"; return 1; }
}

container_state() { "$DOCKER" container inspect -f '{{.State.Status}}' "$NAME" 2>/dev/null || true; }
container_image() { "$DOCKER" container inspect -f '{{.Config.Image}}' "$NAME" 2>/dev/null || true; }

step_image() {
  if "$DOCKER" image inspect "$IMAGE" >/dev/null 2>&1 && [ "${REBUILD:-0}" != 1 ]; then say "image $IMAGE: exists, kept (REBUILD=1 builds it again)"; return 0; fi
  say "building $IMAGE from ros:$ROS_DISTRO-ros-base (sim/docker/Dockerfile; needs the network) ..."
  "$DOCKER" build -t "$IMAGE" --build-arg ROS_DISTRO="$ROS_DISTRO" --build-arg UID1000_USER="${UID1000_USER:-}" -f "$SIM_DIR/docker/Dockerfile" "$SIM_DIR/docker"
  say "built $IMAGE"
}

# the GPU overlay is added only when the host has the nvidia runtime (or AIWORKER_GPU=1): a host without nvidia works as it is
gpu_files() {
  case "$AIWORKER_GPU" in
    1) echo "-f $SIM_DIR/docker-compose.gpu.yml" ;;
    0) ;;
    *) "$DOCKER" info --format '{{json .Runtimes}}' 2>/dev/null | grep -q nvidia && echo "-f $SIM_DIR/docker-compose.gpu.yml" || true ;;
  esac
}

compose_up() {
  local gpu flags=$1
  gpu=$(gpu_files)
  if [ -n "$gpu" ]; then say "GPU overlay: docker-compose.gpu.yml (nvidia runtime)"; else say "no GPU overlay (no nvidia runtime on this host, or AIWORKER_GPU=0)"; fi
  : "${RUN_DOMAIN_ID:?RUN_DOMAIN_ID is required (RUN_DOMAIN_ID in sim/docker/ros/<distro>.env, or ROS_ID=)}"
  # $gpu holds at most "-f <file>", so the word splitting is intended
  # shellcheck disable=SC2086
  AIWORKER_SIM_CONTAINER="$NAME" ROS_DISTRO="$ROS_DISTRO" RUN_DOMAIN_ID="$RUN_DOMAIN_ID" RMW_IMPLEMENTATION="${RMW_IMPLEMENTATION:-rmw_fastrtps_cpp}" \
    AIWORKER_PARENT="$AIWORKER_PARENT" AIWORKER_DATA_ROOT="$AIWORKER_DATA_ROOT" VENV_ROOT="$VENV_ROOT" \
    "$DOCKER" compose -p "$PROJECT" -f "$SIM_DIR/docker-compose.yml" $gpu up -d $flags
}

step_up() {
  step_old_note
  step_image
  # the host folders are made by us, else docker makes them owned by root
  mkdir -p "$AIWORKER_DATA_ROOT/hf_cache"
  local state img src flags="" dests m old=0
  state=$(container_state); img=$(container_image)
  if [ -n "$img" ] && [ "$img" != "$IMAGE" ]; then
    say "refused: container $NAME was made from image $img, but ROS_DISTRO=$ROS_DISTRO uses $IMAGE: another release lives under this name (AIWORKER_SIM_CONTAINER=<other name>)"; return 1; fi
  if [ -n "$state" ]; then
    # a container made before a mount existed, or on another checkout: named; recreated only with RECREATE=1 (the venvs are then gone)
    src=$("$DOCKER" container inspect -f '{{range .Mounts}}{{if eq .Destination "/sim"}}{{.Source}}{{end}}{{end}}' "$NAME" 2>/dev/null || true)
    dests=$("$DOCKER" container inspect -f '{{range .Mounts}}{{.Destination}} {{end}}' "$NAME" 2>/dev/null | tr '\n' ' ' || true)
    for m in /aiworker_parent; do
      case " $dests " in *" $m "*) ;; *) old=1; say "WARNING: $NAME has no $m mount (made before it)" ;; esac; done
    [ -z "$src" ] || [ "$src" = "$SIM_DIR" ] || { old=1; say "WARNING: /sim of $NAME is $src, not $SIM_DIR (another checkout)"; }
    if [ "$old" = 1 ] && [ "${RECREATE:-0}" = 1 ]; then
      say "RECREATE=1: $NAME is recreated; /sim and the data folder are bind mounts and stay, but the venvs are gone: run make install again"; flags=--force-recreate; state=""
    elif [ "$old" = 1 ]; then say "  RECREATE=1 recreates it"; fi
  fi
  case "$state" in
    running) say "container $NAME: running, kept" ;;
    "")      say "creating the container $NAME (image $IMAGE, project $PROJECT)"; compose_up "$flags" ;;
    paused)  say "container $NAME: paused, unpause"; "$DOCKER" unpause "$NAME" >/dev/null ;;
    *)       say "container $NAME: $state, start"; "$DOCKER" start "$NAME" >/dev/null ;;
  esac
}

# is the venv $1 (aiworker_venv|mujoco_venv|issac_venv) there? (its python runs inside the container)
venv_there() { "$DOCKER" exec "$NAME" test -x "$VENV_ROOT/$1/bin/python" >/dev/null 2>&1; }

# the venv steps run a setup script INSIDE the container: pip there, so the python and the pins of this release apply
step_venv_aiworker() {
  say "in $NAME: setup_api.sh setup (pip needs the network; the venv root is $VENV_ROOT inside the container)"
  "$DOCKER" exec -e VENV_ROOT="$VENV_ROOT" -e ROS_DISTRO="$ROS_DISTRO" -w /sim "$NAME" bash scripts/setup_api.sh setup
}

step_venv_mujoco() {
  say "in $NAME: setup_mujoco.sh setup (pip needs the network)"
  "$DOCKER" exec -e VENV_ROOT="$VENV_ROOT" -e ROS_DISTRO="$ROS_DISTRO" -w /sim "$NAME" bash scripts/setup_mujoco.sh setup
}

# Isaac Lab is version-specific and its wheels are several GB: the spec is checked before any docker command and never guessed
need_issac_spec() {
  [ -n "${ISSAC_SPEC:-}" ] || { say "ISSAC_SPEC is not set (the exact Isaac Lab pip spec, never guessed): make install SIM=issac ISSAC_SPEC='<spec>' (docs/isaac.md)"; return 1; }
}

step_venv_issac() {
  say "in $NAME: setup_issac.sh setup (pip, several GB, needs the network)"
  "$DOCKER" exec -e VENV_ROOT="$VENV_ROOT" -e ISSAC_SPEC="$ISSAC_SPEC" -e ISSAC_PYTHON="${ISSAC_PYTHON:-}" "$NAME" bash /sim/isaac/setup_issac.sh setup
}

# the sim venvs need the robot's venv too (the sim API runs in it): made when absent
ensure_aiworker_venv() { venv_there aiworker_venv || step_venv_aiworker; }

step_check() {
  local state
  state=$(container_state)
  [ "$state" = running ] || { say "container $NAME: ${state:-not there}"; return 1; }
  venv_there aiworker_venv || { say "no $VENV_ROOT/aiworker_venv in $NAME: make install"; return 1; }
  say "container $NAME running, aiworker_venv present"
}

# make run SIM=mujoco: container up, both venvs there (made when missing; the Makefile skips this step with AUTO_INSTALL=0)
step_ensure_mujoco() {
  step_up
  ensure_aiworker_venv
  venv_there mujoco_venv || step_venv_mujoco
  say "ready: container $NAME, aiworker_venv and mujoco_venv in $VENV_ROOT"
}

# the container of the earlier layout (aiworker_sim_<distro>): only looked at (a read-only inspect), never stopped, removed or entered
step_old_note() {
  local old=aiworker_sim_$ROS_DISTRO
  [ "$NAME" != "$old" ] || return 0
  "$DOCKER" container inspect "$old" >/dev/null 2>&1 || return 0
  say "note: the old container $old of the earlier layout exists (host network: it may hold the same ports and ROS domain); this stack runs in $NAME. Retire the old one yourself (docs/containers.md); everything it served is bind-mounted"
}

case "$CMD" in
  old-note)      command -v "$DOCKER" >/dev/null 2>&1 || exit 0; step_old_note ;;
  image)         docker_ok; step_image ;;
  up)            docker_ok; step_up ;;
  venv-aiworker) docker_ok; step_up; step_venv_aiworker ;;
  venv-mujoco)   docker_ok; step_up; ensure_aiworker_venv; step_venv_mujoco ;;
  venv-issac)    need_issac_spec; docker_ok; step_up; ensure_aiworker_venv; step_venv_issac ;;
  ensure-mujoco) docker_ok; step_ensure_mujoco ;;
  check)         docker_ok; step_check ;;
  *) echo "usage: $0 image|up|venv-aiworker|venv-mujoco|venv-issac|ensure-mujoco|check|old-note"; exit 2 ;;
esac
