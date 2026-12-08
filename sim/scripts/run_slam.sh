#!/bin/bash
# slam_toolbox on the SG2 SIM's topics, inside the sim container (job SL1). NEVER for the real robot: it refuses any environment that is
# not the sim's own isolated ROS domain (assert_isolated), and it only listens (no cmd_vel is published by SLAM: the base service is the
# one writer, docs/MAP.md).
#
#   bash scripts/run_slam.sh start          # needs the sim running with ROS on (run_scene.sh, ROBOT=ffw_sg2); slam_toolbox, sync mode
#   bash scripts/run_slam.sh status         # lifecycle state, the /map publisher, and the one-writer check (no cmd_vel publisher of SLAM)
#   bash scripts/run_slam.sh save NAME      # map_saver_cli -> $MAP_DIR/NAME.yaml + NAME.pgm (default $OUT/maps, writable in the container)
#   bash scripts/run_slam.sh check NAME     # the saved map against the scene's true walls (needs no ROS): exit 1 when it is off by more than 0.1 m
#   bash scripts/run_slam.sh stop
# The drive between start and save is a separate client of the base service, never SLAM: python -m aiworker_robot.slam_drive --url <service>.
#
# What it does, in order: (1) python -m aiworker_robot.slam_env gives the isolated environment (domain 40 + the profile's slot = 41,
# loopback only, no Zenoh) or the run stops; (2) it checks the slam_toolbox and nav2_map_server packages and that the sim publishes /scan
# and /tf; (3) `ros2 launch slam_toolbox online_sync_launch.py` with ROBOTIS's mapper_params_online_sync.yaml and use_sim_time:=false
# (that launch file defaults to true: with no /clock, nothing would ever run).
# Settings: ROBOT_BODY_DIR, AIWORKER_REPO (container paths of the code, as run_scene.sh), VENV_ROOT (/venv), SLAM_PARAMS (the yaml),
# MAP_DIR, RUN_OUT / SIM_OUT (pid file and log), ROS_DISTRO (jazzy; only the distro with slam_toolbox installed in the container).
SIM=${SIM_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}      # the sim/ folder of the checkout that runs
VENV_ROOT=${VENV_ROOT:-/venv}
ROS_DISTRO=${ROS_DISTRO:-jazzy}
OUT=${RUN_OUT:-${SIM_OUT:-$SIM/out}}; mkdir -p "$OUT"
MAP_DIR=${MAP_DIR:-$OUT/maps}
PARAMS=${SLAM_PARAMS:-$SIM/config/slam/mapper_params_online_sync.yaml}
PIDFILE=$OUT/slam_toolbox.pid
LOG=$OUT/slam_toolbox.log
NODE=/slam_toolbox                                       # the node name of online_sync_launch.py
export ROBOT_BODY_DIR=${ROBOT_BODY_DIR:-${AIWORKER_CODE:-/workdir}/robot_body}
AIWORKER_REPO=${AIWORKER_REPO:-$(dirname "$SIM")}
API_PY=$VENV_ROOT/aiworker_venv/bin/python               # has PyYAML for the profile (robot_body and the repo come on PYTHONPATH)
WAIT_S=${WAIT_S:-60}
STOP_TRIES=${STOP_TRIES:-30}                             # half seconds slam_toolbox has to end after SIGTERM

die() { echo "$*" >&2; exit 1; }

# the shared pid-file helpers of robot_body (alive, stop_one, forget, pid_space, start_stamp, source_ros)
SIM_PROC=${SIM_PROC_SH:-$ROBOT_BODY_DIR/mk/sh/sim_proc.sh}
[ -f "$SIM_PROC" ] || die "robot_body's mk/sh/sim_proc.sh not found ($SIM_PROC): set ROBOT_BODY_DIR=<folder that holds the package robot_body>"
# shellcheck disable=SC1090
. "$SIM_PROC"

# (1) the sim's own ROS environment, or no run. The python module prints `unset` / `export` lines after assert_isolated; a second look
# in bash refuses the real robot's domain and any Zenoh variable, whatever a caller put in the environment.
isolate() {
    local lines
    cd "$AIWORKER_REPO" || die "no code folder $AIWORKER_REPO"   # python -m reads the repo's own package first
    lines=$(PYTHONPATH="$AIWORKER_REPO:$ROBOT_BODY_DIR" PYTHONDONTWRITEBYTECODE=1 "$API_PY" -m aiworker_robot.slam_env) \
        || die "the sim's isolated ROS environment could not be made: no SLAM run (see the line above)"
    eval "$lines"
    source_ros                                           # after the isolation: the release's setup.bash does not touch the domain
    [ -n "${ROS_DOMAIN_ID:-}" ] && [ "$ROS_DOMAIN_ID" != 30 ] || die "ROS_DOMAIN_ID is '${ROS_DOMAIN_ID:-}': not the sim's own domain"
    [ "${ROS_LOCALHOST_ONLY:-}" = 1 ] || die "ROS_LOCALHOST_ONLY is not 1: the run would leave this machine"
    [ -z "$(compgen -e | grep -E '^(ZENOH_|RMW_ZENOH)')" ] || die "a Zenoh variable is set: the run could reach the real robot"
    case "${RMW_IMPLEMENTATION:-}" in *zenoh*) die "RMW_IMPLEMENTATION is a Zenoh RMW: not the sim's middleware" ;; esac
    return 0
}

# the number after "Publisher count:" of `ros2 topic info` (0 for a topic nobody has made: "Unknown topic"). A fresh ROS command may
# ask before discovery is done and read 0: with a second word (`publishers_of /scan wait`) it asks again, up to 5 times, until it sees one.
publishers_of() {
    local count tries
    for tries in 1 2 3 4 5; do
        count=$(ros2 topic info "$1" --no-daemon 2>/dev/null | sed -n 's/^Publisher count: //p' | head -n 1)
        [ "${count:-0}" -ge 1 ] || [ -z "${2:-}" ] && break
        sleep 1
    done
    echo "${count:-0}"
}
lifecycle_state() { ros2 lifecycle get "$NODE" 2>/dev/null | head -n 1; }
# the topics the node publishes, from `ros2 node info`; asked again until the list names /map (else discovery was not done and
# an empty list would wrongly say "no cmd_vel"); empty after 5 tries
node_publishes() {
    local info tries
    for tries in 1 2 3 4 5; do
        info=$(ros2 node info "$NODE" --no-daemon 2>/dev/null | sed -n '/Publishers:/,/Service Servers:/p')
        case "$info" in *"/map:"*) echo "$info"; return 0 ;; esac
        sleep 1
    done
    return 1
}

start() {
    alive "$PIDFILE" && { echo "slam_toolbox already running (pid $(cat "$PIDFILE"))"; return 0; }
    [ -f "$PARAMS" ] || die "no parameter file $PARAMS"
    isolate
    ros2 pkg prefix slam_toolbox >/dev/null 2>&1 \
        || die "slam_toolbox is not installed in this container: sudo apt-get install ros-$ROS_DISTRO-slam-toolbox ros-$ROS_DISTRO-nav2-map-server"
    [ "$(publishers_of /scan wait)" -ge 1 ] \
        || die "nobody publishes /scan on domain $ROS_DOMAIN_ID: start the sim first (run_scene.sh, ROBOT=ffw_sg2, ROS on, a scene with walls)"
    [ "$(publishers_of /tf wait)" -ge 1 ] || die "nobody publishes /tf on domain $ROS_DOMAIN_ID (the sim's odom -> base_link)"
    # use_sim_time:=false: the sim has no /clock and stamps with the wall clock; slam_params_file: ROBOTIS's values
    nohup setsid ros2 launch slam_toolbox online_sync_launch.py slam_params_file:="$PARAMS" use_sim_time:=false > "$LOG" 2>&1 &
    echo $! > "$PIDFILE"
    pid_space > "$PIDFILE.space"
    start_stamp $! > "$PIDFILE.start"
    local _
    for _ in $(seq "$WAIT_S"); do
        case "$(lifecycle_state)" in active*) echo "slam_toolbox active on domain $ROS_DOMAIN_ID (pid $(cat "$PIDFILE"), log $LOG)"; return 0 ;; esac
        alive "$PIDFILE" || break
        sleep 1
    done
    echo "slam_toolbox did not become active:" >&2
    tail -20 "$LOG" >&2
    stop_one "$PIDFILE" slam_toolbox >&2
    return 1
}

stop() {
    local pid
    alive "$PIDFILE" || echo "slam_toolbox not running"
    # `ros2 launch` was started in its own process group (setsid): SIGINT to the group is Ctrl-C for the launch file AND its node, the
    # way ros2 launch is meant to end. A SIGTERM to the launch alone left the node running.
    alive "$PIDFILE" && pid=$(cat "$PIDFILE") && kill -INT -- "-$pid" 2>/dev/null
    stop_one "$PIDFILE" slam_toolbox
    [ -z "${pid:-}" ] || kill -KILL -- "-$pid" 2>/dev/null   # whatever of the group is left (a node that ignored SIGINT)
    # a node that outlived its launch file would go on publishing /map: say so (never kill what this script did not start)
    local _
    for _ in $(seq 30); do                               # the node needs a few seconds to leave after its launch file did
        pgrep -f 'slam_toolbox/sync_slam_toolbox_node' >/dev/null || return 0
        sleep 0.5
    done
    echo "warning: a sync_slam_toolbox_node is still running" >&2
    return 0
}

status() {
    local published
    alive "$PIDFILE" || { echo "slam_toolbox not running"; return 1; }
    isolate
    echo "slam_toolbox pid $(cat "$PIDFILE"), domain $ROS_DOMAIN_ID, lifecycle: $(lifecycle_state)"
    echo "/map publishers: $(publishers_of /map wait)   /scan publishers: $(publishers_of /scan wait)   /cmd_vel publishers: $(publishers_of /cmd_vel)"
    published=$(node_publishes) || { echo "cannot read the publishers of $NODE (not discovered): the one-writer check did not run"; return 1; }
    case "$published" in
        *cmd_vel*) echo "WARNING: $NODE publishes cmd_vel"; return 1 ;;
        *) echo "one writer: $NODE publishes no cmd_vel" ;;
    esac
}

save() {
    local name=${1:?usage: run_slam.sh save NAME}
    alive "$PIDFILE" || die "slam_toolbox is not running: nothing to save"
    isolate
    mkdir -p "$MAP_DIR"
    # transient_local: the saver gets the latest map even when it joins late (the s6 service of ROBOTIS does the same)
    ros2 run nav2_map_server map_saver_cli -f "$MAP_DIR/$name" --ros-args -p use_sim_time:=false -p map_subscribe_transient_local:=true \
        || die "map_saver_cli failed"
    [ -s "$MAP_DIR/$name.yaml" ] && [ -s "$MAP_DIR/$name.pgm" ] || die "no map files written in $MAP_DIR"
    echo "saved $MAP_DIR/$name.yaml and $MAP_DIR/$name.pgm"
}

# the closed-loop map check: the saved map against the true walls of the scene (aiworker_robot/slam_map.py), exit 1 when it fails
check() {
    local name=${1:?usage: run_slam.sh check NAME} scene=${SCENE:-mapping_room}
    cd "$AIWORKER_REPO" || die "no code folder $AIWORKER_REPO"
    PYTHONPATH="$AIWORKER_REPO:$ROBOT_BODY_DIR" PYTHONDONTWRITEBYTECODE=1 "$API_PY" -m aiworker_robot.slam_map \
        "$MAP_DIR/$name.yaml" "$SIM/scenes/sg2/$scene.xml"
}

case "${1:-}" in
    start) start ;;
    stop) stop ;;
    status) status ;;
    save) save "${2:-}" ;;
    check) check "${2:-}" ;;
    *) die "usage: run_slam.sh start | stop | status | save NAME | check NAME" ;;
esac
