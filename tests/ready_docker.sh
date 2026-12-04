#!/bin/bash
# A docker for the make tests: the container is running, has the right image and mounts this checkout
# (its parent folder: $FAKE_PARENT, else the folder next to it). Every other call is only printed.
# the container mounts the MAIN checkout writable, also when make runs in a worktree
REPO=$(dirname "$(git -C "$(dirname "$0")" rev-parse --path-format=absolute --git-common-dir)")
if [ "$1 $2" = "container inspect" ]; then
    name=${!#}
    case "$*" in
        *State.Status*) echo running ;;
        *Config.Image*) echo "aiworker:${name##*_}" ;;
        *'"/workdir/'*) echo "$REPO" ;;
        *'"/workdir"'*) echo "${FAKE_PARENT:-$(dirname "$REPO")}" ;;
    esac
    exit 0
fi
echo "$@"
