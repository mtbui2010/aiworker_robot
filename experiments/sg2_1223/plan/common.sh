# Sourced by chain_plan.sh and smoke_plan.sh: ../lib.sh (GPU wait, evaluation, STOP file) with logs under plan/ and a copy of its
# guarded() that runs train_plan.py with a config from plan/.
source ${FT_ROOT:-/opt/ft}/sg2_1223/lib.sh
PLAN=$HERE/plan
LOGS=$PLAN/logs
mkdir -p "$LOGS" "$PLAN/runs" "$PLAN/configs"

# guarded NAME CONFIG_JSON MAX_HOURS : same guard as lib.sh; 97 = stopped by the GPU/RAM guard, 98 = STOP file
guarded() {
    local name=$1 config=$2 hours=$3 pid used avail reason= peak=0 code
    STATE_DROP_P=0.5 SAVE_STEPS=8000 systemd-run --user --scope --quiet -p MemoryMax=40G -p MemorySwapMax=0 \
        timeout --signal=INT --kill-after=120 "${hours}h" "$PY" "$PLAN/train_plan.py" --config_path="$config" \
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
