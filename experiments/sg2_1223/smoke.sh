#!/usr/bin/env bash
# Short check of both paths: 20 training steps of SmolVLA and of ACT (saved in SMOKE_DIR), their evaluation, the results table,
# and the evaluation script against the earlier probe results on the untrimmed v5 set. Stops at the first failure.
# usage: bash smoke.sh SMOKE_DIR
set -euo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/lib.sh
LOGS=${1:?smoke dir}/logs
OUT=$1
mkdir -p "$LOGS" "$OUT/eval" "$OUT/check"
cd "$FT"
"$PY" "$HERE/make_configs.py" "$OUT/runs"
for model in smolvla act; do
    drop=0; [ $model = smolvla ] && drop=0.5
    name=smoke_${model}_1223
    [ -e "$OUT/runs/$name" ] || { wait_gpu; guarded "$name" 0.5 $drop 20; }
    evaluate "$OUT/runs/$name/checkpoints/000020/pretrained_model" "$OUT/eval/${model}-smoke__1000__20.json"
done
GPU_FREE_MAX=3500
name=smoke_pi05_1223
[ -e "$OUT/runs/$name" ] || { wait_gpu; guarded "$name" 0.5 0.5 20; }
evaluate "$OUT/runs/$name/checkpoints/000020/pretrained_model" "$OUT/eval/pi05-smoke__1000__20.json"
evaluate "$FT/runs/sd_pi05lora/checkpoints/003000/pretrained_model" "$OUT/check/sd_pi05lora_3000.json" --v5-untrimmed
evaluate "$FT/runs/pi05_sg2_bin_v5_green/checkpoints/005000/pretrained_model" "$OUT/check/pi05_v5_5000.json" --v5-untrimmed
"$PY" "$HERE/make_results.py" "$OUT/eval" "$OUT/results.md"
evaluate "$FT/runs/sd_smolvla_s1/checkpoints/003000/pretrained_model" "$OUT/check/sd_smolvla_s1_3000.json" --v5-untrimmed
evaluate "$FT/runs/act_sg2_bin_v5/checkpoints/020000/pretrained_model" "$OUT/check/act_v5_20000.json" --v5-untrimmed
say "smoke done"
