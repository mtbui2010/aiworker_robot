#!/usr/bin/env bash
# SmolVLA with LoRA on the vision tower, after chain_act_pi: real only (against smolvla-1223) and real + room2 at the natural
# share (against smolvla-e0-base), seeds 1001/1002, 8000 steps, rows lora-real and lora-sim. Resume, STOP and guard as usual.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_lora.sh     log: plan/logs/chain_lora.log, stop: create sg2_1223/STOP
#   waits until chain_act_pi has logged done, then for the chain lock (FORCE=1 skips the first wait)
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common_lora.sh
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_lora.log"
exec >> "$LOGS/chain_lora.log" 2>&1

say "chain_lora waits for chain_act_pi to log done"
until [ "${FORCE:-0}" = 1 ] || [ "$(grep -a -o 'chain_act_pi \(start\|done\)' "$LOGS/chain_act_pi.log" 2>/dev/null | tail -1)" = "chain_act_pi done" ]; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_lora ends"; exit 98; }
    sleep 60
done
exec 9>"$PLAN/.chain.lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_lora ends"; exit 98; }
done

# run_one ROW SEED_INDEX SET_ROOT
run_one() {
    local row=$1 s=$2 root=$3 name ckpt
    name=smolvla_${row//-/_}_s$s
    ckpt=$PLAN/runs/$name/checkpoints/008000/pretrained_model
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ -e "$root/meta/info.json" ] || { say "$name not started: set $root is missing"; return 1; }
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        "$PY" "$PLAN/build_plan.py" config "$name" "$s" "$root" || return 1
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start ($(free_gb) GB free)"
        guarded "$name" "$PLAN/configs/$name.json" 5 || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    evaluate "$ckpt" "$HERE/eval/${row}__$((1000 + s))__8000.json" || return 1
    "$PY" "$HERE/make_results.py" > /dev/null
}

experiment() {
    local s code
    for s in 1 2; do
        [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
        code=0; run_one "$1" "$s" "$2" || code=$?
        [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
        [ $code -ne 0 ] && { say "$1 seed $s FAILED (exit $code), see $LOGS"; FAILED+=("$1_s$s"); }
    done
}

experiment lora-real "$REAL_SET"
experiment lora-sim "$ROOM2_SET"

say "chain_lora done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
