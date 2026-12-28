#!/usr/bin/env bash
# Run probe_grasp.py on checkpoints one after another under the 40G RAM limit; skips when the GPU is busy (> 14 GB used).
# usage: run_grasp.sh "label run step [variant]" ...   -> analysis/out/grasp_LABEL.json, logs/grasp_LABEL.log; variant = coords|mask|both
set -u
FT=${FT_ROOT:-/opt/ft}
export HF_HOME=$FT/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
cd "$FT"
for spec in "$@"; do
    set -- $spec
    used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)
    if [ "$used" -gt 14000 ]; then echo "grasp $1 skipped: GPU used ${used} MiB (> 14000)"; continue; fi
    if [ -n "${4:-}" ]; then export PROBE_VARIANT=$4; else unset PROBE_VARIANT; fi
    systemd-run --user --scope --quiet -p MemoryMax=40G -p MemorySwapMax=0 \
        timeout 40m "$FT/lerobot05/bin/python" "$FT/analysis/probe_grasp.py" "runs/$2/checkpoints/$3/pretrained_model" "$FT/analysis/out/grasp_$1.json" > "$FT/logs/grasp_$1.log" 2>&1
    echo "grasp $1 exit $?"
    tail -2 "logs/grasp_$1.log" | cut -c1-330
done
