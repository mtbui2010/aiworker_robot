#!/usr/bin/env bash
# Refusal probe, unquantised base: base with the old and new prompt, adapter with the new prompt.
set -euo pipefail

F=${FT_ROOT:-/opt/ft}
W=${WORK_ROOT:-/opt/workdir}/symbolic_robot_wt_ft-understand
M=$F/models/Qwen3-VL-8B-Instruct
export HF_HOME=$F/hf PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
PY=$F/env/bin/python
cd "$W"
mkdir -p "$F/runs/probe"

$PY -B data/trainset/finetune/refusal_probe.py build --out "$F/data/probe_old"
$PY -B data/trainset/finetune/refusal_probe.py build --out "$F/data/probe_new" --data "$F/data/rules2b"

predict() {  # predict DATA OUT [ADAPTER]
    $PY -B data/trainset/finetune/predict.py --model "$M" --data "$1" --part dev --out "$2" \
        --quant bf16 --min-free-gib 18 ${3:+--adapter "$3"}
}
predict "$F/data/probe_old" "$F/runs/probe/base_old.jsonl"
predict "$F/data/probe_new" "$F/runs/probe/base_new.jsonl"
predict "$F/data/probe_new" "$F/runs/probe/adapter.jsonl" "$F/runs/round1/adapter"

for name in base_old base_new adapter; do
    echo "== $name"
    $PY -B data/trainset/finetune/refusal_probe.py score --answers "$F/runs/probe/$name.jsonl"
done
