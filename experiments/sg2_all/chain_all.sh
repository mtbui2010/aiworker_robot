#!/usr/bin/env bash
# Two seeds of SmolVLA with state hiding 50 % on the merged trimmed set sg2_bin_all, one after the other (configs: make_configs.py).
# Each run: run_guarded.sh (40G RAM scope, GPU guard 22000 MiB whole GPU, ft/STOP stops it), capped at HOURS (2.5 h), checkpoints
# only at 3000, 5000, 8000. Before each run the free disk must stay >= 15 GB after its checkpoints (about 4 GB), else the chain stops.
# A run that died (not guard, STOP or time cap) is resumed once from its last checkpoint.
# usage: chain_all.sh [RUN ...]      default: all_sd_smolvla_s1 all_sd_smolvla_s2; status lines: logs/queue_status.log
set -u
FT=${FT_ROOT:-/opt/ft}
G=$FT/sg2_all/run_guarded.sh
STATUS=$FT/logs/queue_status.log
HOURS=${HOURS:-2.5}
NEED_GB=4            # 3 checkpoints of about 1.26 GB each
MIN_LEFT_GB=15
export TRAIN_CMD="$FT/lerobot05/bin/python $FT/sg2_all/train_save_at.py" STATE_DROP_P=0.5 SAVE_STEPS=3000,5000,8000 GPU_LIMIT_MIB=22000

GPU_FREE_MAX=${GPU_FREE_MAX:-7000}     # start only while other jobs hold at most this (vlaserve about 2-3 GB; ollama can hold 15 GB)
WAIT_HOURS=${WAIT_HOURS:-6}

say() { echo "$(date '+%F %T') chain_all: $*" | tee -a "$STATUS"; }
free_gb() { df -BG --output=avail "$FT" | tail -1 | tr -dc 0-9; }
gpu_used() { nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1; }
# wait_gpu: wait until the GPU holds <= GPU_FREE_MAX MiB (nothing is stopped; other jobs unload on their own); 1 after WAIT_HOURS
wait_gpu() {
    local waited=0
    while [ "$(gpu_used)" -gt "$GPU_FREE_MAX" ]; do
        [ $waited -eq 0 ] && say "GPU holds $(gpu_used) MiB > ${GPU_FREE_MAX}, waiting (max ${WAIT_HOURS} h)"
        [ -e "$FT/STOP" ] && return 1
        [ $waited -ge $((WAIT_HOURS * 3600)) ] && return 1
        sleep 30; waited=$((waited + 30))
    done
    return 0
}

RUNS=("$@")
[ ${#RUNS[@]} -eq 0 ] && RUNS=(all_sd_smolvla_s1 all_sd_smolvla_s2)
for run in "${RUNS[@]}"; do
    [ -e "$FT/STOP" ] && { say "STOP file, chain ends"; exit 98; }
    free=$(free_gb)
    if [ $((free - NEED_GB)) -lt $MIN_LEFT_GB ]; then say "$run not started: ${free} GB free, would leave < ${MIN_LEFT_GB} GB"; exit 99; fi
    wait_gpu || { say "$run not started: GPU still busy ($(gpu_used) MiB) or STOP"; exit 96; }
    say "train $run start (cap ${HOURS} h, ${free} GB free, GPU $(gpu_used) MiB before)"
    bash "$G" "$run" "$HOURS" > "$FT/logs/$run.guard_out" 2>&1
    code=$?
    say "train $run exit $code peak $(cat "$FT/logs/$run.peak" 2>/dev/null) MiB, $(free_gb) GB free"
    # died, or stopped by the guard (another job filled the GPU): one resume from the last checkpoint once the GPU is free again;
    # not after ft/STOP (98) or the time cap (124)
    if [ "$code" -ne 0 ] && [ "$code" -ne 98 ] && [ "$code" -ne 124 ] && [ ! -e "$FT/STOP" ] \
        && [ -e "$FT/runs/$run/checkpoints/last/pretrained_model/train_config.json" ] && wait_gpu; then
        say "train $run ended with $code, resuming once from its last checkpoint"
        bash "$G" "$run" "$HOURS" resume > "$FT/logs/${run}_resume.guard_out" 2>&1
        say "train $run resume exit $?"
    fi
done
say "done"
