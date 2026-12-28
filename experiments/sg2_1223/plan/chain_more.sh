#!/usr/bin/env bash
# E5/E6 after chain_plan: real + room2 + 800 extra sim episodes, real share 0.10 (E5) or E0's natural share (E6). Same seeds,
# steps, scoring, resume, STOP file and guard as chain_plan.sh; rows are added to ../results.md.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_more.sh     log: plan/logs/chain_more.log, stop: create sg2_1223/STOP
#   waits while chain_plan runs; refuses if chain_plan never reached its end (FORCE=1 runs anyway)
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_more.log"
exec >> "$LOGS/chain_more.log" 2>&1

# the lock is chain_plan's: waiting for it also keeps chain_plan from starting while this chain runs
exec 9>"$PLAN/.chain.lock"
say "chain_more waits for the chain lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_more ends"; exit 98; }
done
[ -e "$HERE/STOP" ] && { say "STOP file present: chain_more ends"; exit 98; }
last=$(grep -a -o 'chain_plan \(start\|done\)' "$LOGS/chain_plan.log" 2>/dev/null | tail -1)
if [ "$last" != "chain_plan done" ] && [ "${FORCE:-0}" != 1 ]; then
    say "NOT STARTED: chain_plan has not finished (start or resume it first, or run with FORCE=1)"
    exit 1
fi

# build_set SCRIPT ARGS... : sets SET_SHARE to the natural real share of the set it builds
build_set() {
    local out
    out=$("$PY" "$PLAN/$1" "${@:2}") || return $?
    say "$(echo "$out" | grep '^set ')"
    SET_SHARE=$(echo "$out" | tail -1)
}

# run_one TAG SEED_INDEX : as in chain_plan.sh
run_one() {
    local tag=$1 s=$2 name=smolvla_$1_s$2 ckpt
    ckpt=$PLAN/runs/$name/checkpoints/008000/pretrained_model
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        "$PY" "$PLAN/build_plan.py" config "$name" "$s" "$SET_ROOT" || return 1
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start (share $PLAN_REAL_SHARE)"
        guarded "$name" "$PLAN/configs/$name.json" 4 || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    evaluate "$ckpt" "$HERE/eval/smolvla-${tag//_/-}__$((1000 + s))__8000.json" || return 1
    "$PY" "$HERE/make_results.py" > /dev/null
}

experiment() {
    local s code
    for s in 1 2; do
        [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
        code=0; run_one "$1" "$s" || code=$?
        [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
        [ $code -ne 0 ] && { say "$1 seed $s FAILED (exit $code), see $LOGS"; FAILED+=("$1_s$s"); }
    done
}

export PLAN_REAL_EPISODES=78
unset PLAN_REAL_SHARE PLAN_DOMAIN_SUFFIX PLAN_ALIGN_WEIGHT PLAN_ALIGN_PROBE

build_set build_plan.py set room2 || { say "cannot read E0's natural share (real + room2)"; exit 1; }
BASE_SHARE=$SET_SHARE
code=0; build_set build_more.py || code=$?
[ $code -eq 3 ] && { say "NOT STARTED: the extra set data_more_1224/lerobot/sg2_sim_bin_more is not finished (needs 800 episodes); rerun this script when it is"; exit 3; }
[ $code -ne 0 ] && { say "FAILED: cannot build real + room2 + more (exit $code)"; exit 1; }
SET_ROOT=$PLAN/data/sg2_cotrain_more

PLAN_REAL_SHARE=0.10 experiment e5_more_real10
PLAN_REAL_SHARE=$BASE_SHARE experiment e6_more_realbase

say "chain_more done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
