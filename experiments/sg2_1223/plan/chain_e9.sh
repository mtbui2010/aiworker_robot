#!/usr/bin/env bash
# E9 after chain_more, before chain_rb: phase-weighted sampling (train_e9.py). E9a = the real-only set and settings of
# smolvla_1223; E9b = the E5 set with the real share held at 0.10. Same seeds, steps, scoring, resume, STOP file and guard.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_e9.sh     log: plan/logs/chain_e9.log, stop: create sg2_1223/STOP
#   waits while chain_more runs; refuses if chain_more never reached its end (FORCE=1 runs anyway)
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
# the guard of common.sh, with the E9 wrapper in place of train_plan.py
eval "$(declare -f guarded | sed 's#train_plan\.py#train_e9.py#')"
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_e9.log"
exec >> "$LOGS/chain_e9.log" 2>&1

# the lock is shared with the other chains
exec 9>"$PLAN/.chain.lock"
say "chain_e9 waits for the chain lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_e9 ends"; exit 98; }
done
[ -e "$HERE/STOP" ] && { say "STOP file present: chain_e9 ends"; exit 98; }
last=$(grep -a -o 'chain_more \(waits\|done\)' "$LOGS/chain_more.log" 2>/dev/null | tail -1)
if [ "$last" != "chain_more done" ] && [ "${FORCE:-0}" != 1 ]; then
    say "NOT STARTED: chain_more has not finished (start or resume it first, or run with FORCE=1)"
    exit 1
fi

# phase_weights NAME SET_ROOT : sets PLAN_PHASE_WEIGHTS
phase_weights() {
    local out
    export PLAN_PHASE_WEIGHTS=$PLAN/data/phase_$1.npy
    [ -e "$2/meta/info.json" ] || { echo "NOT READY: set $2 does not exist"; return 1; }
    out=$("$PY" "$PLAN/build_phase.py" "$2" "$PLAN_PHASE_WEIGHTS") || return 1
    say "$(echo "$out" | grep '^phase weights')"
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
        say "train $name start (share ${PLAN_REAL_SHARE:-natural}, weights $(basename "$PLAN_PHASE_WEIGHTS"))"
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

SET_ROOT=$FT/data_1223/lerobot/sg2_1223_train
if phase_weights real "$SET_ROOT"; then
    experiment e9a_phase_real
else
    say "E9a FAILED: no phase weights"; FAILED+=(e9a_phase_real)
fi

SET_ROOT=$PLAN/data/sg2_cotrain_more
if phase_weights more "$SET_ROOT"; then
    PLAN_REAL_SHARE=0.10 experiment e9b_phase_sim10
else
    say "E9b FAILED: the E5 set or its phase weights are missing"; FAILED+=(e9b_phase_sim10)
fi

say "chain_e9 done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
