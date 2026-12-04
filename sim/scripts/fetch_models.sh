#!/bin/bash
# Shallow-clone the robot model repo into sim/third_party (git-ignored) and record the commit in sim/assets.lock.
#   bash sim/scripts/fetch_models.sh            # clone if missing, print the commit
#   bash sim/scripts/fetch_models.sh --check    # only report whether the models are present
set -euo pipefail
SIM_DIR=$(cd "$(dirname "$0")/.." && pwd)                       # the sim/ folder
DEST=$SIM_DIR/third_party/robotis_mujoco_menagerie              # git-ignored download folder
URL=${MODELS_URL:-https://github.com/ROBOTIS-GIT/robotis_mujoco_menagerie}

if [ "${1:-}" = "--check" ]; then
    [ -d "$DEST" ] && { echo "present: $DEST"; exit 0; } || { echo "missing: $DEST"; exit 1; }
fi
if [ ! -d "$DEST/.git" ]; then
    echo "NOTICE: downloading the robot models: about 240 MB on disk, needs the network"
    mkdir -p "$SIM_DIR/third_party"
    git clone --depth 1 "$URL" "$DEST"                          # shallow: only the newest commit
fi
echo "commit: $(git -C "$DEST" rev-parse HEAD)"                 # copy this into sim/assets.lock
