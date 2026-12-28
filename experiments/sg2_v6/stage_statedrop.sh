#!/usr/bin/env bash
# One state-hiding stage: smoke + train (queue2.sh, guarded), then the offline probes of the chosen checkpoints.
# usage: stage_statedrop.py NAME HOURS STEP [STEP...]     e.g. sd_smolvla 2 002000 003000   (ft/STOP ends the training part)
set -u
FT=${FT_ROOT:-/opt/ft}
NAME=${1:?run name}; HOURS=${2:?hours}; shift 2
export TRAIN_CMD="$FT/lerobot05/bin/python $FT/sg2_v6/train_statedrop.py" STATE_DROP_P="${STATE_DROP_P:-0.5}"
bash "$FT/sg2_v6/queue2.sh" "smoke_${NAME}:${NAME}:${HOURS}"
unset TRAIN_CMD
for step in "$@"; do
    ckpt="$FT/runs/$NAME/checkpoints/$step/pretrained_model"
    [ -e "$ckpt" ] || { echo "$(date '+%F %T') probe $NAME $step: no checkpoint" | tee -a "$FT/logs/queue_status.log"; continue; }
    bash "$FT/analysis/run_probe.sh" "c_${NAME}_${step}" "$ckpt"
    bash "$FT/analysis/run_object.sh" "${NAME}_${step} $NAME $step"
    GRASP_AHEAD=49 bash "$FT/analysis/run_grasp.sh" "a49_${NAME}_${step} $NAME $step"
done
echo "$(date '+%F %T') stage $NAME done" | tee -a "$FT/logs/queue_status.log"
