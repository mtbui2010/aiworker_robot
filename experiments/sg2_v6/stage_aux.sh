#!/usr/bin/env bash
# Like stage_statedrop.sh but the training script also has the auxiliary bottle-position task (train_aux.py).
# usage: stage_aux.sh NAME HOURS STEP [STEP...]     e.g. aux_smolvla_s1 2 002000 003000   (env: STATE_DROP_P default 0.5, AUX_BOTTLE_W default 0.1)
set -u
FT=${FT_ROOT:-/opt/ft}
NAME=${1:?run name}; HOURS=${2:?hours}; shift 2
export TRAIN_CMD="$FT/lerobot05/bin/python $FT/sg2_v6/train_aux.py" STATE_DROP_P="${STATE_DROP_P:-0.5}" AUX_BOTTLE_W="${AUX_BOTTLE_W:-0.1}"
export PYTHONPATH="$FT/sg2_v6${PYTHONPATH:+:$PYTHONPATH}"       # train_aux.py imports train_statedrop from this folder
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
