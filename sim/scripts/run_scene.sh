#!/bin/bash
# Run a workshop scene inside the sim container (cwd = the sim/ folder, /sim in the container).
#
#   SCENE=workbench_pick_place ROBOT=ffw_bg2 PORT=8011 ROS_DISTRO=humble bash scripts/run_scene.sh start
#   bash scripts/run_scene.sh stop | status | logs
#
# start runs scripts/scene_server.py: HTTP /health, /scene, /snapshot.png on $PORT. No ROS bridge yet.
# PYTHON overrides the interpreter (default: python3); API_HOST the bind address (default 0.0.0.0).
SIM=${SIM_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}      # /sim in the container
SCENE=${SCENE:-workbench_pick_place}
ROBOT=${ROBOT:-ffw_bg2}
PORT=${PORT:-8011}
PY=${PYTHON:-python3}
OUT=$SIM/out; mkdir -p "$OUT"
PIDFILE=$OUT/scene_$PORT.pid                            # one pid file per port, so two scenes can run side by side
LOG=$OUT/scene_$PORT.log
HOST=${API_HOST:-0.0.0.0}; PROBE_HOST=${HOST/0.0.0.0/127.0.0.1}   # where this script connects to probe

is_running() { [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; }

start() {
    is_running && { echo "already running (pid $(cat "$PIDFILE"), port $PORT)"; return 0; }
    [ -f "$SIM/scenes/$SCENE.xml" ] || { echo "no scene $SCENE in $SIM/scenes" >&2; return 1; }
    [ -f "$SIM/third_party/robotis_mujoco_menagerie/robotis_ffw/$ROBOT.xml" ] \
        || { echo "robot model missing: run 'make fetch-models' on the host (make run does it by itself unless FETCH_MODELS=0)" >&2; return 1; }
    MUJOCO_GL=${MUJOCO_GL:-egl} SCENE=$SCENE ROBOT=$ROBOT PORT=$PORT API_HOST=$HOST \
        nohup "$PY" "$SIM/scripts/scene_server.py" > "$LOG" 2>&1 &
    echo $! > "$PIDFILE"
    for _ in $(seq 30); do                               # wait up to 30 s for /health
        curl -s -m 1 "$PROBE_HOST:$PORT/health" >/dev/null && { echo "scene $SCENE on :$PORT (pid $(cat "$PIDFILE"))"; return 0; }
        is_running || break
        sleep 1
    done
    echo "scene server failed to start:" >&2; tail -20 "$LOG" >&2; rm -f "$PIDFILE"; return 1
}

stop() {
    is_running || { echo "not running"; rm -f "$PIDFILE"; return 0; }
    local pid; pid=$(cat "$PIDFILE")
    kill "$pid"                                          # SIGTERM first
    for _ in $(seq 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
    kill -9 "$pid" 2>/dev/null                           # still alive after 10 s: force
    rm -f "$PIDFILE"; echo "stopped"
}

status() {
    is_running || { echo "not running (port $PORT)"; return 1; }
    curl -s -m 3 "$PROBE_HOST:$PORT/health" || { echo "pid $(cat "$PIDFILE") alive but /health gives no answer"; return 1; }
    echo
}

case "${1:-}" in
    start) start ;;
    stop) stop ;;
    status) status ;;
    logs) tail -n "${LINES:-50}" "$LOG" ;;
    *) echo "usage: $0 start|stop|status|logs" >&2; exit 2 ;;
esac
