#!/usr/bin/env bash
# Train one sg2_v5 config, offline. usage: train.sh NAME   (log: ft/logs/NAME.log)
FT=${FT_ROOT:-/opt/ft}
export HF_HOME=$FT/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
exec "$FT/lerobot05/bin/lerobot-train" --config_path="$FT/sg2_v5/$1.json" > "$FT/logs/$1.log" 2>&1
