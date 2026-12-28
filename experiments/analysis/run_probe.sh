#!/usr/bin/env bash
# Run probe_ckpt.py on one checkpoint under the same memory guard as the training runs (RAM limit 40G, GPU watch via the caller).
# usage: run_probe.sh LABEL CHECKPOINT_PRETRAINED_MODEL_DIR   -> analysis/out/ckpt_LABEL.json, logs/probe_LABEL.log
set -u
FT=${FT_ROOT:-/opt/ft}
export HF_HOME=$FT/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
systemd-run --user --scope --quiet -p MemoryMax=40G -p MemorySwapMax=0 \
    timeout 40m "$FT/lerobot05/bin/python" "$FT/analysis/probe_ckpt.py" "$2" "$FT/analysis/out/ckpt_$1.json" > "$FT/logs/probe_$1.log" 2>&1
echo "probe $1 exit $?"
