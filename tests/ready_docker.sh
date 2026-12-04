#!/bin/bash
# A docker for the make tests: the container is running, has the right image and mounts this checkout
# (its parent folder: $FAKE_PARENT, else the folder next to it). Every other call is only printed.
REPO=$(cd "$(dirname "$0")/.." && pwd)
if [ "$1 $2" = "container inspect" ]; then
    name=${!#}
    case "$*" in
        *State.Status*) echo running ;;
        *Config.Image*) echo "aiworker:${name##*_}" ;;
        *'"/sim"'*) echo "$REPO/sim" ;;
        *'"/aiworker_parent"'*) echo "${FAKE_PARENT:-$(dirname "$REPO")}" ;;
    esac
    exit 0
fi
echo "$@"
