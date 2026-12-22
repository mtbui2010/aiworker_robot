#!/bin/bash
# The REAL robot's two servers, started INSIDE the container aiworker_jazzy (make calls it from the checkout, mounted under /workdir),
# or, with REAL_RUNNER=host, directly on this host (the robot PC: ROS 2 from $ROS_SETUP or /opt/ros/$ROS_DISTRO, python3 or $PYTHON;
# pid files and logs under $RUN_OUT, default sim/out of the checkout). make chooses the runner: sim/scripts/real_runner.sh.
#
#   PORT=8210 SERVICE_PORT=9010 ROS_DISTRO=jazzy bash sim/scripts/run_real.sh start
#   bash sim/scripts/run_real.sh stop | status | logs
#
# start runs TWO servers, both on loopback unless API_HOST is given (it opens the API only, never the motion service):
#   python -m aiworker_robot.real --host 127.0.0.1 --port $SERVICE_PORT --profile $AIWORKER_PROFILE
#     the real motion service (aiworker_robot/real/, ROS 2 to the robot): the HTTP protocol of the scene server plus the safety
#     routes (state, arm, disarm, stop). It starts DISARMED: starting it moves nothing, and nothing here arms it (a person does,
#     from the dashboard).
#   python -m aiworker_robot.serve on $PORT (required): the robot_agent API the dashboard connects to, with
#     AIWORKER_SCENE_URL=http://127.0.0.1:$SERVICE_PORT so that the skills reach the service. The Sim bar is switched off.
# Both run with ROS 2 Jazzy sourced and with the robot's network settings (ROBOTIS docs, "External ROS 2 Communication"):
#   RMW_IMPLEMENTATION=rmw_zenoh_cpp, ROS_DOMAIN_ID=30 and ZENOH_CONFIG_OVERRIDE = Zenoh client of the router on the robot
#   (REAL_ZENOH_ENDPOINT, tcp/192.168.6.2:7447). The caller's values win; else the REAL_* keys of sim/docker/ros/$ROS_DISTRO.env.
# It needs aiworker_venv under $VENV_ROOT (default /venv) and rmw_zenoh_cpp in the image (ros-jazzy-rmw-zenoh-cpp, sim/docker/ros/jazzy.apt:
# a rebuilt image); it installs nothing. The life of the servers (pid files, wait, stop, status, logs) is robot_body's mk/sh/sim_proc.sh.
# Pid files and logs: $OUT/real_service_<port>.* and $OUT/real_api_<port>.*, never the files of a simulator.
SIM=${SIM_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}      # the sim/ folder of the checkout that runs
PORT=${PORT:?PORT is not set: the API port comes from the Makefile (robot_body ports: real 8210)}
SERVICE_PORT=${SERVICE_PORT:-9010}                     # the real motion service (loopback only)
PROFILE=${AIWORKER_PROFILE:-ffw_sg2}                   # the robot's facts: profile/ffw_sg2.yaml
VENV_ROOT=${VENV_ROOT:-/venv}                          # the venvs live in the container's own filesystem
API_PY=$VENV_ROOT/aiworker_venv/bin/python             # both servers: aiworker_venv (made by make install)
# the motion service needs mujoco for straight lines (IK, real/sg2_kinematics.py): aiworker_venv has none, mujoco_venv has it
MUJOCO_PY=$VENV_ROOT/mujoco_venv/bin/python
if [ -x "$MUJOCO_PY" ]; then SERVICE_PY=${PYTHON:-$MUJOCO_PY}; else SERVICE_PY=${PYTHON:-$API_PY}; fi
# REAL_RUNNER=host (set by make on the robot PC, mk/real.mk): no container, no /venv; both servers use PYTHON, else python3
if [ "${REAL_RUNNER:-container}" = host ]; then API_PY=${PYTHON:-python3}; SERVICE_PY=$API_PY; fi
WAIT_S=${WAIT_S:-30}
STOP_TRIES=${STOP_TRIES:-20}
OUT=${RUN_OUT:-${SIM_OUT:-$SIM/out}}; mkdir -p "$OUT"  # SIM_OUT: the one writable place of the container
SERVICE_PIDFILE=$OUT/real_service_$SERVICE_PORT.pid
SERVICE_LOG=$OUT/real_service_$SERVICE_PORT.log
API_PIDFILE=$OUT/real_api_$PORT.pid
API_LOG=$OUT/real_api_$PORT.log
# the code folders: make names them; by hand, this checkout and its siblings under /workdir
export ROBOT_BODY_DIR=${ROBOT_BODY_DIR:-${AIWORKER_CODE:-/workdir}/robot_body}
AIWORKER_REPO=${AIWORKER_REPO:-${AIWORKER_CODE:+$AIWORKER_CODE/aiworker_robot}}
AIWORKER_REPO=${AIWORKER_REPO:-$(dirname "$SIM")}
ROBOT_AGENT_DIR=${ROBOT_AGENT_DIR:-${AIWORKER_CODE:-/workdir}/robot_agent}
HOST=${API_HOST:-127.0.0.1}                            # the API; the service is always on loopback
PROBE_HOST=${HOST/0.0.0.0/127.0.0.1}                   # where this script connects to probe the API
SERVICE_URL=http://127.0.0.1:$SERVICE_PORT

# the shared lifecycle: the file given, else of the robot_body both servers read, else of the importable one, else of /workdir
find_sim_proc() {
    local found file
    found=$(python3 -c 'import os, importlib.util as u; s = u.find_spec("robot_body"); print(os.path.dirname(os.path.dirname(s.origin)) if s and s.origin else "")' 2>/dev/null)
    for file in "${SIM_PROC_SH:-}" "$ROBOT_BODY_DIR/mk/sh/sim_proc.sh" "${found:-/nowhere}/mk/sh/sim_proc.sh" \
                "${AIWORKER_CODE:-/workdir}/robot_body/mk/sh/sim_proc.sh"; do
        [ -f "$file" ] && { echo "$file"; return 0; }
    done
    echo "robot_body's mk/sh/sim_proc.sh not found: set ROBOT_BODY_DIR=<folder that holds the package robot_body>" >&2
    return 1
}
SIM_PROC=$(find_sim_proc) || exit 1
# shellcheck disable=SC1090
. "$SIM_PROC"

# the robot's network settings for both servers (they inherit them): the caller's value, else the REAL_* key of the release file
ROS_DISTRO=${ROS_DISTRO:-jazzy}
RELEASE_ENV=$SIM/docker/ros/$ROS_DISTRO.env
# print KEY=value of the release file (single-token lines) without sourcing it into this shell
release_value() { [ -f "$RELEASE_ENV" ] && sed -n "s/^$1=//p" "$RELEASE_ENV" | head -n 1; return 0; }
setup_robot_env() {
    source_ros                                           # puts rclpy on PYTHONPATH and its libraries on LD_LIBRARY_PATH
    export RMW_IMPLEMENTATION=${RMW_IMPLEMENTATION:-$(release_value REAL_RMW_IMPLEMENTATION)}
    export ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-$(release_value REAL_DOMAIN_ID)}
    local endpoint=${REAL_ZENOH_ENDPOINT:-$(release_value REAL_ZENOH_ENDPOINT)}
    # a client of the router on the robot; the value is the one of the ROBOTIS guide (shared memory on, mode client, the endpoint)
    [ -z "$endpoint" ] || export ZENOH_CONFIG_OVERRIDE="transport/shared_memory/enabled=true;mode=\"client\";connect/endpoints=[\"$endpoint\"]"
    export AIWORKER_PROFILE=$PROFILE
    return 0
}
setup_robot_env

start_service() {
    # the module is the stream real-ros's: say so instead of a traceback when it is not there yet
    PYTHONPATH="$AIWORKER_REPO:$ROBOT_BODY_DIR:$ROBOT_AGENT_DIR${PYTHONPATH:+:$PYTHONPATH}" "$SERVICE_PY" -c 'import aiworker_robot.real' 2>/dev/null \
        || { echo "aiworker_robot.real cannot be imported with $SERVICE_PY (code $AIWORKER_REPO): the real motion service is not in this checkout, or its python lacks a module" >&2; return 1; }
    PROBE=127.0.0.1 start_one "real motion service" "$SERVICE_PORT" "$SERVICE_PIDFILE" "$SERVICE_LOG" /health \
        env PYTHONPATH="$AIWORKER_REPO:$ROBOT_BODY_DIR:$ROBOT_AGENT_DIR${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
        "$SERVICE_PY" -m aiworker_robot.real --host 127.0.0.1 --port "$SERVICE_PORT" --profile "$PROFILE" \
        --kinematics aiworker_robot.real.sg2_kinematics:build --latch-dir "$OUT" \
        --step-limit-rad 3.2 --step-limit-m 0.5 \
        --max-speed-rad-s "${REAL_SPEED_RAD_S:-0.5}" --max-speed-m-s "${REAL_SPEED_M_S:-0.05}"   # one goal per move (docs/real_robot.md)
}

start_api() {
    # AIWORKER_SCENE_URL: where the skills find the service; AIWORKER_SIM_BAR=off: no Sim bar (reset, spawn) on a real robot;
    # AIWORKER_REAL_ROBOT=1: the dashboard starts with the real robot's buttons (aiworker_robot/site.py)
    PROBE=$PROBE_HOST start_one API "$PORT" "$API_PIDFILE" "$API_LOG" /skills \
        env PYTHONPATH="$AIWORKER_REPO:$ROBOT_BODY_DIR:$ROBOT_AGENT_DIR${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
        AIWORKER_SCENE_URL="http://127.0.0.1:$SERVICE_PORT" AIWORKER_SIM_BAR=off AIWORKER_REAL_ROBOT=1 \
        "$API_PY" -m aiworker_robot.serve --host "$HOST" --port "$PORT" --scene-port "$SERVICE_PORT" \
        --run-dir "$OUT/real_api_$PORT"
}

start() {
    if [ ! -x "$API_PY" ] && ! command -v "$API_PY" >/dev/null 2>&1; then   # refuse before anything starts
        echo "API environment missing ($API_PY): run 'make install' on the host" >&2
        return 1
    fi
    if [ "$RMW_IMPLEMENTATION" = rmw_zenoh_cpp ] && [ ! -e "/opt/ros/$ROS_DISTRO/lib/librmw_zenoh_cpp.so" ]; then
        echo "note: rmw_zenoh_cpp is not in this image (ros-jazzy-rmw-zenoh-cpp is in sim/docker/ros/jazzy.apt: rebuild the image); the robot's topics will not be seen" >&2
    fi
    start_service || return 1
    or_stop "$SERVICE_PIDFILE" "real motion service" start_api   # no half-started pair: the service stops too
}

stop() {
    alive "$SERVICE_PIDFILE" || alive "$API_PIDFILE" || echo "not running"
    stop_one "$API_PIDFILE" API                          # the API first: it talks to the service
    stop_one "$SERVICE_PIDFILE" "real motion service"
    return 0
}

status() {
    local rc=0
    SHOW_BODY=1 status_one "real motion service" "$SERVICE_PORT" "$SERVICE_PIDFILE" "$SERVICE_URL/health" || rc=1
    # the safety state (armed, e-stop, stale, link) is a read-only answer of the service
    ! alive "$SERVICE_PIDFILE" || { printf 'safety: '; curl -s -m 3 "$SERVICE_URL/safety" || printf 'no answer'; echo; }
    status_one API "$PORT" "$API_PIDFILE" "http://$PROBE_HOST:$PORT/skills" || rc=1
    return $rc
}

logs() {
    show_logs "$SERVICE_LOG" "$API_LOG"
}

run_verb "${1:-}"
