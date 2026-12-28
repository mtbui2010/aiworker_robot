#!/usr/bin/env bash
# SmolVLA on real data as smolvla_1223 (state hidden 50 %, 8000 steps), with the vision-to-language connector trainable too:
# seeds 1001/1002, row connector-real. A 60-step smoke with a verified scoring runs first. Resume, STOP file and guard as usual.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_connector.sh   log: plan/logs/chain_connector.log, stop: sg2_1223/STOP
set -uo pipefail
export GPU_LIMIT_MIB=23200
export GPU_FREE_MAX=11000      # may start beside the last minutes of one LoRA run
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
eval "$(declare -f guarded | sed 's#train_plan\.py#train_connector.py#')"
eval "$(declare -f evaluate | sed 's#\$HERE/eval_1223\.py#$PLAN/eval_connector.py#')"
REAL_SET=$FT/data_1223/lerobot/sg2_1223_train
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_connector.log"
exec >> "$LOGS/chain_connector.log" 2>&1
exec 8>"$PLAN/.connector.lock"
flock -n 8 || { say "another chain_connector is running"; exit 1; }
exec 9>"$PLAN/.chain.lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_connector ends"; exit 98; }
done

# run_one NAME SEED_INDEX STEPS OUT_JSON
run_one() {
    local name=$1 s=$2 steps=$3 out=$4 cfg ckpt
    cfg=$PLAN/configs/$name.json
    ckpt=$PLAN/runs/$name/checkpoints/$(printf %06d "$steps")/pretrained_model
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        "$PY" "$PLAN/build_plan.py" config "$name" "$s" "$REAL_SET" || return 1
        sed -i "s/\"steps\": 8000,/\"steps\": $steps,/" "$cfg"
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start ($(free_gb) GB free)"
        guarded "$name" "$cfg" 5 || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    evaluate "$ckpt" "$out"
}

mkdir -p "$PLAN/smoke_eval"
if [ ! -e "$PLAN/smoke_eval/connector.ok" ]; then
    name=smoke_connector.$(date +%H%M%S)
    if run_one "$name" 1 60 "$PLAN/smoke_eval/$name.json"; then
        grep -a -h -o '\[connector\].*' "$LOGS/$name.log" "$LOGS/eval_$name.log" | sort -u
        echo "$name" > "$PLAN/smoke_eval/connector.ok"
        say "connector smoke ok"
    else
        say "chain_connector done: smoke FAILED, no run started"
        exit 1
    fi
fi

for s in 1 2; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
    code=0; run_one "smolvla_connector_real_s$s" "$s" 8000 "$HERE/eval/connector-real__$((1000 + s))__8000.json" || code=$?
    [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
    [ $code -ne 0 ] && { say "connector-real seed $s FAILED (exit $code), see $LOGS"; FAILED+=("connector-real_s$s"); }
    "$PY" "$HERE/make_results.py" > /dev/null
done

say "chain_connector done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
