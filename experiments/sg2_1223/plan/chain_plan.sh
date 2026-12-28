#!/usr/bin/env bash
# Co-training experiments E0..E4 (one change each against E0), seeds 1001/1002, 8000 steps, scored on the old and new real
# held-out; rows are added to ../results.md. Finished runs and evaluations are skipped, so the same command resumes.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_plan.sh     log: plan/logs/chain_plan.log, stop: create sg2_1223/STOP
#   ALIGN_WEIGHT=... overrides the E4 loss weight
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
cd "$FT"
ALIGN_WEIGHT=${ALIGN_WEIGHT:-0.2}
FAILED=()

exec 9>"$PLAN/.chain.lock"
flock -n 9 || { echo "another chain_plan is running"; exit 1; }
[ -e "$HERE/STOP" ] && { echo "STOP file present: $HERE/STOP"; exit 98; }
# every experiment needs room2: fail now, on the terminal, when it is not ready
"$PY" -c "import sys; sys.path.insert(0, '$PLAN'); import build_plan as B; B.check_ready(B.ROOM2[1], B.SIM_EPISODES)" || exit $?
echo "log: $LOGS/chain_plan.log"
exec >> "$LOGS/chain_plan.log" 2>&1

# build_set room2|pos : sets SET_ROOT and SET_SHARE (natural real share)
build_set() {
    local out
    out=$("$PY" "$PLAN/build_plan.py" set "$1") || return $?
    say "$(echo "$out" | grep '^set ')"
    SET_ROOT=$PLAN/data/sg2_cotrain_$1
    SET_SHARE=$(echo "$out" | tail -1)
}

# run_one TAG SEED_INDEX : train (unless the weights exist) and evaluate; PLAN_* variables come from the caller
run_one() {
    local tag=$1 s=$2 name=smolvla_$1_s$2 ckpt code
    ckpt=$PLAN/runs/$name/checkpoints/008000/pretrained_model
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        "$PY" "$PLAN/build_plan.py" config "$name" "$s" "$SET_ROOT" || return 1
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start (share ${PLAN_REAL_SHARE:-natural}, suffix '${PLAN_DOMAIN_SUFFIX:-}', align ${PLAN_ALIGN_WEIGHT:-off})"
        guarded "$name" "$PLAN/configs/$name.json" 4 || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    evaluate "$ckpt" "$HERE/eval/smolvla-${tag//_/-}__$((1000 + s))__8000.json" || return 1
    "$PY" "$HERE/make_results.py" > /dev/null
}

# experiment TAG : both seeds; a failure is recorded and the chain goes on, the STOP file ends it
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
build_set room2 || { say "cannot build real + room2: nothing to run"; exit 1; }
BASE_ROOT=$SET_ROOT BASE_SHARE=$SET_SHARE
say "chain_plan start, natural real share $BASE_SHARE"

experiment e0_base
PLAN_REAL_SHARE=0.5 experiment e1_real50
PLAN_REAL_SHARE=0.8 experiment e1_real80
# E2 keeps the real share of E0, so that only the sim positions differ
code=0; build_set pos || code=$?
case $code in
    0) PLAN_REAL_SHARE=$BASE_SHARE experiment e2_pos ;;
    3) say "E2 SKIPPED: second sim set (data_pos_1224/lerobot/sg2_sim_bin_pos) is not there or not finished" ;;
    *) say "E2 FAILED: cannot build real + room2 + pos (exit $code)"; FAILED+=(e2_pos) ;;
esac
SET_ROOT=$BASE_ROOT
PLAN_DOMAIN_SUFFIX=' in simulation' experiment e3_label
PLAN_ALIGN_WEIGHT=$ALIGN_WEIGHT experiment e4_mmd

say "chain_plan done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
