#!/bin/bash
# The robot PC's own container for our servers (make run with runner=robot): made from the image the robot's container runs, so it
# needs no download or build. Host network (the Zenoh router is local), the workdir mounted at the same path, this user's ids.
# The robot's own container is only read (its image name), never changed. Usage: real_box.sh <workdir>
set -e
DOCKER=${DOCKER:-docker}
CONTAINER=${SIM_CONTAINER:-aiworker_jazzy}
ROBOT=${REAL_ROBOT_CONTAINER:-ai_worker}
WORKDIR=${1:?usage: real_box.sh <workdir>}

if $DOCKER container inspect "$CONTAINER" >/dev/null 2>&1; then
    # made before (for example the robot PC was rebooted): start it, a no-op when it runs
    $DOCKER start "$CONTAINER" >/dev/null
else
    IMAGE=$($DOCKER container inspect -f '{{.Config.Image}}' "$ROBOT")
    echo "making container $CONTAINER from $IMAGE (the image of $ROBOT), workdir $WORKDIR"
    $DOCKER run -d --name "$CONTAINER" --label aiworker.runner=robot --net host --restart no --user "$(id -u):$(id -g)" \
        -e HOME=/tmp -v "$WORKDIR:$WORKDIR" --entrypoint sleep "$IMAGE" infinity >/dev/null
fi
