#!/usr/bin/env bash
# Round 1 chosen on dev: adapter on holdout (nf4, as trained), then base and adapter with the unquantised base (bf16).
set -euo pipefail

F=${FT_ROOT:-/opt/ft}
W=${WORK_ROOT:-/opt/workdir}/symbolic_robot_wt_ft-understand
M=$F/models/Qwen3-VL-8B-Instruct
OLD=$W/data/trainset/understand
NEW=$F/data/rules2     # the folder the base nf4 files were made from (same questions as rules2b)
NEWB=$F/data/rules2b   # the folder the adapter's dev file was made from
A=$F/runs/round1/adapter
export HF_HOME=$F/hf PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
PY=$F/env/bin/python
cd "$W"
mkdir -p "$F/runs/bf16"

predict() {  # predict DATA PART OUT QUANT MIN_FREE_GIB [ADAPTER]
    $PY -B data/trainset/finetune/predict.py --model "$M" --data "$1" --part "$2" --out "$3" \
        --quant "$4" --min-free-gib "$5" ${6:+--adapter "$6"}
}

echo "== adapter nf4, holdout";    predict "$NEWB" holdout "$F/runs/round1/holdout_adapter.jsonl" nf4 9 "$A"
for part in dev holdout; do
    echo "== bf16 base old prompt, $part";  predict "$OLD"  $part "$F/runs/bf16/base_old_$part.jsonl" bf16 18
    echo "== bf16 base new prompt, $part";  predict "$NEWB" $part "$F/runs/bf16/base_rules2_$part.jsonl" bf16 18
    echo "== bf16 adapter, $part";          predict "$NEWB" $part "$F/runs/bf16/adapter_$part.jsonl" bf16 18 "$A"
done
echo "== done"
