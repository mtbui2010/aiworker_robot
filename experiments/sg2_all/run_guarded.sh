#!/usr/bin/env bash
# sg2_v6/run_guarded.sh for the configs in sg2_all/ (same two safety layers, unchanged logic):
#   1. the process runs in a systemd user scope with MemoryMax=40G (and no swap), so a RAM blow-up kills only it;
#   2. a guard loop (every 5 s) kills ONLY this process when the GPU memory used (whole GPU, vlaserve included) reaches
#      GPU_LIMIT_MIB (default 22000) or the RAM available drops under RAM_MIN_MIB. The peak GPU memory goes to logs/NAME.peak (MiB).
# usage: run_guarded.sh NAME [MAX_HOURS] [resume]   config: sg2_all/NAME.json, log: logs/NAME.log (resume: NAME_resume.log)
# A file ft/STOP makes the guard stop the run. Exit code: the training's, 97 = stopped by the guard, 98 = stopped by ft/STOP.
set -u
FT=${FT_ROOT:-/opt/ft}
NAME=${1:?name}
MAX_HOURS=${2:-8}
MODE=${3:-}
GPU_LIMIT_MIB=${GPU_LIMIT_MIB:-22000}
RAM_MIN_MIB=${RAM_MIN_MIB:-5000}
export HF_HOME=$FT/hf HF_HUB_OFFLINE=${HF_HUB_OFFLINE:-1} TRANSFORMERS_OFFLINE=${TRANSFORMERS_OFFLINE:-1} TOKENIZERS_PARALLELISM=false
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
LOG=$FT/logs/$NAME.log
if [ "$MODE" = resume ]; then
    LOG=$FT/logs/${NAME}_resume.log
    ARGS=(--resume=true --config_path="$FT/runs/$NAME/checkpoints/last/pretrained_model/train_config.json")
else
    ARGS=(--config_path="$FT/sg2_all/$NAME.json")
fi
PEAK=$FT/logs/$NAME.peak
echo 0 > "$PEAK"

systemd-run --user --scope --quiet -p MemoryMax=40G -p MemorySwapMax=0 \
    timeout --signal=INT --kill-after=120 "${MAX_HOURS}h" ${TRAIN_CMD:-"$FT/lerobot05/bin/lerobot-train"} "${ARGS[@]}" > "$LOG" 2>&1 &
PID=$!
echo "$PID" > "$FT/logs/$NAME.pid"
echo "started $NAME pid $PID (log $LOG)"

REASON=
while kill -0 "$PID" 2>/dev/null; do
    USED=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1)
    AVAIL=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
    [ "${USED:-0}" -gt "$(cat "$PEAK")" ] && echo "$USED" > "$PEAK"
    if [ "${USED:-0}" -ge "$GPU_LIMIT_MIB" ]; then REASON="GPU memory ${USED} MiB >= ${GPU_LIMIT_MIB}"; fi
    if [ "${AVAIL:-99999}" -lt "$RAM_MIN_MIB" ]; then REASON="RAM available ${AVAIL} MiB < ${RAM_MIN_MIB}"; fi
    if [ -e "$FT/STOP" ]; then REASON="STOP file"; fi
    if [ -n "$REASON" ]; then
        echo "guard: $REASON: stopping pid $PID" | tee -a "$LOG" "$FT/logs/$NAME.guard"
        kill -INT "$PID" 2>/dev/null; sleep 20; kill -KILL "$PID" 2>/dev/null
        wait "$PID" 2>/dev/null
        [ "$REASON" = "STOP file" ] && exit 98
        exit 97
    fi
    sleep 5
done
wait "$PID"
CODE=$?
echo "finished $NAME exit $CODE peak GPU $(cat "$PEAK") MiB"
exit "$CODE"
