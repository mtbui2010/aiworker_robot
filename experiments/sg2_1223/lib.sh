# Shared by chain.sh and smoke.sh (sourced): offline environment, GPU wait, guarded training, evaluation in a RAM scope.
FT=${FT_ROOT:-/opt/ft}
HERE=$FT/sg2_1223
LOGS=$HERE/logs
PY=$FT/lerobot05/bin/python
export HF_HOME=$FT/hf HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false PYTHONDONTWRITEBYTECODE=1
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
GPU_FREE_MAX=${GPU_FREE_MAX:-7000}     # start a step only while other jobs hold at most this (MiB); nothing is ever stopped for it
GPU_LIMIT_MIB=${GPU_LIMIT_MIB:-22000}  # our own training is stopped when the whole GPU reaches this
RAM_MIN_MIB=${RAM_MIN_MIB:-5000}
WAIT_HOURS=${WAIT_HOURS:-6}
mkdir -p "$LOGS"

say() { echo "$(date '+%F %T') $*" | tee -a "$LOGS/status.log"; }
free_gb() { df -BG --output=avail "$FT" | tail -1 | tr -dc 0-9; }
gpu_used() { nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1; }

wait_gpu() {
    local waited=0
    while [ "$(gpu_used)" -gt "$GPU_FREE_MAX" ]; do
        [ $waited -eq 0 ] && say "GPU holds $(gpu_used) MiB > $GPU_FREE_MAX, waiting (max $WAIT_HOURS h)"
        if [ -e "$HERE/STOP" ] || [ $waited -ge $((WAIT_HOURS * 3600)) ]; then return 1; fi
        sleep 30; waited=$((waited + 30))
    done
}

# guarded NAME MAX_HOURS STATE_DROP_P SAVE_STEPS : train sg2_1223/NAME.json (logic of sg2_all/run_guarded.sh); returns its exit code,
# 97 = stopped by the GPU/RAM guard, 98 = stopped by the file sg2_1223/STOP
guarded() {
    local name=$1 hours=$2 drop=$3 saves=$4 pid used avail reason= peak=0 code
    STATE_DROP_P=$drop SAVE_STEPS=$saves systemd-run --user --scope --quiet -p MemoryMax=40G -p MemorySwapMax=0 \
        timeout --signal=INT --kill-after=120 "${hours}h" "$PY" "$HERE/train_save_at.py" --config_path="$HERE/$name.json" \
        > "$LOGS/$name.log" 2>&1 &
    pid=$!
    while kill -0 "$pid" 2>/dev/null; do
        used=$(gpu_used)
        avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
        [ "${used:-0}" -gt $peak ] && peak=$used
        [ "${used:-0}" -ge "$GPU_LIMIT_MIB" ] && reason="GPU memory $used MiB >= $GPU_LIMIT_MIB"
        [ "${avail:-99999}" -lt "$RAM_MIN_MIB" ] && reason="RAM available $avail MiB < $RAM_MIN_MIB"
        [ -e "$HERE/STOP" ] && reason="STOP file"
        if [ -n "$reason" ]; then
            say "guard: $reason: stopping $name (pid $pid)"
            kill -INT "$pid" 2>/dev/null || true; sleep 20; kill -KILL "$pid" 2>/dev/null || true
            wait "$pid" 2>/dev/null || true
            [ "$reason" = "STOP file" ] && return 98
            return 97
        fi
        sleep 5
    done
    code=0; wait "$pid" || code=$?
    say "train $name exit $code, peak GPU $peak MiB, $(free_gb) GB free"
    return $code
}

# has_weights PRETRAINED_DIR : full checkpoint, or a LoRA adapter (pi0.5)
has_weights() { [ -e "$1/model.safetensors" ] || [ -e "$1/adapter_model.safetensors" ]; }

# evaluate CHECKPOINT_PRETRAINED_DIR OUT_JSON [--v5-untrimmed] : skipped when OUT_JSON exists
evaluate() {
    local ckpt=$1 out=$2 log
    shift 2
    log=$LOGS/eval_$(basename "$out" .json).log
    [ -e "$out" ] && return 0
    has_weights "$ckpt" || { say "no checkpoint $ckpt"; return 1; }
    wait_gpu || { say "eval not started: GPU busy or STOP"; return 1; }
    systemd-run --user --scope --quiet -p MemoryMax=40G -p MemorySwapMax=0 \
        timeout 40m "$PY" "$HERE/eval_1223.py" "$ckpt" "$out" "$@" > "$log" 2>&1 || { say "eval failed, see $log"; return 1; }
    say "eval done $(basename "$out" .json)"
}
