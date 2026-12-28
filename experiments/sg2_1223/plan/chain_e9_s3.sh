#!/usr/bin/env bash
# Third seed (1003) of E9a and E9b, after chain_rb. Same settings, scoring, resume, STOP file and guard as chain_e9.sh.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_e9_s3.sh     log: plan/logs/chain_e9_s3.log, stop: create sg2_1223/STOP
#   waits until chain_rb has logged done, then for the chain lock (FORCE=1 skips the first wait)
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
# the guard of common.sh, with the E9 wrapper in place of train_plan.py
eval "$(declare -f guarded | sed 's#train_plan\.py#train_e9.py#')"
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_e9_s3.log"
exec >> "$LOGS/chain_e9_s3.log" 2>&1

say "chain_e9_s3 waits for chain_rb to log done"
until [ "${FORCE:-0}" = 1 ] || [ "$(grep -a -o 'chain_rb \(waits\|done\)' "$LOGS/chain_rb.log" 2>/dev/null | tail -1)" = "chain_rb done" ]; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_e9_s3 ends"; exit 98; }
    sleep 60
done
# the lock is shared with the other chains
exec 9>"$PLAN/.chain.lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_e9_s3 ends"; exit 98; }
done

# phase_weights NAME SET_ROOT : sets PLAN_PHASE_WEIGHTS
phase_weights() {
    local out
    export PLAN_PHASE_WEIGHTS=$PLAN/data/phase_$1.npy
    [ -e "$2/meta/info.json" ] || { echo "NOT READY: set $2 does not exist"; return 1; }
    out=$("$PY" "$PLAN/build_phase.py" "$2" "$PLAN_PHASE_WEIGHTS") || return 1
    say "$(echo "$out" | grep '^phase weights')"
}

# run_one TAG : seed 1003; there is no real-only config of a third seed, so seed 1's is taken and its seed replaced
run_one() {
    local tag=$1 name=smolvla_$1_s3 ckpt cfg
    ckpt=$PLAN/runs/$name/checkpoints/008000/pretrained_model
    cfg=$PLAN/configs/$name.json
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        "$PY" "$PLAN/build_plan.py" config "$name" 1 "$SET_ROOT" || return 1
        sed -i 's/"seed": 1001,/"seed": 1003,/' "$cfg"
        grep -q '"seed": 1003,' "$cfg" || { say "$name: could not set seed 1003 in $cfg"; return 1; }
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start (seed 1003, share ${PLAN_REAL_SHARE:-natural}, weights $(basename "$PLAN_PHASE_WEIGHTS"))"
        guarded "$name" "$cfg" 4 || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    evaluate "$ckpt" "$HERE/eval/smolvla-${tag//_/-}__1003__8000.json" || return 1
    "$PY" "$HERE/make_results.py" > /dev/null
}

experiment() {
    local code=0
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
    run_one "$1" || code=$?
    [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
    [ $code -ne 0 ] && { say "$1 seed 3 FAILED (exit $code), see $LOGS"; FAILED+=("$1_s3"); }
}

export PLAN_REAL_EPISODES=78
unset PLAN_REAL_SHARE PLAN_DOMAIN_SUFFIX PLAN_ALIGN_WEIGHT PLAN_ALIGN_PROBE

SET_ROOT=$FT/data_1223/lerobot/sg2_1223_train
if phase_weights real "$SET_ROOT"; then
    experiment e9a_phase_real
else
    say "E9a FAILED: no phase weights"; FAILED+=(e9a_phase_real_s3)
fi

SET_ROOT=$PLAN/data/sg2_cotrain_more
if phase_weights more "$SET_ROOT"; then
    PLAN_REAL_SHARE=0.10 experiment e9b_phase_sim10
else
    say "E9b FAILED: the E5 set or its phase weights are missing"; FAILED+=(e9b_phase_sim10_s3)
fi

say "chain_e9_s3 done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
