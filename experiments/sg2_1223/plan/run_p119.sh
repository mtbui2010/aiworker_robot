#!/usr/bin/env bash
# Build the 119-episode set when it is not complete yet, then run chain_p119 (which goes on with the older queue).
# Meant to run as its own user service, so that it goes on when the session that started it is closed:
#   systemd-run --user --unit=chain-p119 bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/run_p119.sh
# stop: create ${FT_ROOT:-/opt/ft}/sg2_1223/STOP
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh

if [ ! -e "$FT/data_p119/mapping.json" ]; then
    say "p119: building the training set"
    CUDA_VISIBLE_DEVICES= "$PY" "$HERE/build_p119.py" > "$LOGS/build_p119.log" 2>&1 \
        || { say "p119: build FAILED, see $LOGS/build_p119.log"; exit 1; }
    say "p119: $(grep -a '^\[p119\]' "$LOGS/build_p119.log")"
fi
exec bash "$PLAN/chain_p119.sh"
