#!/bin/bash
# Fetch the robot model repo into sim/third_party (git-ignored) at the commit of sim/assets.lock (shallow).
# To move to another commit: write it into sim/assets.lock, then run this again.
#   bash sim/scripts/fetch_models.sh            # download if missing or at another commit, print the commit
#   bash sim/scripts/fetch_models.sh --check    # only report whether the models are present
set -euo pipefail
SIM_DIR=$(cd "$(dirname "$0")/.." && pwd)                       # the sim/ folder
DEST=$SIM_DIR/third_party/robotis_mujoco_menagerie              # git-ignored download folder
URL=${MODELS_URL:-https://github.com/ROBOTIS-GIT/robotis_mujoco_menagerie}

if [ "${1:-}" = "--check" ]; then
    [ -d "$DEST" ] && { echo "present: $DEST"; exit 0; } || { echo "missing: $DEST"; exit 1; }
fi
# the line of assets.lock is: name url commit license fetched
LOCK=$SIM_DIR/assets.lock
COMMIT=$(awk -v name="${DEST##*/}" '$1 == name { print $3 }' "$LOCK")
[[ $COMMIT =~ ^[0-9a-f]{40}$ ]] \
    || { echo "no locked commit for ${DEST##*/} in $LOCK: nothing downloaded" >&2; exit 1; }
if [ ! -d "$DEST/.git" ]; then
    echo "NOTICE: downloading the robot models: about 240 MB on disk, needs the network"
    git init -q "$DEST"
    git -C "$DEST" remote add origin "$URL"
fi
if [ "$(git -C "$DEST" rev-parse -q --verify HEAD || true)" != "$COMMIT" ]; then
    git -C "$DEST" fetch -q --depth 1 "$URL" "$COMMIT"          # shallow: only the locked commit
    git -C "$DEST" checkout -q --detach "$COMMIT"               # refuses to overwrite local edits
fi
echo "commit: $(git -C "$DEST" rev-parse HEAD)"
