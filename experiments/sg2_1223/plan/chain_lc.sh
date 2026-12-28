#!/usr/bin/env bash
# Learning curve over the number of real demos, after chain_lora: smolvla_1223 on 20, 40 and 60 of the 78 training episodes
# (nested, plan/lc_episodes.json), seeds 1001/1002, 8000 steps, same held-out, rows lc-20/40/60 (78 = smolvla-1223), plus the
# g49 error on the training episodes (plan/lc_train_g49/*.json). Resume, STOP file and guard as usual.
# Only the episode list changes; normalisation statistics stay those of the 78-episode set.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_lc.sh     log: plan/logs/chain_lc.log, stop: create sg2_1223/STOP
#   waits until chain_lora has logged done, then for the chain lock (FORCE=1 skips the first wait)
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
# the guard of common.sh, running the baseline's own training script
eval "$(declare -f guarded | sed 's#\$PLAN/train_plan\.py#$HERE/train_save_at.py#')"
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_lc.log"
exec >> "$LOGS/chain_lc.log" 2>&1

say "chain_lc waits for chain_lora to log done"
until [ "${FORCE:-0}" = 1 ] || [ "$(grep -a -o 'chain_lora \(waits\|done\)' "$LOGS/chain_lora.log" 2>/dev/null | tail -1)" = "chain_lora done" ]; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_lc ends"; exit 98; }
    sleep 60
done
exec 9>"$PLAN/.chain.lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_lc ends"; exit 98; }
done
"$PY" "$PLAN/build_lc.py" || { say "chain_lc FAILED: no episode lists"; exit 1; }
mkdir -p "$PLAN/lc_train_g49"

# train_error CHECKPOINT N_DEMOS NAME : a failure is reported and does not fail the run
train_error() {
    local out=$PLAN/lc_train_g49/$3.json
    [ -e "$out" ] && return 0
    has_weights "$1" || { say "no checkpoint $1"; return 0; }
    wait_gpu || return 0
    if timeout 20m "$PY" "$PLAN/eval_train_g49.py" "$1" "$2" "$out" > "$LOGS/eval_train_$3.log" 2>&1; then
        say "$3 $(grep -a '^train g49' "$LOGS/eval_train_$3.log")"
    else
        say "training-episode error failed for $3, see $LOGS/eval_train_$3.log"
    fi
}

# run_one N_DEMOS SEED_INDEX
run_one() {
    local n=$1 s=$2 name ckpt cfg
    name=smolvla_lc_${n}_s$s
    ckpt=$PLAN/runs/$name/checkpoints/008000/pretrained_model
    cfg=$PLAN/configs/$name.json
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        "$PY" "$PLAN/build_plan.py" config "$name" "$s" "$FT/data_1223/lerobot/sg2_1223_train" || return 1
        "$PY" -c "
import json
cfg = json.load(open('$cfg'))
cfg['dataset']['episodes'] = json.load(open('$PLAN/lc_episodes.json'))['subsets']['$n']
json.dump(cfg, open('$cfg', 'w'), indent=2)" || return 1
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start ($(free_gb) GB free)"
        guarded "$name" "$cfg" 4 || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    evaluate "$ckpt" "$HERE/eval/lc-${n}__$((1000 + s))__8000.json" || return 1
    "$PY" "$HERE/make_results.py" > /dev/null
    train_error "$ckpt" "$n" "$name"
}

for s in 1 2; do
    train_error "$HERE/runs/smolvla_1223_s$s/checkpoints/008000/pretrained_model" 78 smolvla_1223_s$s
done
for n in 20 40 60; do
    for s in 1 2; do
        [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
        code=0; run_one $n $s || code=$?
        [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
        [ $code -ne 0 ] && { say "lc-$n seed $s FAILED (exit $code), see $LOGS"; FAILED+=("lc${n}_s$s"); }
    done
done

say "chain_lc done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
