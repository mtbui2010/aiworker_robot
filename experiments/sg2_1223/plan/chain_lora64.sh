#!/usr/bin/env bash
# SmolVLA with vision LoRA of rank 64, real only, seeds 1001 then 1002, row lora64-real, BESIDE the running chains. Settings and
# scoring as lora-real. It takes its own lock and always gives way to the main chains: it starts only with room to spare, its own
# run is killed first when RAM or GPU get tight or when pi0.5 is due, and it is tried again later.
# usage: bash chain_lora64.sh          log: plan/logs/chain_lora64.log, stop: create sg2_1223/STOP
#        SMOKE=1 bash chain_lora64.sh  60 steps plus scoring into plan/smoke_eval, same gates
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common_lora.sh
export LORA_RANK=64
# VARIANT=both: also the action expert as LoRA 64 (lora_expert.py), row lora64-both, own lock and log, after the vision-only runs
if [ "${VARIANT:-}" = both ]; then V=_both; ROW=lora64-both; TRAIN=train_lora_both.py; EVAL=eval_lora_both.py
else V=; ROW=lora64-real; TRAIN=train_lora_rank.py; EVAL=eval_lora_rank.py; fi
START_GPU_MIB=11000      # start only below this GPU use ...
START_RAM_MIB=20000      # ... and above this available RAM
OWN_GPU_MIB=20500        # own run is killed above this (the main guards fire at 22000 or 23200)
OWN_RAM_MIB=9000         # own run is killed below this (the main guards fire at 5000)
MAIN_WAIT_GPU_MIB=7000   # a main chain between two trainings waits until the GPU is below this
MAX_BLOCK_S=10800        # own run is killed after blocking such a chain this long (it gives up after 6 h)
cd "$FT"
FAILED=()

LOG=$LOGS/chain_lora64$V${SMOKE:+_smoke}.log
echo "log: $LOG"
exec >> "$LOG" 2>&1
exec 8>"$PLAN/.lora64$V.lock"
flock -n 8 || { say "another chain_lora64 is running"; exit 1; }

ram_free() { awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo; }

# pi0.5 (about 19 GB of GPU) is running or next: chain_act_pi is up, or its retry script waits and the queue before it is done
pi_due() {
    pgrep -f '^bash [^ ]*chain_act_pi\.sh' > /dev/null && return 0
    grep -aq 'chain_simonly done' "$LOGS/chain_simonly.log" 2>/dev/null && pgrep -f '^bash [^ ]*chain_pi_retry\.sh' > /dev/null
}

# a main chain is alive but not training, so its next step needs the GPU nearly empty
main_between_steps() {
    pgrep -f '^bash [^ ]*chain_(lora|lc|simonly)\.sh' > /dev/null || return 1
    ! pgrep -f 'train_(lora|plan|e9|ap|save_at|statedrop)\.py --config_path' > /dev/null
}

wait_room() {
    local told=0
    while :; do
        [ -e "$HERE/STOP" ] && return 98
        if ! pi_due && ! main_between_steps && [ "$(gpu_used)" -lt "$START_GPU_MIB" ] && [ "$(ram_free)" -gt "$START_RAM_MIB" ]; then
            return 0
        fi
        [ $told -eq 0 ] && say "lora64 waits for room (GPU $(gpu_used) MiB, RAM available $(ram_free) MiB)" && told=1
        sleep 60
    done
}

# watched NAME LOG COMMAND... : run own step; 97 = killed to give way (try again later), 98 = STOP file
watched() {
    local name=$1 log=$2 pid used avail reason= peak=0 low=999999 blocked=0 code children
    shift 2
    systemd-run --user --scope --quiet -p MemoryMax=30G -p MemorySwapMax=0 "$@" > "$log" 2>&1 &
    pid=$!
    while kill -0 "$pid" 2>/dev/null; do
        used=$(gpu_used); avail=$(ram_free)
        [ "${used:-0}" -gt $peak ] && peak=$used
        [ "${avail:-999999}" -lt $low ] && low=$avail
        if main_between_steps && [ "${used:-0}" -gt $MAIN_WAIT_GPU_MIB ]; then blocked=$((blocked + 2)); else blocked=0; fi
        [ "${used:-0}" -gt $OWN_GPU_MIB ] && reason="GPU $used MiB > $OWN_GPU_MIB"
        [ "${avail:-999999}" -lt $OWN_RAM_MIB ] && reason="RAM available $avail MiB < $OWN_RAM_MIB"
        [ $blocked -ge $MAX_BLOCK_S ] && reason="a main chain waited $MAX_BLOCK_S s for the GPU"
        pi_due && reason="pi0.5 is due"
        [ -e "$HERE/STOP" ] && reason="STOP file"
        if [ -n "$reason" ]; then
            say "lora64 gives way: $reason: killing own $name (pid $pid)"
            children=$(pgrep -P "$pid")
            kill -KILL $pid $children 2>/dev/null || true
            wait "$pid" 2>/dev/null || true
            [ "$reason" = "STOP file" ] && return 98
            return 97
        fi
        sleep 2
    done
    code=0; wait "$pid" || code=$?
    say "$name exit $code, peak GPU total $peak MiB, lowest RAM available $low MiB"
    return $code
}

# run_one NAME SEED_INDEX STEPS OUT_JSON : train (unless the checkpoint exists) and score, waiting and retrying as needed
run_one() {
    local name=$1 s=$2 steps=$3 out=$4 cfg ckpt code
    cfg=$PLAN/configs/$name.json
    ckpt=$PLAN/runs/$name/checkpoints/$(printf %06d "$steps")/pretrained_model
    while ! has_weights "$ckpt"; do
        wait_room || return $?
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ -e "$REAL_SET/meta/info.json" ] || { say "$name not started: set $REAL_SET is missing"; return 1; }
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        "$PY" "$PLAN/build_plan.py" config "$name" "$s" "$REAL_SET" || return 1
        sed -i "s/\"steps\": 8000,/\"steps\": $steps,/" "$cfg"
        say "train $name start (rank $LORA_RANK, $steps steps, GPU $(gpu_used) MiB, RAM available $(ram_free) MiB)"
        code=0
        STATE_DROP_P=0.5 SAVE_STEPS=8000 watched "train $name" "$LOGS/$name.log" timeout --signal=INT --kill-after=120 5h \
            "$PY" "$PLAN/$TRAIN" --config_path="$cfg" || code=$?
        [ $code -eq 97 ] && { sleep 600; continue; }
        [ $code -eq 0 ] || return $code
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    done
    while [ ! -e "$out" ]; do
        wait_room || return $?
        code=0
        watched "eval $name" "$LOGS/eval_$(basename "$out" .json).log" timeout 40m "$PY" "$PLAN/$EVAL" "$ckpt" "$out" \
            || code=$?
        [ $code -eq 97 ] && { sleep 600; continue; }
        [ $code -eq 0 ] || return $code
    done
}

if [ -n "${SMOKE:-}" ]; then
    name=smoke_lora64$V.$(date +%H%M%S)
    mkdir -p "$PLAN/smoke_eval"
    run_one "$name" 1 60 "$PLAN/smoke_eval/$name.json" || { say "smoke FAILED (exit $?)"; exit 1; }
    grep -a -o '\[lora\].*' "$LOGS/$name.log" "$LOGS/eval_$name.log" | sort -u
    say "smoke ok"
    exit 0
fi

# the vision-only runs go first: two runs of this size do not fit the GPU beside a main one
if [ "${VARIANT:-}" = both ]; then
    until grep -aq 'chain_lora64 done:' "$LOGS/chain_lora64.log" 2>/dev/null; do
        [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
        sleep 60
    done
fi

for s in 1 2; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
    name=smolvla_lora64_real_s$s
    [ -n "$V" ] && name=smolvla_lora64${V}_s$s
    code=0; run_one "$name" "$s" 8000 "$HERE/eval/${ROW}__$((1000 + s))__8000.json" || code=$?
    [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
    [ $code -ne 0 ] && { say "$ROW seed $s FAILED (exit $code), see $LOGS"; FAILED+=("${ROW}_s$s"); }
    "$PY" "$HERE/make_results.py" > /dev/null
done

say "chain_lora64$V done:$HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
