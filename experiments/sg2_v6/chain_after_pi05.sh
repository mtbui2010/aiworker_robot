#!/usr/bin/env bash
# After the pi0.5 hidden-state stage ends: (1) probe its checkpoints that the stage did not (the 5 h cap stops it near step 3700, so
# step 5000 does not exist), (2) the long SmolVLA run with early stopping, then the grasp-time probe of every 1000th checkpoint.
# usage: chain_after_pi05.sh STAGE_PID
set -u
FT=${FT_ROOT:-/opt/ft}
STATUS=$FT/logs/queue_status.log
say() { echo "$(date '+%F %T') $*" | tee -a "$STATUS"; }
while kill -0 "${1:?stage pid}" 2>/dev/null; do sleep 30; done
say "chain: pi0.5 stage ended, probing its later checkpoints"
for step in 003000 003500; do
    ckpt=$FT/runs/sd_pi05lora/checkpoints/$step/pretrained_model
    [ -e "$ckpt" ] || { say "no checkpoint sd_pi05lora $step"; continue; }
    bash "$FT/analysis/run_probe.sh" "c_sd_pi05lora_${step}" "$ckpt"
    bash "$FT/analysis/run_object.sh" "sd_pi05lora_${step} sd_pi05lora $step"
    GRASP_AHEAD=49 bash "$FT/analysis/run_grasp.sh" "a49_sd_pi05lora_${step} sd_pi05lora $step"
done
say "chain: long SmolVLA run with early stopping"
export TRAIN_CMD="$FT/lerobot05/bin/python $FT/sg2_v6/train_statedrop.py" STATE_DROP_P=0.5
"$FT/lerobot05/bin/python" "$FT/sg2_v6/early_stop.py" sd_smolvla_long 4 0.003 >> "$STATUS" 2>&1 &
WATCH=$!
bash "$FT/sg2_v6/queue2.sh" smoke_sd_smolvla_long:sd_smolvla_long:2
kill "$WATCH" 2>/dev/null
unset TRAIN_CMD
for ckpt in "$FT"/runs/sd_smolvla_long/checkpoints/*000; do
    step=$(basename "$ckpt")
    GRASP_AHEAD=49 bash "$FT/analysis/run_grasp.sh" "a49_sd_smolvla_long_${step} sd_smolvla_long $step"
done
say "chain: long SmolVLA done"
