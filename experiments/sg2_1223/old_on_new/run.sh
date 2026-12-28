#!/bin/bash
# Run one eval on CPU only, low priority, memory capped, so the training run is not disturbed.
# usage: run.sh NAME RUN STEP PROMPT DRAWS ASKS THREADS
set -euo pipefail
FT=${FT_ROOT:-/opt/ft}
HERE=$FT/sg2_1223/old_on_new
export CUDA_VISIBLE_DEVICES="" HF_HOME=$FT/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=$7 OMP_WAIT_POLICY=PASSIVE
name=$1
exec systemd-run --user --scope --quiet -p MemoryMax=16G -p MemorySwapMax=0 nice -n 15 ionice -c 3 \
    "$FT/lerobot05/bin/python" "$HERE/eval_old.py" "$name" "$FT/runs/$2/checkpoints/$3/pretrained_model" "$4" "$5" "$6" "$7" \
    > "$HERE/$name.log" 2>&1
