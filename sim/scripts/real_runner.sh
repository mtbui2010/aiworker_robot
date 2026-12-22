#!/bin/bash
# Which runner starts the REAL robot's servers: the container aiworker_<distro> (the lab PC) or this host (the robot PC).
# Prints ONE line, "<container|host|none> <reason>", and always exits 0; mk/real.mk reads it. It only looks: no start, no write.
#
# The facts, in this order (the first that holds wins):
#   1. container: $DOCKER answers "container inspect $SIM_CONTAINER" (the container exists, running or not). The lab PC.
#   2. host:      this host can run ROS 2: the file $ROS_SETUP exists, or ${PY:-python3} imports rclpy. The robot PC.
#   3. container: no ROS 2 here, but a docker command exists: the container branch says "not running" (as it always did).
#   4. none:      no container and no ROS 2 on this host.
# Settings (all existing variables of the Makefile): DOCKER (docker), SIM_CONTAINER (aiworker_jazzy), ROS_DISTRO (jazzy),
# ROS_SETUP (/opt/ros/$ROS_DISTRO/setup.bash), PY (python3).
DOCKER=${DOCKER:-docker}
CONTAINER=${SIM_CONTAINER:-aiworker_jazzy}
SETUP=${ROS_SETUP:-/opt/ros/${ROS_DISTRO:-jazzy}/setup.bash}
PYTHON_BIN=${PY:-python3}

# fact 1: the container exists ($DOCKER may hold a prefix such as "sudo docker", so it is not quoted)
if $DOCKER container inspect "$CONTAINER" >/dev/null 2>&1; then
    echo "container container $CONTAINER exists ($DOCKER answers)"
    exit 0
fi
# fact 2: ROS 2 is on this host
if [ -f "$SETUP" ]; then
    echo "host $SETUP exists and no container $CONTAINER"
    exit 0
fi
if "$PYTHON_BIN" -c 'import rclpy' >/dev/null 2>&1; then
    echo "host $PYTHON_BIN imports rclpy and no container $CONTAINER"
    exit 0
fi
# fact 3: docker is installed, so the container branch explains what is missing
if command -v "${DOCKER%% *}" >/dev/null 2>&1; then
    echo "container no ROS 2 on this host ($SETUP missing, no rclpy) and container $CONTAINER not found"
    exit 0
fi
echo "none no container $CONTAINER (no $DOCKER command), no $SETUP and $PYTHON_BIN cannot import rclpy"
