#!/usr/bin/env bash
# SmolVLA on real + 3D-room sim (two seeds, only step 8000 saved: the disk is nearly full) -> the same held-out evaluation.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/chain_room.sh     log: logs/chain_room.log, stop: create sg2_1223/STOP
set -euo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/lib.sh
exec >> "$LOGS/chain_room.log" 2>&1
cd "$FT"
trap 'code=$?; [ $code -ne 0 ] && say "chain_room FAILED (exit $code)"' EXIT

[ -e "$HERE/STOP" ] && { say "STOP file present"; exit 98; }
[ "$(free_gb)" -ge 10 ] || { say "not started: $(free_gb) GB free, needs 10"; exit 1; }
say "build the room co-training set"
"$PY" "$HERE/build_room.py"

for s in 1 2; do
    name=smolvla_room_s$s
    if ! has_weights "$HERE/runs/$name/checkpoints/008000/pretrained_model"; then
        [ -e "$HERE/runs/$name" ] && { say "$name: half-trained folder exists, move it away first"; exit 1; }
        [ "$(free_gb)" -ge 4 ] || { say "$name not started: $(free_gb) GB free"; exit 1; }
        wait_gpu || { say "$name not started: GPU busy or STOP"; exit 1; }
        say "train $name start ($(free_gb) GB free)"
        guarded "$name" 3 0.5 8000
    fi
    evaluate "$HERE/runs/$name/checkpoints/008000/pretrained_model" "$HERE/eval/smolvla-room__$((1000 + s))__8000.json"
    "$PY" "$HERE/make_results.py"
done
say "chain_room done: $HERE/results.md"
