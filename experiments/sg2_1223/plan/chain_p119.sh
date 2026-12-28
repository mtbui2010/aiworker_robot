#!/usr/bin/env bash
# Absolute, relative and phase-self actions on 119 episodes (78 demos + 41 policy episodes, build_p119.py), each with the
# vision LoRA 16, fp32 expert, state hidden 50 %, 8000 steps; seed 1001 of all three first, then seed 1002. Rows p119-abs,
# p119-rel, p119-self. A 60-step smoke with scoring per kind runs first. Afterwards the older queue (chain_resume) goes on.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_p119.sh   log: plan/logs/chain_p119.log, stop: sg2_1223/STOP
set -uo pipefail
export GPU_LIMIT_MIB=23200
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
export TRAIN_ROOT=$FT/data_1223/lerobot/sg2_p119_train
export PHASE_TRAIN=$TRAIN_ROOT
# one guarded() per training script
eval "$(declare -f guarded | sed -e '1s#^guarded#guarded_joints#' -e 's#train_plan\.py#train_fp32rel.py#')"
eval "$(declare -f guarded | sed -e '1s#^guarded#guarded_self#' -e 's#train_plan\.py#train_self.py#')"
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_p119.log"
exec >> "$LOGS/chain_p119.log" 2>&1
exec 8>"$PLAN/.p119.lock"
flock -n 8 || { say "another chain_p119 is running"; exit 1; }
exec 9>"$PLAN/.chain.lock"
say "chain_p119 waits for the running chain to end"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_p119 ends"; exit 98; }
done

# run_one KIND(abs|rel|self) NAME SEED STEPS OUT_JSON ; a finished checkpoint is only scored
run_one() {
    local kind=$1 name=$2 seed=$3 steps=$4 out=$5 ckpt scorer=eval_lora_rel.py
    ckpt=$PLAN/runs/$name/checkpoints/$(printf %06d "$steps")/pretrained_model
    [ "$kind" = self ] && scorer=eval_self_lora.py
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        "$PY" "$PLAN/config_fp32rel.py" "$name" "$seed" all "$steps" || return 1
        if [ "$kind" = self ]; then
            CUDA_VISIBLE_DEVICES= "$PY" "$PLAN/phase.py" prepare "$name" all || return 1
        fi
        until wait_gpu; do
            [ -e "$HERE/STOP" ] && return 98
            say "$name still waits for the GPU ($(gpu_used) MiB in use)"
        done
        say "train $name start (seed $seed, $kind + vision LoRA, $(free_gb) GB free)"
        case $kind in
            abs) FP32=1 REL=0 LORA=1 guarded_joints "$name" "$PLAN/configs/$name.json" 5 || return $? ;;
            rel) FP32=1 REL=1 LORA=1 guarded_joints "$name" "$PLAN/configs/$name.json" 5 || return $? ;;
            self) LORA=1 PHASE_FILE=$PLAN/phase_data/$name.json guarded_self "$name" "$PLAN/configs/$name.json" 5 || return $? ;;
        esac
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    if [ "$kind" = self ]; then
        [ -e "$ckpt/phase.json" ] || cp "$PLAN/phase_data/$name.json" "$ckpt/phase.json" || return 1
    fi
    until wait_gpu; do
        [ -e "$HERE/STOP" ] && return 98
    done
    eval "$(declare -f evaluate | sed -e '1s#^evaluate#evaluate_p119#' -e "s#\$HERE/eval_1223\.py#$PLAN/$scorer#")"
    evaluate_p119 "$ckpt" "$out"
}

mkdir -p "$PLAN/smoke_eval"
for kind in abs rel self; do
    [ -e "$PLAN/smoke_eval/p119_$kind.ok" ] && continue
    name=smoke_p119_$kind.$(date +%H%M%S)
    code=0
    run_one "$kind" "$name" 1001 60 "$PLAN/smoke_eval/smoke-p119$kind"__1001__"$(date +%H%M%S)".json || code=$?
    [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
    if [ $code -eq 0 ] && grep -aq '\[lora\]' "$LOGS/$name.log"; then
        grep -a -h -o '^\[lora\].*\|^\[fp32.*\|^\[rel\].*\|^\[self\].*' "$LOGS/$name.log" | cut -c1-160 | sort -u
        echo "$name" > "$PLAN/smoke_eval/p119_$kind.ok"
        say "p119 $kind smoke ok"
    else
        say "p119 $kind smoke FAILED (exit $code), see $LOGS/*$name*"
        FAILED+=("smoke-$kind")
    fi
done

for seed in 1001 1002; do
    for kind in abs rel self; do
        [ -e "$PLAN/smoke_eval/p119_$kind.ok" ] || continue
        [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
        code=0
        run_one "$kind" "smolvla_p119_${kind}_s$((seed - 1000))" "$seed" 8000 "$HERE/eval/p119-${kind}__${seed}__8000.json" \
            || code=$?
        [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
        [ $code -ne 0 ] && { say "p119-$kind seed $seed FAILED (exit $code), see $LOGS"; FAILED+=("p119-$kind-$seed"); }
        "$PY" "$HERE/make_results.py" > /dev/null
    done
done
say "chain_p119 done: $HERE/results.md; failed: ${FAILED[*]:-none}"

# the older queue (lora-rel, more phase-self seeds, demo curve, sim only, pi0.5); finished runs are skipped
unset TRAIN_ROOT PHASE_TRAIN
export -n GPU_LIMIT_MIB
exec 9>&-
exec bash "$PLAN/chain_resume.sh" 8>&-
