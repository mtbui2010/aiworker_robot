#!/usr/bin/env bash
# Train one config, offline. usage: train.sh NAME   (log: ft/logs/NAME.log)
FT=${FT_ROOT:-/opt/ft}
export HF_HOME=$FT/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
exec "$FT/lerobot05/bin/lerobot-train" --config_path="$FT/sg2_aug/$1.json" > "$FT/logs/$1.log" 2>&1
