#!/usr/bin/env bash
# Round 1, second start: the base answers are done; train, then the adapter's answers on dev.
set -euo pipefail

F=${FT_ROOT:-/opt/ft}
W=${WORK_ROOT:-/opt/workdir}/symbolic_robot_wt_ft-understand
M=$F/models/Qwen3-VL-8B-Instruct
NEW=$F/data/rules2b   # same questions as rules2, plus schema.json
RUN=$F/runs/round1
export HF_HOME=$F/hf PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
PY=$F/env/bin/python
cd "$W"

echo "== train round 1";  $PY -B data/trainset/finetune/train.py --model "$M" --data "$NEW" --out "$RUN"
echo "== adapter, dev";   $PY -B data/trainset/finetune/predict.py --model "$M" --adapter "$RUN/adapter" \
                              --data "$NEW" --part dev --out "$RUN/dev_adapter.jsonl"
echo "== done"
