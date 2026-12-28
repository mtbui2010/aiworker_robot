#!/usr/bin/env bash
# 60 steps of SmolVLA with vision LoRA, saved at the last step, then scored by eval_lora.py into plan/smoke_eval.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/smoke_lora.sh
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common_lora.sh
cd "$FT"
name=smoke_lora
out=$PLAN/runs/$name.$(date +%H%M%S)
cfg=$PLAN/configs/$name.json
"$PY" "$PLAN/build_plan.py" config "$name" 1 "$REAL_SET" || exit 1
"$PY" -c "
import json
cfg = json.load(open('$cfg'))
cfg.update(steps=60, log_freq=10, output_dir='$out')
json.dump(cfg, open('$cfg', 'w'), indent=2)"
wait_gpu || { say "smoke not started: GPU busy or STOP"; exit 1; }
# guarded() saves at SAVE_STEPS=8000 or the last step, so step 60 is saved
guarded "$name" "$cfg" 0.3 || exit $?
grep -a -o '\[lora\].*' "$LOGS/$name.log" | sort -u
grep -a -o 'step:[0-9]* .*mem_gb:[0-9.]*' "$LOGS/$name.log" | sed -n '1p;$p'
mkdir -p "$PLAN/smoke_eval"
start=$SECONDS
evaluate "$out/checkpoints/000060/pretrained_model" "$PLAN/smoke_eval/lora_$(basename "$out").json" || exit 1
echo "eval ok in $((SECONDS - start)) s"
grep -a -E '^\[lora\] eval|^old|^new' "$LOGS/eval_lora_$(basename "$out").log"
