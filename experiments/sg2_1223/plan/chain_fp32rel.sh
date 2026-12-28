#!/usr/bin/env bash
# SmolVLA on real data (base recipe: vision/language frozen, state hidden 50 %, 8000 steps), one training at a time:
#   fp32-real    float32 action expert and projections, seeds 1001-1003
#   smolvla-1223 the unchanged bfloat16 recipe, seed 1003 (control)
#   rel-real     float32 + relative joint actions (grippers absolute), seeds 1001-1003
#   strip-abs / strip-rel  float32, trained without the table strip of plan/strip_episodes.json, seeds 1001/1002
# Final weights only. A GPU smoke of all options runs first. Resume, STOP file and GPU/RAM guard as usual.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_fp32rel.sh   log: plan/logs/chain_fp32rel.log, stop: sg2_1223/STOP
set -uo pipefail
export GPU_LIMIT_MIB=23200
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
eval "$(declare -f guarded | sed 's#train_plan\.py#train_fp32rel.py#')"
eval "$(declare -f evaluate | sed 's#\$HERE/eval_1223\.py#$PLAN/eval_fp32rel.py#')"
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_fp32rel.log"
exec >> "$LOGS/chain_fp32rel.log" 2>&1
exec 8>"$PLAN/.fp32rel.lock"
flock -n 8 || { say "another chain_fp32rel is running"; exit 1; }
exec 9>"$PLAN/.chain.lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_fp32rel ends"; exit 98; }
done
"$PY" "$PLAN/strip.py" || { say "chain_fp32rel done: FAILED, no strip episode list"; exit 1; }

# run_one NAME FP32 REL SEED all|strip STEPS OUT_JSON
run_one() {
    local name=$1 fp32=$2 rel=$3 seed=$4 subset=$5 steps=$6 out=$7 ckpt
    ckpt=$PLAN/runs/$name/checkpoints/$(printf %06d "$steps")/pretrained_model
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        "$PY" "$PLAN/config_fp32rel.py" "$name" "$seed" "$subset" "$steps" || return 1
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start (fp32 $fp32, relative $rel, seed $seed, $subset, $(free_gb) GB free)"
        FP32=$fp32 REL=$rel guarded "$name" "$PLAN/configs/$name.json" 5 || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    evaluate "$ckpt" "$out"
}

mkdir -p "$PLAN/smoke_eval"
if [ ! -e "$PLAN/smoke_eval/fp32rel.ok" ]; then
    name=smoke_fp32rel.$(date +%H%M%S)
    ckpt=$PLAN/runs/$name/checkpoints/000060/pretrained_model
    if run_one "$name" 1 1 1001 strip 60 "$PLAN/smoke_eval/$name.json" \
        && CUDA_VISIBLE_DEVICES= "$PY" "$PLAN/check_fp32rel.py" served "$ckpt" > "$LOGS/served_$name.log" 2>&1; then
        grep -a -h -o '^\[fp32.*\|^\[rel\].*' "$LOGS/$name.log" "$LOGS/eval_$name.log" | cut -c1-200 | sort -u
        grep -a '^served' "$LOGS/served_$name.log"
        echo "$name" > "$PLAN/smoke_eval/fp32rel.ok"
        say "fp32rel smoke ok"
    else
        say "chain_fp32rel done: smoke FAILED, no run started (see $LOGS/*$name*)"
        exit 1
    fi
fi

# run ROW NAME FP32 REL SEED SUBSET
run() {
    local row=$1 code=0
    shift
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
    run_one "$@" 8000 "$HERE/eval/${row}__$4__8000.json" || code=$?
    [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
    [ $code -ne 0 ] && { say "$1 FAILED (exit $code), see $LOGS"; FAILED+=("$1"); }
    "$PY" "$HERE/make_results.py" > /dev/null
}

#   row          run name                 fp32 rel seed set
run fp32-real    smolvla_fp32_real_s1     1 0 1001 all
run smolvla-1223 smolvla_1223_s3          0 0 1003 all
run rel-real     smolvla_rel_real_s1      1 1 1001 all
run fp32-real    smolvla_fp32_real_s2     1 0 1002 all
run rel-real     smolvla_rel_real_s2      1 1 1002 all
run fp32-real    smolvla_fp32_real_s3     1 0 1003 all
run rel-real     smolvla_rel_real_s3      1 1 1003 all
run strip-abs    smolvla_strip_abs_s1     1 0 1001 strip
run strip-rel    smolvla_strip_rel_s1     1 1 1001 strip
run strip-abs    smolvla_strip_abs_s2     1 0 1002 strip
run strip-rel    smolvla_strip_rel_s2     1 1 1002 strip

say "chain_fp32rel done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
