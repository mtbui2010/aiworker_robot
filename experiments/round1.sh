#!/usr/bin/env bash
# Round 1: base answers (old and new prompt), train on the new prompt, adapter answers on dev.
set -euo pipefail

F=${FT_ROOT:-/opt/ft}
W=${WORK_ROOT:-/opt/workdir}/symbolic_robot_wt_ft-understand
M=$F/models/Qwen3-VL-8B-Instruct
OLD=$W/data/trainset/understand
NEW=$F/data/rules2
RUN=$F/runs/round1
export HF_HOME=$F/hf PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
PY=$F/env/bin/python
mkdir -p "$RUN" "$F/runs/base"
cd "$W"

predict() {  # predict DATA PART OUT [ADAPTER]
    $PY -B data/trainset/finetune/predict.py --model "$M" --data "$1" --part "$2" --out "$3" ${4:+--adapter "$4"}
}

echo "== base, new prompt";  predict "$NEW" dev     "$F/runs/base/rules2_dev.jsonl"
                             predict "$NEW" holdout "$F/runs/base/rules2_holdout.jsonl"
echo "== base, old prompt";  predict "$OLD" dev     "$F/runs/base/old_dev.jsonl"
                             predict "$OLD" holdout "$F/runs/base/old_holdout.jsonl"
echo "== train round 1";     $PY -B data/trainset/finetune/train.py --model "$M" --data "$NEW" --out "$RUN"
echo "== adapter, dev";      predict "$NEW" dev "$RUN/dev_adapter.jsonl" "$RUN/adapter"
echo "== done"
