#!/usr/bin/env bash
# Run probe_cm.py (the ruler in centimetres) on checkpoints one after another under the 40G RAM limit; skips when the GPU is busy (> 14 GB used).
# usage: run_cm.sh "label run step" ...   -> analysis/out/cm_LABEL.json and .npz, logs/cm_LABEL.log     (env CM_DRAWS, CM_QUICK pass through)
set -u
FT=${FT_ROOT:-/opt/ft}
export HF_HOME=$FT/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
cd "$FT"
for spec in "$@"; do
    set -- $spec
    used=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)
    if [ "$used" -gt 14000 ]; then echo "cm $1 skipped: GPU used ${used} MiB (> 14000)"; continue; fi
    systemd-run --user --scope --quiet -p MemoryMax=40G -p MemorySwapMax=0 \
        timeout 60m "$FT/lerobot05/bin/python" "$FT/analysis/probe_cm.py" "runs/$2/checkpoints/$3/pretrained_model" "$FT/analysis/out/cm_$1" > "$FT/logs/cm_$1.log" 2>&1
    echo "cm $1 exit $?"
    grep -a -v "Warning\|warn\|torchcodec\|libav\|Traceback.*libtorch" "logs/cm_$1.log" | tail -14 | cut -c1-260
done
