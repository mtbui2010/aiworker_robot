#!/usr/bin/env bash
# Run probe_object.py on checkpoints, one after another, under the 40G RAM limit; refuses to start while the GPU is busy
# (a training run's guard stops training at 23.2 GB, so a probe must not push the total over 14 GB).
# usage: run_object.sh "label run step" ...      -> analysis/out/object_LABEL.json, logs/object_LABEL.log
set -u
FT=${FT_ROOT:-/opt/ft}
export HF_HOME=$FT/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
cd "$FT"
for spec in "$@"; do
    set -- $spec
    used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)
    if [ "$used" -gt 14000 ]; then echo "object $1 skipped: GPU used ${used} MiB (> 14000)"; continue; fi
    path="runs/$2/checkpoints/$3/pretrained_model"
    systemd-run --user --scope --quiet -p MemoryMax=40G -p MemorySwapMax=0 \
        timeout 40m "$FT/lerobot05/bin/python" "$FT/analysis/probe_object.py" "$path" "$FT/analysis/out/object_$1.json" > "$FT/logs/object_$1.log" 2>&1
    echo "object $1 exit $?"
    tail -1 "logs/object_$1.log" | cut -c1-330
done
