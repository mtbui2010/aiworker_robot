#!/bin/bash
# Run a workshop scene inside the sim container (cwd = the sim/ folder, /sim in the container).
#
#   SCENE=workbench_pick_place ROBOT=ffw_bg2 PORT=8211 SCENE_PORT=9011 ROS_DISTRO=humble bash scripts/run_scene.sh start
#   bash scripts/run_scene.sh stop | status | logs
#
# start runs TWO servers:
#   scripts/scene_server.py on $SCENE_PORT (default 9011): HTTP /health, /scene, /snapshot.png, POST /camera/<name>, and the four
#     cameras as ROS 2 image topics /aiworker/<camera>/image_raw (when rclpy imports; else HTTP only, one log line)
#   the robot_agent API (python -m aiworker_robot.serve) on $PORT (required, no default): the port the dashboard connects to
# It needs mujoco_venv (scene server) and aiworker_venv (API) under $VENV_ROOT (default /venv): make install SIM=mujoco makes them, make run SIM=mujoco
# too. API=0 starts the scene server alone, on $PORT.
# PYTHON overrides the scene server's interpreter (default $VENV_ROOT/mujoco_venv/bin/python); API_HOST the bind address (default 127.0.0.1).
# API_SAVED_HOST (make passes the host remembered by `make api-set`) opens the API only; API_HOST wins over it.
# Both servers bind 127.0.0.1 unless API_HOST is given. MOTION=1 serves joint states and moves: API_HOST then opens the API only.
# ROS: both servers run with the release sourced (ROS_SETUP, default /opt/ros/$ROS_DISTRO/setup.bash; a missing file = no ROS, HTTP
# only) and with ROS_DOMAIN_ID / RMW_IMPLEMENTATION from the caller, else from sim/docker/ros/$ROS_DISTRO.env (humble: domain 51).
SIM=${SIM_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}      # /sim in the container
SCENE=${SCENE:-workbench_pick_place}
ROBOT=${ROBOT:-ffw_bg2}
PORT=${PORT:?PORT is not set: the API port comes from the Makefile (robot_body ports: mujoco 8211, issac 8212)}
WITH_API=${API:-1}
if [ "$WITH_API" = 1 ]; then SCENE_PORT=${SCENE_PORT:-9011}; else SCENE_PORT=$PORT; fi   # without the API the scene server keeps PORT
VENV_ROOT=${VENV_ROOT:-/venv}                         # the venvs live in the container's own filesystem
PY=${PYTHON:-$VENV_ROOT/mujoco_venv/bin/python}       # the scene server: mujoco_venv (made by make install SIM=mujoco)
API_PY=$VENV_ROOT/aiworker_venv/bin/python               # the API: aiworker_venv (made by setup_api.sh)
OUT=$SIM/out; mkdir -p "$OUT"
PIDFILE=$OUT/scene_$SCENE_PORT.pid                      # one pid file per port, so two scenes can run side by side
LOG=$OUT/scene_$SCENE_PORT.log
API_PIDFILE=$OUT/api_$PORT.pid
API_LOG=$OUT/api_$PORT.log
LEGACY_PIDFILE=$OUT/scene_$PORT.pid                     # the first version ran the scene server on PORT itself (no API); its server may still be up
# robot_body is read from the parent folder of the checkout (mounted read-only at /aiworker_parent), unless ROBOT_BODY_DIR says otherwise
export ROBOT_BODY_DIR=${ROBOT_BODY_DIR:-${AIWORKER_CODE:-/aiworker_parent}/robot_body}
# both servers listen on loopback unless API_HOST is given; with MOTION=1 it opens the API, never the scene server
MOTION=${MOTION:-0}
HOST=${API_HOST:-${API_SAVED_HOST:-127.0.0.1}}
if [ "$MOTION" = 1 ]; then SCENE_HOST=127.0.0.1; else SCENE_HOST=${API_HOST:-127.0.0.1}; fi
PROBE_HOST=${HOST/0.0.0.0/127.0.0.1}                   # where this script connects to probe the API
SCENE_PROBE=${SCENE_HOST/0.0.0.0/127.0.0.1}            # and the scene server

# ROS environment for both servers (they inherit it): source the release, then fill the domain and RMW from the release file
ROS_DISTRO=${ROS_DISTRO:-humble}
ROS_SETUP=${ROS_SETUP:-/opt/ros/$ROS_DISTRO/setup.bash}
RELEASE_ENV=$SIM/docker/ros/$ROS_DISTRO.env
# print KEY=value of the release file (single-token lines, see humble.env) without sourcing it into this shell
release_value() { [ -f "$RELEASE_ENV" ] && sed -n "s/^$1=//p" "$RELEASE_ENV" | head -n 1; return 0; }
setup_ros_env() {
    # shellcheck disable=SC1090
    [ -f "$ROS_SETUP" ] && . "$ROS_SETUP"                # puts rclpy on PYTHONPATH and its libraries on LD_LIBRARY_PATH
    [ -n "${ROS_DOMAIN_ID:-}" ] || ROS_DOMAIN_ID=$(release_value RUN_DOMAIN_ID)
    [ -n "${RMW_IMPLEMENTATION:-}" ] || RMW_IMPLEMENTATION=$(release_value RMW_IMPLEMENTATION)
    [ -z "$ROS_DOMAIN_ID" ] || export ROS_DOMAIN_ID
    [ -z "$RMW_IMPLEMENTATION" ] || export RMW_IMPLEMENTATION
    return 0
}
setup_ros_env

alive() { [ -f "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null; }   # the pid file $1 names a live process
is_running() { alive "$PIDFILE"; }
api_running() { alive "$API_PIDFILE"; }

# wait up to 30 s until $1 (a URL) answers; give up early when the process of pid file $2 has died
wait_for() {
    for _ in $(seq 30); do
        curl -s -m 1 "$1" >/dev/null && return 0
        alive "$2" || return 1
        sleep 1
    done
    return 1
}

# something (not ours: our pid files are checked before) already listens on port $1: starting there would answer from the stranger
port_busy() { (exec 3<>"/dev/tcp/${2:-$PROBE_HOST}/$1") 2>/dev/null; }

start_scene() {
    is_running && { echo "scene already running (pid $(cat "$PIDFILE"), port $SCENE_PORT)"; return 0; }
    port_busy "$SCENE_PORT" "$SCENE_PROBE" && { echo "port $SCENE_PORT is held by another process: scene not started (that process is left alone)" >&2; return 1; }
    # PYTHONPATH: the scene server's camera publisher imports aiworker_robot (camera topics); mujoco_venv does not hold the repos, so the
    # repo folder of the read-only parent mount goes on the path (nothing is installed or written there)
    MUJOCO_GL=${MUJOCO_GL:-egl} SCENE=$SCENE ROBOT=$ROBOT PORT=$SCENE_PORT API_HOST=$SCENE_HOST MOTION=$MOTION \
        PYTHONPATH="${AIWORKER_CODE:-/aiworker_parent}/aiworker_robot${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1 \
        nohup "$PY" "$SIM/scripts/scene_server.py" > "$LOG" 2>&1 &
    echo $! > "$PIDFILE"
    wait_for "$SCENE_PROBE:$SCENE_PORT/health" "$PIDFILE" && { echo "scene $SCENE on :$SCENE_PORT (pid $(cat "$PIDFILE"))"; return 0; }
    echo "scene server failed to start:" >&2; tail -20 "$LOG" >&2; rm -f "$PIDFILE"; return 1
}

start_api() {
    api_running && { echo "API already running (pid $(cat "$API_PIDFILE"), port $PORT)"; return 0; }
    port_busy "$PORT" && { echo "port $PORT is held by another process: API not started (that process is left alone)" >&2; return 1; }
    # PYTHONDONTWRITEBYTECODE: the code folders are mounted read-only; AIWORKER_SCENE_URL: where the skills find the scene server
    PYTHONDONTWRITEBYTECODE=1 AIWORKER_SCENE_URL=http://$SCENE_PROBE:$SCENE_PORT \
        nohup "$API_PY" -m aiworker_robot.serve --host "$HOST" --port "$PORT" --scene-port "$SCENE_PORT" \
        --run-dir "$OUT/api_$PORT" > "$API_LOG" 2>&1 &
    echo $! > "$API_PIDFILE"
    wait_for "$PROBE_HOST:$PORT/skills" "$API_PIDFILE" && { echo "API on :$PORT (pid $(cat "$API_PIDFILE"))"; return 0; }
    echo "API failed to start:" >&2; tail -20 "$API_LOG" >&2; rm -f "$API_PIDFILE"; return 1
}

start() {
    [ -f "$SIM/scenes/$SCENE.xml" ] || { echo "no scene $SCENE in $SIM/scenes" >&2; return 1; }
    [ -f "$SIM/third_party/robotis_mujoco_menagerie/robotis_ffw/$ROBOT.xml" ] \
        || { echo "robot model missing: run 'make fetch-models' on the host (make run SIM=mujoco does it by itself unless FETCH_MODELS=0)" >&2; return 1; }
    if [ ! -x "$PY" ] && ! command -v "$PY" >/dev/null 2>&1; then   # refuse before anything starts
        echo "scene server environment missing ($PY): run 'make install SIM=mujoco' on the host (make run SIM=mujoco does it by itself)" >&2
        return 1
    fi
    if [ "$WITH_API" = 1 ] && [ ! -x "$API_PY" ]; then   # refuse before anything starts
        echo "API environment missing ($API_PY): run 'bash scripts/setup_api.sh setup' in the container (make install SIM=mujoco does it; make run SIM=mujoco too); API=0 starts the scene server alone" >&2
        return 1
    fi
    stop_legacy_scene   # an old scene server on the API port would block the API from binding it
    start_scene || return 1
    [ "$WITH_API" = 1 ] || return 0
    start_api || { stop_one "$PIDFILE" scene; return 1; }   # no half-started pair: the scene stops too
}

# stop the process of pid file $1 (named $2 in the messages): SIGTERM, then SIGKILL after 10 s
stop_one() {
    alive "$1" || { rm -f "$1"; return 0; }
    local pid; pid=$(cat "$1")
    kill "$pid"
    for _ in $(seq 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
    kill -9 "$pid" 2>/dev/null
    rm -f "$1"; echo "stopped $2"
}

# With the API, PORT belongs to the API. A scene server left on PORT by the first version (pid file scene_<PORT>.pid) is stopped.
stop_legacy_scene() {
    [ "$WITH_API" = 1 ] && [ "$LEGACY_PIDFILE" != "$PIDFILE" ] && stop_one "$LEGACY_PIDFILE" "old scene server on :$PORT"
    return 0
}

stop() {
    is_running || api_running || alive "$LEGACY_PIDFILE" || echo "not running"
    stop_one "$API_PIDFILE" API                          # the API first: it talks to the scene server
    stop_one "$PIDFILE" scene
    stop_legacy_scene
    return 0
}

status() {
    local rc=0
    if is_running; then curl -s -m 3 "$SCENE_PROBE:$SCENE_PORT/health" || { echo "scene pid $(cat "$PIDFILE") alive but /health gives no answer"; rc=1; }; echo
    else echo "scene not running (port $SCENE_PORT)"; rc=1; fi
    if [ "$WITH_API" = 1 ]; then
        if api_running; then curl -s -m 3 "$PROBE_HOST:$PORT/skills" >/dev/null && echo "API ok (port $PORT)" || { echo "API pid $(cat "$API_PIDFILE") alive but /skills gives no answer"; rc=1; }
        else echo "API not running (port $PORT)"; rc=1; fi
    fi
    return $rc
}

logs() {
    echo "== $LOG"; tail -n "${LINES:-50}" "$LOG" 2>/dev/null
    [ "$WITH_API" = 1 ] && { echo "== $API_LOG"; tail -n "${LINES:-50}" "$API_LOG" 2>/dev/null; }
    return 0
}

case "${1:-}" in
    start) start ;;
    stop) stop ;;
    status) status ;;
    logs) logs ;;
    *) echo "usage: $0 start|stop|status|logs" >&2; exit 2 ;;
esac
