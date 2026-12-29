#!/bin/bash
# Nav2 + AMCL on the saved map of the SG2 SIM, inside the sim container (job NV1). NEVER for the real robot: it refuses any environment that
# is not the sim's own isolated ROS domain (assert_isolated), and Nav2 does not move the base: its velocity goes to /nav_cmd_vel, where
# aiworker_robot/nav/cmd_bridge.py turns it into POST /base/move steps of the base service, the ONE writer (docs/MAP.md).
#
#   SCENE_PORT=9041 bash scripts/run_nav.sh start     # needs the sim running with ROS on (run_scene.sh, ROBOT=ffw_sg2, scene mapping_room)
#   bash scripts/run_nav.sh status                    # lifecycle states, the bridge's counts and the one-writer check (nobody publishes /cmd_vel)
#   bash scripts/run_nav.sh goal X Y YAW [--degrees]  # NavigateToPose through python -m aiworker_robot.nav.goal; exit 0 = reached (0.15 m, 0.2 rad)
#   bash scripts/run_nav.sh check reach|stop|obstacle X Y YAW   # measured runs (nav_check.py): it arms the service for the run, disarms at the end
#   bash scripts/run_nav.sh stop
# The base moves only while the service is ARMED: arm it yourself (POST /arm on the service port); the bridge never does.
#
# What it does, in order: (1) python -m aiworker_robot.slam_env gives the isolated environment (domain 40 + the profile's slot = 41, loopback only,
# no Zenoh) or the run stops; (2) it checks the Nav2 packages and that the sim publishes /scan, /odom and /tf and that nobody else drives
# /cmd_vel; (3) `ros2 launch sim/config/nav/navigation_launch.py` (map_server, AMCL, planner, MPPI controller, behaviors, bt_navigator; ROBOTIS's
# values with the speed caps of the base service; use_sim_time false); (4) the bridge. Both are stopped by `stop`.
# Settings: SCENE_PORT or BASE_URL (the sim's motion service: never 22020, never 21020), NAV_MAP (the saved map .yaml, default sim/maps/mapping_room.yaml),
#   INITIAL_POSE ("x y yaw", AMCL's start pose; default 0 0 0 = where the sim robot starts), ROBOT_BODY_DIR, AIWORKER_REPO (container paths),
#   VENV_ROOT (/venv), RUN_OUT / SIM_OUT (pid files, logs, the bridge's counts), ROS_DISTRO (jazzy).
SIM=${SIM_ROOT:-$(cd "$(dirname "$0")/.." && pwd)}      # the sim/ folder of the checkout that runs
VENV_ROOT=${VENV_ROOT:-/venv}
ROS_DISTRO=${ROS_DISTRO:-jazzy}
OUT=${RUN_OUT:-${SIM_OUT:-$SIM/out}}; mkdir -p "$OUT"
MAP=${NAV_MAP:-$SIM/maps/mapping_room.yaml}
PARAMS=${NAV_PARAMS:-$SIM/config/nav/navigation_mppi.yaml}
LAUNCH=$SIM/config/nav/navigation_launch.py
INITIAL_POSE=${INITIAL_POSE:-0 0 0}                    # AMCL start pose "x y yaw": where the sim robot starts
BASE_URL=${BASE_URL:-${SCENE_PORT:+http://127.0.0.1:$SCENE_PORT}}
NAV_PID=$OUT/nav2.pid
BRIDGE_PID=$OUT/nav_bridge.pid
NAV_LOG=$OUT/nav2.log
BRIDGE_LOG=$OUT/nav_bridge.log
BRIDGE_STATS=$OUT/nav_bridge.json
export ROBOT_BODY_DIR=${ROBOT_BODY_DIR:-${AIWORKER_CODE:-/workdir}/robot_body}
AIWORKER_REPO=${AIWORKER_REPO:-$(dirname "$SIM")}
API_PY=$VENV_ROOT/aiworker_venv/bin/python               # rclpy comes from the sourced release, PyYAML for the profile from here
WAIT_S=${WAIT_S:-120}
STOP_TRIES=${STOP_TRIES:-30}                             # half seconds a process has to end after SIGTERM
LIFECYCLE_NODES="map_server amcl controller_server smoother_server planner_server behavior_server bt_navigator"

die() { echo "$*" >&2; exit 1; }

# the shared pid-file helpers of robot_body (alive, stop_one, forget, pid_space, start_stamp, source_ros)
SIM_PROC=${SIM_PROC_SH:-$ROBOT_BODY_DIR/mk/sh/sim_proc.sh}
[ -f "$SIM_PROC" ] || die "robot_body's mk/sh/sim_proc.sh not found ($SIM_PROC): set ROBOT_BODY_DIR=<folder that holds the package robot_body>"
# shellcheck disable=SC1090
. "$SIM_PROC"

# the sim's own ROS environment, or no run (the same two looks as run_slam.sh: the python module, then bash again)
isolate() {
    local lines
    cd "$AIWORKER_REPO" || die "no code folder $AIWORKER_REPO"   # python -m reads the repo's own package first
    lines=$(PYTHONPATH="$AIWORKER_REPO:$ROBOT_BODY_DIR" PYTHONDONTWRITEBYTECODE=1 "$API_PY" -m aiworker_robot.slam_env) \
        || die "the sim's isolated ROS environment could not be made: no navigation run (see the line above)"
    eval "$lines"
    source_ros                                           # after the isolation: the release's setup.bash does not touch the domain
    [ -n "${ROS_DOMAIN_ID:-}" ] && [ "$ROS_DOMAIN_ID" != 30 ] || die "ROS_DOMAIN_ID is '${ROS_DOMAIN_ID:-}': not the sim's own domain"
    [ "${ROS_LOCALHOST_ONLY:-}" = 1 ] || die "ROS_LOCALHOST_ONLY is not 1: the run would leave this machine"
    [ -z "$(compgen -e | grep -E '^(ZENOH_|RMW_ZENOH)')" ] || die "a Zenoh variable is set: the run could reach the real robot"
    case "${RMW_IMPLEMENTATION:-}" in *zenoh*) die "RMW_IMPLEMENTATION is a Zenoh RMW: not the sim's middleware" ;; esac
    return 0
}

# the service address: the sim's own, never the real robot's ports
check_base_url() {
    [ -n "$BASE_URL" ] || die "no motion service address: set SCENE_PORT=<the sim's service port> or BASE_URL=http://127.0.0.1:<port>"
    case "$BASE_URL" in
        http://127.0.0.1:*|http://localhost:*) ;;
        *) die "BASE_URL $BASE_URL is not a loopback address: only the sim on this machine is driven" ;;
    esac
    case "${BASE_URL##*:}" in 21020|22020|21020/*|22020/*) die "port ${BASE_URL##*:} is the real robot's service: this is for the sim only" ;; esac
    return 0
}

# the number after "Publisher count:" of `ros2 topic info` (0 for a topic nobody has made); `publishers_of TOPIC wait` asks again up to 5 times
publishers_of() {
    local count tries
    for tries in 1 2 3 4 5; do
        count=$(ros2 topic info "$1" --no-daemon 2>/dev/null | sed -n 's/^Publisher count: //p' | head -n 1)
        [ "${count:-0}" -ge 1 ] || [ -z "${2:-}" ] && break
        sleep 1
    done
    echo "${count:-0}"
}
# `ros2 lifecycle get` has no timeout of its own: a node whose reply is lost (seen in NV2, 8 minutes) would hang this script, so it gets 10 s
lifecycle_state() { timeout 10 ros2 lifecycle get "/$1" 2>/dev/null | head -n 1; }
# the node's published topics, asked again until the list is there (discovery); empty after 5 tries
node_publishes() {
    local info tries
    for tries in 1 2 3 4 5; do
        info=$(ros2 node info "/$1" --no-daemon 2>/dev/null | sed -n '/Publishers:/,/Service Servers:/p')
        [ -n "$info" ] && { echo "$info"; return 0; }
        sleep 1
    done
    return 1
}

all_active() {
    local node
    for node in $LIFECYCLE_NODES; do
        case "$(lifecycle_state "$node")" in active*) ;; *) return 1 ;; esac
    done
    return 0
}

start() {
    alive "$NAV_PID" && { echo "Nav2 already running (pid $(cat "$NAV_PID"))"; return 0; }
    [ -f "$PARAMS" ] && [ -f "$LAUNCH" ] || die "no parameter file $PARAMS or launch file $LAUNCH"
    [ -f "$MAP" ] || die "no saved map $MAP (run_slam.sh save NAME, then copy the pair to sim/maps)"
    check_base_url
    isolate
    local package
    for package in nav2_amcl nav2_planner nav2_controller nav2_bt_navigator nav2_behaviors nav2_mppi_controller nav2_smac_planner nav2_map_server nav2_lifecycle_manager; do
        ros2 pkg prefix "$package" >/dev/null 2>&1 \
            || die "$package is not installed in this container: sudo apt-get install ros-$ROS_DISTRO-${package//_/-} (sim/docker/ros/$ROS_DISTRO.apt lists them all)"
    done
    for topic in /scan /odom /tf; do
        [ "$(publishers_of "$topic" wait)" -ge 1 ] || die "nobody publishes $topic on domain $ROS_DOMAIN_ID: start the sim first (run_scene.sh, ROBOT=ffw_sg2, ROS on)"
    done
    # a sim that was stopped a moment ago can stay in the graph for a few seconds: look again (up to 10 s) before saying two sims run
    local tries
    for tries in $(seq 10); do
        [ "$(publishers_of /scan)" -eq 1 ] && break
        [ "$tries" -lt 10 ] || die "more than one publisher of /scan on domain $ROS_DOMAIN_ID: another sim is running, two bases would fight"
        sleep 1
    done
    [ "$(publishers_of /cmd_vel)" -eq 0 ] || die "somebody publishes /cmd_vel on domain $ROS_DOMAIN_ID: the base service must be the only writer"
    "$API_PY" -c 'import rclpy, nav2_msgs.action' || die "the python of $API_PY cannot import rclpy / nav2_msgs: is ROS sourced ($ROS_DISTRO)?"
    # use_sim_time false in the launch file; the map and the start pose come from here
    nohup setsid ros2 launch "$LAUNCH" map:="$MAP" params_file:="$PARAMS" initial_pose:="$INITIAL_POSE" > "$NAV_LOG" 2>&1 &
    echo $! > "$NAV_PID"
    pid_space > "$NAV_PID.space"
    start_stamp $! > "$NAV_PID.start"
    local _
    for _ in $(seq "$WAIT_S"); do
        all_active && break
        alive "$NAV_PID" || break
        sleep 1
    done
    if ! all_active; then
        echo "Nav2 did not become active:" >&2
        for _ in $LIFECYCLE_NODES; do echo "  $_: $(lifecycle_state "$_")" >&2; done
        tail -20 "$NAV_LOG" >&2
        stop_nav
        return 1
    fi
    echo "Nav2 active on domain $ROS_DOMAIN_ID (pid $(cat "$NAV_PID"), log $NAV_LOG), map $MAP, start pose '$INITIAL_POSE'"
    start_bridge
}

start_bridge() {
    alive "$BRIDGE_PID" && { echo "bridge already running (pid $(cat "$BRIDGE_PID"))"; return 0; }
    PYTHONPATH="$AIWORKER_REPO:$ROBOT_BODY_DIR${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1 \
        nohup setsid "$API_PY" -m aiworker_robot.nav.cmd_bridge --url "$BASE_URL" --stats "$BRIDGE_STATS" > "$BRIDGE_LOG" 2>&1 &
    echo $! > "$BRIDGE_PID"
    pid_space > "$BRIDGE_PID.space"
    start_stamp $! > "$BRIDGE_PID.start"
    sleep 3
    alive "$BRIDGE_PID" || { echo "the bridge ended at once:" >&2; cat "$BRIDGE_LOG" >&2; return 1; }
    echo "bridge running (pid $(cat "$BRIDGE_PID"), $BASE_URL, log $BRIDGE_LOG): /nav_cmd_vel -> POST /base/move"
}

# `ros2 launch` runs in its own process group (setsid): SIGINT to the group is Ctrl-C for the launch file AND its nodes
stop_group() {
    local pidfile=$1 name=$2 pid
    alive "$pidfile" || { echo "$name not running"; return 0; }
    pid=$(cat "$pidfile")
    kill -INT -- "-$pid" 2>/dev/null
    stop_one "$pidfile" "$name"
    kill -KILL -- "-$pid" 2>/dev/null                   # whatever of the group is left
    return 0
}

stop_nav() {
    stop_group "$NAV_PID" nav2
    local _
    for _ in $(seq 20); do                               # the nodes need a few seconds to leave after their launch file did
        pgrep -f 'nav2_(controller|planner|bt_navigator|amcl)/' >/dev/null || return 0
        sleep 0.5
    done
    echo "warning: a Nav2 node is still running" >&2
    return 0
}

stop() {
    stop_group "$BRIDGE_PID" bridge                      # first: with the bridge gone nothing can drive the base from Nav2's last command
    stop_nav
}

status() {
    local node published
    alive "$NAV_PID" || { echo "Nav2 not running"; return 1; }
    isolate
    echo "Nav2 pid $(cat "$NAV_PID"), domain $ROS_DOMAIN_ID"
    for node in $LIFECYCLE_NODES; do echo "  $node: $(lifecycle_state "$node")"; done
    alive "$BRIDGE_PID" && echo "bridge pid $(cat "$BRIDGE_PID"): $(cat "$BRIDGE_STATS" 2>/dev/null || echo 'no counts yet')" || echo "bridge NOT running"
    echo "/cmd_vel publishers: $(publishers_of /cmd_vel)   /nav_cmd_vel publishers: $(publishers_of /nav_cmd_vel wait)   /scan publishers: $(publishers_of /scan)"
    for node in $LIFECYCLE_NODES; do
        published=$(node_publishes "$node") || { echo "cannot read the publishers of $node (not discovered): the one-writer check did not run"; return 1; }
        if echo "$published" | grep -Eq '^[[:space:]]*/cmd_vel:'; then echo "WARNING: $node publishes /cmd_vel"; return 1; fi
    done
    [ "$(publishers_of /cmd_vel)" -eq 0 ] || { echo "WARNING: somebody publishes /cmd_vel"; return 1; }
    echo "one writer: no Nav2 node publishes /cmd_vel (they publish /nav_cmd_vel; the base service moves the base)"
}

goal() {
    [ "$#" -ge 3 ] || die "usage: run_nav.sh goal X Y YAW [--degrees] [--timeout S]"
    isolate
    PYTHONPATH="$AIWORKER_REPO:$ROBOT_BODY_DIR${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1 "$API_PY" -m aiworker_robot.nav.goal "$@"
}

# the measured runs: reach a goal, end a run with Stop / disarm, meet an obstacle (aiworker_robot/nav/nav_check.py); it arms the service for the run
check() {
    [ "$#" -ge 4 ] || die "usage: run_nav.sh check reach|stop|obstacle X Y YAW [--after S --how stop|disarm]"
    check_base_url
    isolate
    PYTHONPATH="$AIWORKER_REPO:$ROBOT_BODY_DIR${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1 \
        "$API_PY" -m aiworker_robot.nav.nav_check "$@" --url "$BASE_URL" --stats "$BRIDGE_STATS"
}

case "${1:-}" in
    start) start ;;
    stop) stop ;;
    status) status ;;
    goal) shift; goal "$@" ;;
    check) shift; check "$@" ;;
    *) die "usage: run_nav.sh start | stop | status | goal X Y YAW | check reach|stop|obstacle X Y YAW" ;;
esac
