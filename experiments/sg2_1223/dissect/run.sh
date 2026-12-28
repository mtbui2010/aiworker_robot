#!/usr/bin/env bash
# Run one dissect script offline under a RAM limit.  usage: run.sh SCRIPT.py [args]
FT=${FT_ROOT:-/opt/ft}
export HF_HOME=$FT/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false PYTHONDONTWRITEBYTECODE=1
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
cd "$FT/sg2_1223/dissect" || exit 1
exec systemd-run --user --scope --quiet -p MemoryMax=10G -p MemorySwapMax=0 timeout 90m "$FT/lerobot05/bin/python" "$@"
