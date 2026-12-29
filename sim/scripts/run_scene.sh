#!/bin/bash
# Run a workshop scene inside the sim container (make calls it from the checkout, mounted under /workdir).
#
#   SCENE=workbench_pick_place ROBOT=ffw_bg2 PORT=21021 SCENE_PORT=22021 ROS_DISTRO=humble bash scripts/run_scene.sh start
#   bash scripts/run_scene.sh stop | status | logs
#
# start runs TWO servers:
#   scripts/scene_server.py on $SCENE_PORT (default 22021): HTTP /health, /scene, /snapshot.png, POST /camera/<name>, and the robot's
#     real-like ROS 2 topics (rule R14: compressed cameras and wrist depth, /joint_states, /estop/state, the controllers' joint_trajectory;
#     on by default, ROS=0 turns it off, no rclpy = HTTP only; the words `ROS: on domain N` / `ROS: off (reason)` go to $ROS_STATUS_FILE)
#   the robot_agent API (python -m aiworker_robot.serve) on $PORT (required, no default): the port the dashboard connects to
# It needs mujoco_venv (scene server) and aiworker_venv (API) under $VENV_ROOT (default /venv): make install SIM=mujoco makes them, make run SIM=mujoco
# too. API=0 starts the scene server alone, on $PORT.
# PYTHON overrides the scene server's interpreter (default $VENV_ROOT/mujoco_venv/bin/python); API_HOST the bind address (default 127.0.0.1).
# API_SAVED_HOST (make passes the host remembered by `make api-set`) opens the API only; API_HOST wins over it.
# Both servers bind 127.0.0.1 unless API_HOST is given. MOTION=1 serves joint states and moves: API_HOST then opens the API only.
# ROS: both servers run with the release sourced (ROS_SETUP, default /opt/ros/$ROS_DISTRO/setup.bash; a missing file = no ROS, HTTP
# only) and with ROS_DOMAIN_ID / RMW_IMPLEMENTATION from the caller, else from sim/docker/ros/$ROS_DISTRO.env (humble: domain 51).
# ODOM_NOISE=0.02 / ODOM_BIAS="0.02 0.03" (SG2 only): the sim base's odometry is off by that fraction on every step, white noise / a
#   systematic scale error of distances and turns (default exact; the SLAM runs use the bias for a drift, docs/slam_navigation.md).
# BACKEND=issac (make run SIM=issac): the same pair, the scene server with issac_venv on Isaac (aiworker_robot/isaac_driver.py).
#   Its pid files, logs and run outputs go to $RUN_OUT with the prefix issac_; stop ends every Isaac server recorded there
#   (make gives every checkout the same RUN_OUT, so also a server another checkout started).
#   AIWORKER_REPO, ROBOT_BODY_DIR, ROBOT_AGENT_DIR name the code folders (container paths) both servers read.
# The life of the servers (pid files, wait, stop, status, logs) is robot_body's mk/sh/sim_proc.sh (SIM_PROC_SH overrides).
SIM=${SIM_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}      # the sim/ folder of the checkout that runs
SCENE=${SCENE:-workbench_pick_place}
ROBOT=${ROBOT:-ffw_sg2}   # the SG2 is the default robot; ROBOT=ffw_bg2 selects the BG2
PORT=${PORT:?PORT is not set: the API port comes from the Makefile (robot_body ports: mujoco 21021, issac 21022)}
WITH_API=${API:-1}
if [ "$WITH_API" = 1 ]; then SCENE_PORT=${SCENE_PORT:-22021}; else SCENE_PORT=$PORT; fi   # without the API the scene server keeps PORT
VENV_ROOT=${VENV_ROOT:-/venv}                         # the venvs live in the container's own filesystem
BACKEND=${BACKEND:-mujoco}
if [ "$BACKEND" = issac ]; then
    PY=${PYTHON:-$VENV_ROOT/issac_venv/bin/python}    # the scene server: Isaac Lab (make install SIM=issac)
    PREFIX=issac_; INSTALL_HINT="make install SIM=issac"
    WAIT_S=${WAIT_S:-900}                             # the first start of a container compiles shaders for minutes
    STOP_TRIES=${STOP_TRIES:-60}                      # half seconds: Kit takes a while to close
else
    PY=${PYTHON:-$VENV_ROOT/mujoco_venv/bin/python}   # the scene server: mujoco_venv (made by make install SIM=mujoco)
    PREFIX=; INSTALL_HINT="make install SIM=mujoco"
    WAIT_S=${WAIT_S:-30}
    STOP_TRIES=${STOP_TRIES:-20}
fi
API_PY=$VENV_ROOT/aiworker_venv/bin/python               # the API: aiworker_venv (made by make install)
OUT=${RUN_OUT:-${SIM_OUT:-$SIM/out}}; mkdir -p "$OUT"  # SIM_OUT: the one writable place of the container
PIDFILE=$OUT/${PREFIX}scene_$SCENE_PORT.pid             # one pid file per port, so two scenes can run side by side
LOG=$OUT/${PREFIX}scene_$SCENE_PORT.log
# humble and jazzy share sim/out and the API port: the API's files are per distro
API_NAME=$OUT/${PREFIX}api_${PORT}_${ROS_DISTRO:-humble}
API_PIDFILE=$API_NAME.pid
API_LOG=$API_NAME.log
OLD_API_PIDFILE=$OUT/${PREFIX}api_$PORT.pid             # a server started before the distro was in the name
LEGACY_PIDFILE=$OUT/scene_$PORT.pid                     # the first version ran the scene server on PORT itself (no API); its server may still be up
# the code folders: make names them; by hand, this checkout and its siblings under /workdir
export ROBOT_BODY_DIR=${ROBOT_BODY_DIR:-${AIWORKER_CODE:-/workdir}/robot_body}
AIWORKER_REPO=${AIWORKER_REPO:-${AIWORKER_CODE:+$AIWORKER_CODE/aiworker_robot}}
AIWORKER_REPO=${AIWORKER_REPO:-$(dirname "$SIM")}
ROBOT_AGENT_DIR=${ROBOT_AGENT_DIR:-${AIWORKER_CODE:-/workdir}/robot_agent}
# both servers listen on loopback unless API_HOST is given; with MOTION=1 it opens the API, never the scene server
MOTION=${MOTION:-0}
HOST=${API_HOST:-${API_SAVED_HOST:-127.0.0.1}}
if [ "$MOTION" = 1 ]; then SCENE_HOST=127.0.0.1; else SCENE_HOST=${API_HOST:-127.0.0.1}; fi
PROBE_HOST=${HOST/0.0.0.0/127.0.0.1}                   # where this script connects to probe the API
SCENE_PROBE=${SCENE_HOST/0.0.0.0/127.0.0.1}            # and the scene server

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

# ROS environment for both servers (they inherit it): source the release, then fill the domain and RMW from the release file
ROS_DISTRO=${ROS_DISTRO:-humble}
RELEASE_ENV=$SIM/docker/ros/$ROS_DISTRO.env
# print KEY=value of the release file (single-token lines, see humble.env) without sourcing it into this shell
release_value() { [ -f "$RELEASE_ENV" ] && sed -n "s/^$1=//p" "$RELEASE_ENV" | head -n 1; return 0; }
setup_ros_env() {
    source_ros                                           # puts rclpy on PYTHONPATH and its libraries on LD_LIBRARY_PATH
    [ -n "${ROS_DOMAIN_ID:-}" ] || ROS_DOMAIN_ID=$(release_value RUN_DOMAIN_ID)
    [ -n "${RMW_IMPLEMENTATION:-}" ] || RMW_IMPLEMENTATION=$(release_value RMW_IMPLEMENTATION)
    [ -z "$ROS_DOMAIN_ID" ] || export ROS_DOMAIN_ID
    [ -z "$RMW_IMPLEMENTATION" ] || export RMW_IMPLEMENTATION
    return 0
}
setup_ros_env

# ROBOT=ffw_sg2: the "scene server" is the ONE motion service on the SG2 in MuJoCo (python -m aiworker_robot.real --link mujoco, DISARMED,
# loopback) and it publishes ROS like the real robot (rule R14; ROS=0 turns that off). ROBOT=ffw_bg2 on MuJoCo: scene_server.py publishes
# the BG2's real-like topics the same way (job AB). Either ROS side runs in the sim's OWN domain (40 + the profile's port slot), loopback
# only, with no Zenoh: both servers get that environment, so that the API's ROS connections meet the sim's topics. Isaac is not touched.
SG2=0; [ "$ROBOT" = ffw_sg2 ] && [ "$BACKEND" != issac ] && SG2=1
ROS_PROFILE=; [ "$BACKEND" != issac ] && case "$ROBOT" in ffw_sg2|ffw_bg2) ROS_PROFILE=$ROBOT ;; esac   # the profile whose contract the sim publishes
SG2_SCENE=$SCENE; [ "$SG2" = 1 ] && case "$SCENE" in */*) ;; *) SG2_SCENE=sg2/$SCENE ;; esac   # the SG2 scenes are in sim/scenes/sg2/
ROS_STATUS_FILE=$OUT/ros_status_$SCENE_PORT.txt          # the RUNNING line's `ROS: on domain N` / `ROS: off (reason)` (make run reads it)
setup_sim_ros_env() {
    local domain var
    domain=$(PYTHONPATH="$AIWORKER_REPO:$ROBOT_BODY_DIR${PYTHONPATH:+:$PYTHONPATH}" "$PY" -m aiworker_robot.real.sim_ros_backend domain "$ROS_PROFILE" 2>/dev/null) || domain=
    for var in $(compgen -e | grep -E '^(ZENOH_|RMW_ZENOH)'); do unset "$var"; done   # no Zenoh setting reaches the sim
    case "${RMW_IMPLEMENTATION:-}" in *zenoh*) export RMW_IMPLEMENTATION=$(release_value RMW_IMPLEMENTATION) ;; esac
    if [ -n "$domain" ]; then
        export ROS_DOMAIN_ID=$domain ROS_LOCALHOST_ONLY=1 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
    else
        echo "note: the $ROS_PROFILE sim's ROS domain is unknown (robot_body without simros?): the sim says ROS: off" >&2
    fi
}
[ -n "$ROS_PROFILE" ] && setup_sim_ros_env
# ROS=0 (the owner's flag): no topics, so the API's dashboard polls the cameras over HTTP instead of subscribing to topics nobody sends
ROS_OFF=0; case "$(echo "${ROS:-1}" | tr '[:upper:]' '[:lower:]')" in 0|off|false|no) ROS_OFF=1 ;; esac

is_running() { alive "$PIDFILE"; }
api_running() { alive "$API_PIDFILE"; }

start_scene() {
    local server
    rm -f "$ROS_STATUS_FILE"                              # the words of an earlier run must not stand for this one if the start fails
    # PYTHONPATH: the scene server's camera publisher imports aiworker_robot (camera topics); mujoco_venv does not hold the repos, so the
    # repo folder of the read-only parent mount goes on the path (nothing is installed or written there)
    if [ "$BACKEND" = issac ]; then
        # Isaac must not see the ROS python or its libraries (env -u); env becomes python, so the recorded pid is the server
        server=(env -u PYTHONPATH -u LD_LIBRARY_PATH BACKEND="$BACKEND" SCENE="$SCENE" ROBOT="$ROBOT" PORT="$SCENE_PORT"
                API_HOST="$SCENE_HOST" MOTION="$MOTION" ISSAC_OUT="$OUT/issac_$SCENE_PORT" SCENE_MANIFEST_DIR="$OUT/manifest"
                PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$AIWORKER_REPO:$ROBOT_BODY_DIR" "$PY" -u "$SIM/scripts/scene_server.py")
    elif [ "$SG2" = 1 ]; then
        # the e-stop latch of the sim has its own folder: the real service (another process of this container) keeps its own latch in $OUT
        server=(env MUJOCO_GL="${MUJOCO_GL:-egl}" PYTHONPATH="$AIWORKER_REPO:$ROBOT_BODY_DIR:$ROBOT_AGENT_DIR${PYTHONPATH:+:$PYTHONPATH}"
                PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 "$PY" -m aiworker_robot.real --link mujoco --profile ffw_sg2
                --host 127.0.0.1 --port "$SCENE_PORT" --scene "$SG2_SCENE" --latch-dir "$OUT/sg2_sim_latch"
                --sim-speed "${SIM_SPEED:-3}"   # robot_body rule R16: the sim moves SIM_SPEED (default 3) times the robot's pace
                --ros-status-file "$ROS_STATUS_FILE" ${ODOM_NOISE:+--odom-noise "$ODOM_NOISE"} ${ODOM_BIAS:+--odom-bias $ODOM_BIAS})   # SLAM runs
    else
        # ROS_STATUS_FILE: where the scene server leaves its `ROS: on domain N` / `ROS: off (reason)` words for make run
        server=(env MUJOCO_GL="${MUJOCO_GL:-egl}" SCENE="$SCENE" ROBOT="$ROBOT" PORT="$SCENE_PORT" API_HOST="$SCENE_HOST"
                MOTION="$MOTION" PYTHONPATH="$AIWORKER_REPO${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1
                SCENE_MANIFEST_DIR="$OUT/manifest" ROS_STATUS_FILE="$ROS_STATUS_FILE"
                "$PY" "$SIM/scripts/scene_server.py")
    fi
    PROBE=$SCENE_PROBE start_one "scene $SCENE" "$SCENE_PORT" "$PIDFILE" "$LOG" /health "${server[@]}"
}

start_api() {
    # PYTHONDONTWRITEBYTECODE: the code folders are mounted read-only; AIWORKER_SCENE_URL: where the skills find the scene server
    # the skills import robot_body: the one both servers read goes before the venv's link
    local code_path="$ROBOT_BODY_DIR${PYTHONPATH:+:$PYTHONPATH}" cameras=auto
    if [ "$BACKEND" = issac ]; then
        code_path="$AIWORKER_REPO:$ROBOT_BODY_DIR:$ROBOT_AGENT_DIR${PYTHONPATH:+:$PYTHONPATH}"
        cameras=http                                     # Isaac publishes no ROS image topics: the frames are polled
    elif [ "$ROS_OFF" = 1 ]; then
        cameras=http                                     # ROS=0: the sim publishes no topics, so the frames are polled too
    fi
    # the skills read the robot's facts (poses, finger angles, grasp data) from the profile AIWORKER_PROFILE names: the SG2 and the BG2
    # each get their own (the code's fallback is the SG2); another variant gets none and so reads the fallback
    local profile_env=(); case "$ROBOT" in ffw_sg2|ffw_bg2) profile_env=(AIWORKER_PROFILE=$ROBOT) ;; esac
    # the site folder is the package's tracked configs/ (robot_body rule R17); a copy under $OUT only when asked
    # (AIWORKER_RUN_DIR: tests, dry runs) or when the checkout is read-only (a worktree inside the container)
    local SITE_ARGS=()
    if [ -n "${AIWORKER_RUN_DIR:-}" ]; then
        SITE_ARGS=(--run-dir "$AIWORKER_RUN_DIR")
    elif [ -d "$AIWORKER_REPO/aiworker_robot/configs" ] && [ ! -w "$AIWORKER_REPO/aiworker_robot/configs" ]; then
        echo "note: $AIWORKER_REPO/aiworker_robot/configs is read-only: this run uses a copy under $OUT/${PREFIX}api_$PORT"
        SITE_ARGS=(--run-dir "$OUT/${PREFIX}api_$PORT")
    fi
    PROBE=$PROBE_HOST start_one API "$PORT" "$API_PIDFILE" "$API_LOG" /skills \
        env PYTHONPATH="$code_path" PYTHONDONTWRITEBYTECODE=1 AIWORKER_SCENE_URL="http://$SCENE_PROBE:$SCENE_PORT" ROBOT="$ROBOT" \
        "${profile_env[@]}" \
        "$API_PY" -m aiworker_robot.serve --host "$HOST" --port "$PORT" --scene-port "$SCENE_PORT" \
        "${SITE_ARGS[@]}" --camera-kind "$cameras"
}

start() {
    [ -f "$SIM/scenes/$SG2_SCENE.xml" ] || { echo "no scene $SG2_SCENE in $SIM/scenes" >&2; return 1; }
    [ -f "$SIM/third_party/robotis_mujoco_menagerie/robotis_ffw/$ROBOT.xml" ] \
        || { echo "robot model missing: run 'make fetch-models' on the host (make run SIM=mujoco does it by itself unless FETCH_MODELS=0)" >&2; return 1; }
    if [ ! -x "$PY" ] && ! command -v "$PY" >/dev/null 2>&1; then   # refuse before anything starts
        echo "scene server environment missing ($PY): run '$INSTALL_HINT' on the host (make run does it by itself)" >&2
        return 1
    fi
    if [ "$WITH_API" = 1 ] && [ ! -x "$API_PY" ]; then   # refuse before anything starts
        echo "API environment missing ($API_PY): run 'make install SIM=mujoco' on the host (make run SIM=mujoco does it by itself); API=0 starts the scene server alone" >&2
        return 1
    fi
    stop_legacy_scene   # an old scene server on the API port would block the API from binding it
    start_scene || return 1
    [ "$WITH_API" = 1 ] || return 0
    or_stop "$PIDFILE" scene start_api                    # no half-started pair: the scene stops too
}

# With the API, PORT belongs to the API. A scene server left on PORT by the first version (pid file scene_<PORT>.pid) is stopped.
stop_legacy_scene() {
    [ "$BACKEND" != issac ] && [ "$WITH_API" = 1 ] && [ "$LEGACY_PIDFILE" != "$PIDFILE" ] && stop_one "$LEGACY_PIDFILE" "old scene server on :$PORT"
    return 0
}

# one Isaac at a time: every Isaac server recorded in $OUT (shared by all checkouts) is stopped, whatever ports this
# call names; the APIs first.
stop_issac() {
    stop_recorded "$OUT"/issac_api_*.pid "$OUT"/issac_scene_*.pid || echo "not running"
    return 0
}

stop() {
    [ "$BACKEND" = issac ] && { stop_issac; return 0; }
    is_running || api_running || alive "$OLD_API_PIDFILE" || alive "$LEGACY_PIDFILE" || echo "not running"
    stop_one "$API_PIDFILE" API                          # the API first: it talks to the scene server
    stop_one "$OLD_API_PIDFILE" API
    stop_one "$PIDFILE" scene
    stop_legacy_scene
    return 0
}

status() {
    local rc=0
    SHOW_BODY=1 status_one scene "$SCENE_PORT" "$PIDFILE" "http://$SCENE_PROBE:$SCENE_PORT/health" || rc=1
    [ "$WITH_API" != 1 ] || status_one API "$PORT" "$API_PIDFILE" "http://$PROBE_HOST:$PORT/skills" || rc=1
    return $rc
}

logs() {
    if [ "$WITH_API" = 1 ]; then show_logs "$LOG" "$API_LOG"; else show_logs "$LOG"; fi
}

run_verb "${1:-}"
