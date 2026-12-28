#!/usr/bin/env bash
# SmolVLA with a float32 expert on phase-mixed actions (plan/phase.py), state hidden 50 % after the conversion, 8000 steps:
# rows phase-mix (all 78 episodes) and phase-mix-strip (table strip taken out), seeds 1001/1002, one training at a time.
# A 60-step smoke with scoring runs first. Offline study: the saved processors alone do not give absolute joints.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_phase.sh   log: plan/logs/chain_phase.log, stop: sg2_1223/STOP
set -uo pipefail
export GPU_LIMIT_MIB=23200
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
eval "$(declare -f guarded | sed 's#train_plan\.py#train_phase.py#')"
eval "$(declare -f evaluate | sed 's#\$HERE/eval_1223\.py#$PLAN/eval_phase.py#')"
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_phase.log"
exec >> "$LOGS/chain_phase.log" 2>&1
exec 8>"$PLAN/.phase.lock"
flock -n 8 || { say "another chain_phase is running"; exit 1; }
exec 9>"$PLAN/.chain.lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_phase ends"; exit 98; }
done

# run_one NAME SEED all|strip STEPS OUT_JSON
run_one() {
    local name=$1 seed=$2 subset=$3 steps=$4 out=$5 ckpt
    ckpt=$PLAN/runs/$name/checkpoints/$(printf %06d "$steps")/pretrained_model
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        CUDA_VISIBLE_DEVICES= "$PY" "$PLAN/phase.py" prepare "$name" "$subset" || return 1
        "$PY" "$PLAN/config_fp32rel.py" "$name" "$seed" "$subset" "$steps" || return 1
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start (seed $seed, $subset, $(free_gb) GB free)"
        PHASE_FILE=$PLAN/phase_data/$name.json guarded "$name" "$PLAN/configs/$name.json" 5 || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    # the statistics and thresholds travel with the weights
    [ -e "$ckpt/phase.json" ] || cp "$PLAN/phase_data/$name.json" "$ckpt/phase.json" || return 1
    evaluate "$ckpt" "$out"
}

mkdir -p "$PLAN/smoke_eval"
if [ ! -e "$PLAN/smoke_eval/phase.ok" ]; then
    name=smoke_phase.$(date +%H%M%S)
    if run_one "$name" 1001 strip 60 "$PLAN/smoke_eval/smoke-phase__1001__$(date +%H%M%S).json"; then
        grep -a -h -o '^\[phase\].*\|^\[fp32.*' "$LOGS/$name.log" | cut -c1-200 | sort -u
        echo "$name" > "$PLAN/smoke_eval/phase.ok"
        say "phase smoke ok"
    else
        say "chain_phase done: smoke FAILED, no run started (see $LOGS/*$name*)"
        exit 1
    fi
fi

# run ROW NAME SEED SUBSET
run() {
    local row=$1 code=0
    shift
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
    run_one "$@" 8000 "$HERE/eval/${row}__$2__8000.json" || code=$?
    [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
    [ $code -ne 0 ] && { say "$1 FAILED (exit $code), see $LOGS"; FAILED+=("$1"); }
    "$PY" "$HERE/make_results.py" > /dev/null
}

run phase-mix       smolvla_phase_mix_s1       1001 all
run phase-mix-strip smolvla_phase_mix_strip_s1 1001 strip
run phase-mix       smolvla_phase_mix_s2       1002 all
run phase-mix-strip smolvla_phase_mix_strip_s2 1002 strip

say "chain_phase done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
