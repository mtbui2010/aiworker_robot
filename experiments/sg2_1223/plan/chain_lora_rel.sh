#!/usr/bin/env bash
# Vision-tower LoRA rank 16 (lora.py) on top of the rel-real recipe (fp32 expert, relative joints, state hidden 50 %, 8000
# steps), seed 1001: rows lora-rel (all 78 episodes) and lora-rel-strip (table strip taken out). A 60-step smoke with scoring
# runs first. Resume, STOP file and GPU/RAM guard as usual; a busy GPU (another server) is waited for, not skipped.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_lora_rel.sh   log: plan/logs/chain_lora_rel.log, stop: sg2_1223/STOP
set -uo pipefail
export GPU_LIMIT_MIB=23200
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
eval "$(declare -f guarded | sed 's#train_plan\.py#train_lora_rel.py#')"
eval "$(declare -f evaluate | sed 's#\$HERE/eval_1223\.py#$PLAN/eval_lora_rel.py#')"
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_lora_rel.log"
exec >> "$LOGS/chain_lora_rel.log" 2>&1
exec 8>"$PLAN/.lora_rel.lock"
flock -n 8 || { say "another chain_lora_rel is running"; exit 1; }
exec 9>"$PLAN/.chain.lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_lora_rel ends"; exit 98; }
done

# run_one NAME all|strip STEPS OUT_JSON
run_one() {
    local name=$1 subset=$2 steps=$3 out=$4 ckpt
    ckpt=$PLAN/runs/$name/checkpoints/$(printf %06d "$steps")/pretrained_model
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        "$PY" "$PLAN/config_fp32rel.py" "$name" 1001 "$subset" "$steps" || return 1
        until wait_gpu; do
            [ -e "$HERE/STOP" ] && return 98
            say "$name still waits for the GPU ($(gpu_used) MiB in use)"
        done
        say "train $name start (seed 1001, $subset, $(free_gb) GB free)"
        FP32=1 REL=1 guarded "$name" "$PLAN/configs/$name.json" 5 || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    until wait_gpu; do
        [ -e "$HERE/STOP" ] && return 98
    done
    evaluate "$ckpt" "$out"
}

mkdir -p "$PLAN/smoke_eval"
if [ ! -e "$PLAN/smoke_eval/lora_rel.ok" ]; then
    name=smoke_lora_rel.$(date +%H%M%S)
    if run_one "$name" strip 60 "$PLAN/smoke_eval/smoke-lorarel__1001__$(date +%H%M%S).json"; then
        grep -a -h -o '^\[lora\].*\|^\[fp32.*\|^\[rel\].*' "$LOGS/$name.log" "$LOGS"/eval_smoke-lorarel__*.log | cut -c1-160 | sort -u
        echo "$name" > "$PLAN/smoke_eval/lora_rel.ok"
        say "lora-rel smoke ok"
    else
        say "chain_lora_rel done: smoke FAILED, no run started (see $LOGS/*$name*)"
        exit 1
    fi
fi

# run ROW NAME all|strip
run() {
    local row=$1 code=0
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
    run_one "$2" "$3" 8000 "$HERE/eval/${row}__1001__8000.json" || code=$?
    [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
    [ $code -ne 0 ] && { say "$row FAILED (exit $code), see $LOGS"; FAILED+=("$row"); }
    "$PY" "$HERE/make_results.py" > /dev/null
}

run lora-rel       smolvla_lora_rel_s1       all
run lora-rel-strip smolvla_lora_rel_strip_s1 strip

say "chain_lora_rel done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
