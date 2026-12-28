#!/usr/bin/env bash
# Round 2: round 1 data plus refusal rows. Train, then the probe, dev and holdout with the unquantised base.
set -euo pipefail

F=${FT_ROOT:-/opt/ft}
W=${WORK_ROOT:-/opt/workdir}/symbolic_robot_wt_ft-understand
M=$F/models/Qwen3-VL-8B-Instruct
D=$F/data/round2
RUN=$F/runs/round2
export HF_HOME=$F/hf PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
PY=$F/env/bin/python
cd "$W"
mkdir -p "$RUN"

predict() {  # predict DATA PART OUT
    $PY -B data/trainset/finetune/predict.py --model "$M" --data "$1" --part "$2" --out "$3" \
        --quant bf16 --min-free-gib 18 --adapter "$RUN/adapter"
}

echo "== train round 2";  $PY -B data/trainset/finetune/train.py --model "$M" --data "$D" --out "$RUN"
echo "== probe";          predict "$F/data/probe_new" dev "$RUN/probe.jsonl"
$PY -B data/trainset/finetune/refusal_probe.py score --answers "$RUN/probe.jsonl"
echo "== dev";            predict "$D" dev "$RUN/dev_bf16.jsonl"
echo "== holdout";        predict "$D" holdout "$RUN/holdout_bf16.jsonl"
echo "== done"
