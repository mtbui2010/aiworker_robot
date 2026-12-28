#!/usr/bin/env bash
# Order of 2026-12-28, after phase-mix seed 1001: (1) the rel-real recipe (fp32, relative) with the state hidden 20 % instead
# of 50 %, seed 1001, rows rel20-real and rel20-strip; (2) one phase-mix run with the table strip held out, seed 1001. Its
# hiding rate follows from (1) by the rule in rel20_rule.py, fixed before the results: 0.2 (row phase-mix20-strip) if
# rel20-real beats rel-real on the old-day g49 by more than 1 cm and rel20-strip is not more than 1 cm worse than strip-rel
# on the strip g49; otherwise 0.5 (row phase-mix-strip). One training at a time; resume, STOP file and guard as usual.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_rel20.sh   log: plan/logs/chain_rel20.log, stop: sg2_1223/STOP
set -uo pipefail
export GPU_LIMIT_MIB=23200
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
# the guard and scoring of common.sh, once per training script; the hiding rate is the caller's HIDE
eval "$(declare -f guarded | sed -e 's#^guarded#guarded_rel#' -e 's#train_plan\.py#train_fp32rel.py#' \
    -e 's#STATE_DROP_P=0\.5#STATE_DROP_P=$HIDE#')"
eval "$(declare -f guarded | sed -e 's#^guarded#guarded_phase#' -e 's#train_plan\.py#train_phase.py#' \
    -e 's#STATE_DROP_P=0\.5#STATE_DROP_P=$HIDE#')"
eval "$(declare -f evaluate | sed -e 's#^evaluate#evaluate_rel#' -e 's#\$HERE/eval_1223\.py#$PLAN/eval_fp32rel.py#')"
eval "$(declare -f evaluate | sed -e 's#^evaluate#evaluate_phase#' -e 's#\$HERE/eval_1223\.py#$PLAN/eval_phase.py#')"
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_rel20.log"
exec >> "$LOGS/chain_rel20.log" 2>&1
exec 8>"$PLAN/.rel20.lock"
flock -n 8 || { say "another chain_rel20 is running"; exit 1; }
exec 9>"$PLAN/.chain.lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_rel20 ends"; exit 98; }
done

# run_one KIND NAME all|strip HIDE OUT_JSON : KIND = rel or phase, seed 1001, 8000 steps
run_one() {
    local kind=$1 name=$2 subset=$3 ckpt out=$5
    HIDE=$4
    ckpt=$PLAN/runs/$name/checkpoints/008000/pretrained_model
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        if [ "$kind" = phase ]; then
            PHASE_ALLOW=1 CUDA_VISIBLE_DEVICES= "$PY" "$PLAN/phase.py" prepare "$name" "$subset" || return 1
        fi
        "$PY" "$PLAN/config_fp32rel.py" "$name" 1001 "$subset" 8000 || return 1
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start (seed 1001, $subset, state hidden $HIDE, $(free_gb) GB free)"
        if [ "$kind" = phase ]; then
            PHASE_FILE=$PLAN/phase_data/$name.json guarded_phase "$name" "$PLAN/configs/$name.json" 5 || return $?
        else
            FP32=1 REL=1 guarded_rel "$name" "$PLAN/configs/$name.json" 5 || return $?
        fi
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    if [ "$kind" = phase ]; then
        [ -e "$ckpt/phase.json" ] || cp "$PLAN/phase_data/$name.json" "$ckpt/phase.json" || return 1
    fi
    "evaluate_$kind" "$ckpt" "$out"
}

# run ROW KIND NAME all|strip HIDE
run() {
    local row=$1 code=0
    shift
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
    run_one "$@" "$HERE/eval/${row}__1001__8000.json" || code=$?
    [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
    [ $code -ne 0 ] && { say "$row FAILED (exit $code), see $LOGS"; FAILED+=("$row"); }
    "$PY" "$HERE/make_results.py" > /dev/null
}

run rel20-real  rel smolvla_rel20_real_s1  all   0.2
run rel20-strip rel smolvla_rel20_strip_s1 strip 0.2

# carry and release asks of the two, as for the other pure models
jobs=()
for spec in rel20-real:smolvla_rel20_real_s1 rel20-strip:smolvla_rel20_strip_s1; do
    ckpt=$PLAN/runs/${spec#*:}/checkpoints/008000/pretrained_model
    has_weights "$ckpt" && jobs+=("${spec%:*}__1001=$ckpt")
done
if [ ${#jobs[@]} -gt 0 ] && wait_gpu; then
    timeout 1h "$PY" "$PLAN/extra_asks.py" "$PLAN/stitch" "${jobs[@]}" > "$LOGS/extra_asks_rel20.log" 2>&1 \
        || say "carry asks of rel20 FAILED, see $LOGS/extra_asks_rel20.log"
fi

if hide=$("$PY" "$PLAN/rel20_rule.py" 2> "$LOGS/rel20_rule.log"); then
    say "rule: $(cat "$LOGS/rel20_rule.log")"
    row=phase-mix-strip name=smolvla_phase_mix_strip_s1
    [ "$hide" = 0.2 ] && row=phase-mix20-strip name=smolvla_phase_mix20_strip_s1
    run "$row" phase "$name" strip "$hide"
else
    say "phase-mix strip NOT run: the rule has no scores, see $LOGS/rel20_rule.log"
    FAILED+=(phase-mix-strip)
fi

say "chain_rel20 done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
