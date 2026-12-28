#!/usr/bin/env bash
# Phase-mixed actions, the model announcing the representation of each chunk (plan/phase_self.py), fp32 expert, 8000 steps,
# seed 1001: rows phase-self (all 78 episodes) and phase-self-strip (table strip taken out). The state hiding rate is the one of
# rel20_rule.py. First a smoke: CPU round trip, then a short overfit of two episodes, scored and checked for learned flags.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_self.sh   log: plan/logs/chain_self.log, stop: sg2_1223/STOP
set -uo pipefail
export GPU_LIMIT_MIB=23200
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
eval "$(declare -f guarded | sed -e 's#train_plan\.py#train_self.py#' -e 's#STATE_DROP_P=0\.5#STATE_DROP_P=$HIDE#')"
eval "$(declare -f evaluate | sed 's#\$HERE/eval_1223\.py#$PLAN/eval_self.py#')"
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_self.log"
exec >> "$LOGS/chain_self.log" 2>&1
exec 8>"$PLAN/.self.lock"
flock -n 8 || { say "another chain_self is running"; exit 1; }
exec 9>"$PLAN/.chain.lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_self ends"; exit 98; }
done

if HIDE=$("$PY" "$PLAN/rel20_rule.py" 2> "$LOGS/rel20_rule.log"); then
    say "rule: $(cat "$LOGS/rel20_rule.log")"
else
    HIDE=0.5
    say "rule has no scores (see $LOGS/rel20_rule.log): state hidden 0.5"
fi

# prepare NAME all|strip STEPS : phases, statistics and run config
prepare() {
    CUDA_VISIBLE_DEVICES= "$PY" "$PLAN/phase.py" prepare "$1" "$2" || return 1
    "$PY" "$PLAN/config_fp32rel.py" "$1" "${SEED:-1001}" "$2" "$3"
}

# train_and_score NAME STEPS OUT_JSON : the config exists; a finished checkpoint is only scored
train_and_score() {
    local name=$1 steps=$2 out=$3 ckpt
    ckpt=$PLAN/runs/$name/checkpoints/$(printf %06d "$steps")/pretrained_model
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start (seed ${SEED:-1001},state hidden $HIDE, $(free_gb) GB free)"
        PHASE_FILE=$PLAN/phase_data/$name.json guarded "$name" "$PLAN/configs/$name.json" 5 || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    [ -e "$ckpt/phase.json" ] || cp "$PLAN/phase_data/$name.json" "$ckpt/phase.json" || return 1
    evaluate "$ckpt" "$out"
}

mkdir -p "$PLAN/smoke_eval"
if [ ! -e "$PLAN/smoke_eval/self.ok" ]; then
    name=smoke_self.$(date +%H%M%S)
    ckpt=$PLAN/runs/$name/checkpoints/000800/pretrained_model
    # two episodes, 800 steps, short warm-up: enough to learn the flags by heart
    if prepare "$name" all 800 \
        && CUDA_VISIBLE_DEVICES= "$PY" "$PLAN/check_self.py" data "$PLAN/phase_data/$name.json" > "$LOGS/check_$name.log" 2>&1 \
        && "$PY" -c "
import json
cfg = json.load(open('$PLAN/configs/$name.json'))
cfg['dataset']['episodes'] = json.load(open('$PLAN/strip_episodes.json'))['kept_train_episodes'][:2]
cfg['scheduler']['num_warmup_steps'] = 50
cfg['scheduler']['num_decay_steps'] = 800
json.dump(cfg, open('$PLAN/configs/$name.json', 'w'), indent=2)" \
        && train_and_score "$name" 800 "$PLAN/smoke_eval/smoke-self__1001__$(date +%H%M%S).json" \
        && "$PY" "$PLAN/check_self.py" overfit "$ckpt" > "$LOGS/overfit_$name.log" 2>&1; then
        grep -a -h '^round trip\|^hidden' "$LOGS/check_$name.log" | cut -c1-200
        grep -a -h '^\[self\]' "$LOGS/$name.log" "$LOGS/overfit_$name.log"
        echo "$name" > "$PLAN/smoke_eval/self.ok"
        say "self smoke ok"
    else
        grep -a -h '^\[self\]\|Error' "$LOGS/overfit_$name.log" "$LOGS/check_$name.log" 2>/dev/null | tail -5
        say "chain_self done: smoke FAILED, no run started (see $LOGS/*$name*)"
        exit 1
    fi
fi

# run ROW NAME all|strip
run() {
    local row=$1 name=$2 subset=$3 code=0
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
    { [ -e "$PLAN/phase_data/$name.json" ] && [ -e "$PLAN/configs/$name.json" ]; } || prepare "$name" "$subset" 8000 || code=$?
    [ $code -eq 0 ] && { train_and_score "$name" 8000 "$HERE/eval/${row}__${SEED:-1001}__8000.json" || code=$?; }
    [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
    [ $code -ne 0 ] && { say "$row FAILED (exit $code), see $LOGS"; FAILED+=("$row"); }
    "$PY" "$HERE/make_results.py" > /dev/null
}

# SEEDS="1002 1003" repeats phase-self only; without it the two rows of seed 1001
if [ -n "${SEEDS:-}" ]; then
    for SEED in $SEEDS; do run phase-self "smolvla_phase_self_s$((SEED - 1000))" all; done
else
    run phase-self       smolvla_phase_self_s1       all
    run phase-self-strip smolvla_phase_self_strip_s1 strip
fi

say "chain_self done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
