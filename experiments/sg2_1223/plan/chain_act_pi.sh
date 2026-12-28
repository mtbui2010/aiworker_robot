#!/usr/bin/env bash
# ACT and pi0.5 on the same data and held-out scoring; rows are added to ../results.md. Finished runs and evaluations are
# skipped, so the same command resumes; a failed run does not stop the later ones; only the final step is saved.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_act_pi.sh     log: plan/logs/chain_act_pi.log, stop: create sg2_1223/STOP
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common_ap.sh
cd "$FT"
FAILED=()

exec 9>"$PLAN/.chain.lock"
flock -n 9 || { echo "another chain is running"; exit 1; }
[ -e "$HERE/STOP" ] && { echo "STOP file present: $HERE/STOP"; exit 98; }
echo "log: $LOGS/chain_act_pi.log"
exec >> "$LOGS/chain_act_pi.log" 2>&1

# run_one ROW SEED MODEL SET_ROOT STEPS HOURS NEED_GB : PLAN_PHASE_WEIGHTS / PLAN_REAL_SHARE come from the caller
run_one() {
    local row=$1 seed=$2 model=$3 root=$4 steps=$5 hours=$6 need=$7 name ckpt code
    name=${row//-/_}_$seed
    ckpt=$PLAN/runs/$name/checkpoints/$(printf %06d "$steps")/pretrained_model
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge "$need" ] || { say "$name not started: $(free_gb) GB free, needs $need"; return 1; }
        "$PY" "$PLAN/build_act_pi.py" "$model" "$name" "$seed" "$root" || return 1
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start (share ${PLAN_REAL_SHARE:-natural}, weights ${PLAN_PHASE_WEIGHTS:-none}, $(free_gb) GB free)"
        SAVE_AT=$steps
        guarded "$name" "$PLAN/configs/$name.json" "$hours" || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    evaluate "$ckpt" "$HERE/eval/${row}__${seed}__${steps}.json" || return 1
    "$PY" "$HERE/make_results.py" > /dev/null
}

# run ROW SEED... : model settings are in $SETTINGS (model set steps hours need_gb)
run() {
    local row=$1 seed code
    shift
    for seed in "$@"; do
        [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
        code=0; run_one "$row" "$seed" $SETTINGS || code=$?
        [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
        [ $code -ne 0 ] && { say "$row seed $seed FAILED (exit $code), see $LOGS"; FAILED+=("$row:$seed"); }
    done
}

# weights of the real-only set, as E9a
phase_weights() {
    local out
    out=$("$PY" "$PLAN/build_phase.py" "$REAL_SET" "$PLAN/data/phase_real.npy") || return 1
    say "$(echo "$out" | grep '^phase weights')"
}

say "chain_act_pi start"
SETTINGS="act $REAL_SET 20000 4 10"
run act-1223 1002 1003
if phase_weights; then
    PLAN_PHASE_WEIGHTS=$PLAN/data/phase_real.npy run act-phase-real 1001 1002
else
    say "no phase weights: act-phase-real and pi05-phase-real skipped"; FAILED+=(phase-weights)
fi
if [ -e "$ROOM2_SET/meta/info.json" ]; then
    SETTINGS="act $ROOM2_SET 20000 4 10"
    PLAN_REAL_SHARE=0.29 run act-room2-real29 1001 1002
    PLAN_REAL_SHARE=0.80 run act-room2-real80 1001 1002
else
    say "NOT READY: $ROOM2_SET is missing, ACT co-training skipped"; FAILED+=(act-room2)
fi

# pi0.5 peaks far higher than the others: start only when the GPU is nearly free
GPU_FREE_MAX=3500
SETTINGS="pi05 $REAL_SET 5000 9 25"
run pi05-real 1001
[ -e "$PLAN/data/phase_real.npy" ] && PLAN_PHASE_WEIGHTS=$PLAN/data/phase_real.npy run pi05-phase-real 1001

say "chain_act_pi done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
