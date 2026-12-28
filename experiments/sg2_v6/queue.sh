#!/usr/bin/env bash
# Overnight queue: wait for v5, install peft, then v6 (LoRA) and v7 (full unfreeze), each behind a smoke test and run_guarded.sh.
# Status lines go to ft/logs/queue_status.log. ft/STOP stops everything. Never touches any process it did not start.
# usage: queue.sh V5_PID
set -u
FT=${FT_ROOT:-/opt/ft}
G=$FT/sg2_v6/run_guarded.sh
STATUS=$FT/logs/queue_status.log
V5_PID=${1:?v5 pid}
PEAK_LIMIT_MIB=22000
START=$(date +%s)
BUDGET_S=$((44 * 3600))

say() { echo "$(date '+%F %T') $*" | tee -a "$STATUS"; }
over_budget() { [ $(( $(date +%s) - START )) -ge $BUDGET_S ]; }
stopped() { [ -e "$FT/STOP" ]; }

# smoke NAME -> 0 when it exited 0 and the peak GPU memory stayed under the limit
smoke() {
    local name=$1
    say "smoke $name"
    bash "$G" "$name" 1 > "$FT/logs/$name.guard_out" 2>&1
    local code=$?
    local peak; peak=$(cat "$FT/logs/$name.peak" 2>/dev/null || echo 0)
    say "smoke $name exit $code peak ${peak} MiB"
    [ "$code" -eq 0 ] && [ "$peak" -le "$PEAK_LIMIT_MIB" ]
}

# train NAME -> runs the real config; one resume if it died (not when the guard or STOP stopped it)
train() {
    local name=$1
    say "train $name start"
    bash "$G" "$name" 8 > "$FT/logs/$name.guard_out" 2>&1
    local code=$?
    say "train $name exit $code peak $(cat "$FT/logs/$name.peak" 2>/dev/null) MiB"
    if [ "$code" -ne 0 ] && [ "$code" -ne 97 ] && [ "$code" -ne 98 ] && [ "$code" -ne 124 ] && ! stopped; then
        say "train $name died, resuming once"
        bash "$G" "$name" 8 resume > "$FT/logs/${name}_resume.guard_out" 2>&1
        code=$?
        say "train $name resume exit $code"
    fi
    return "$code"
}

say "queue started, waiting for v5 pid $V5_PID"
while kill -0 "$V5_PID" 2>/dev/null; do
    stopped && { say "STOP file, queue ends"; exit 98; }
    sleep 30
done
say "v5 finished: $(ls "$FT/runs/pi05_sg2_bin_v5_green/checkpoints" | tr '\n' ' ')"

if ! "$FT/lerobot05/bin/python" -c "import peft" 2>/dev/null; then
    say "installing peft"
    "$FT/lerobot05/bin/pip" install peft > "$FT/logs/pip_peft.log" 2>&1
    "$FT/lerobot05/bin/python" -c "import peft, transformers; print('peft', peft.__version__)" >> "$STATUS" 2>&1 \
        || { say "peft import failed after install: v6 skipped (see logs/pip_peft.log)"; PEFT_FAIL=1; }
fi

if [ -z "${PEFT_FAIL:-}" ] && ! stopped && ! over_budget; then
    V6=
    if smoke smoke_v6; then V6=pi05_sg2_bin_v6_lora
    elif smoke smoke_v6_b8; then V6=pi05_sg2_bin_v6_lora_b8
    else say "v6 skipped: both smokes failed or exceeded ${PEAK_LIMIT_MIB} MiB"; fi
    [ -n "$V6" ] && train "$V6"
fi

if ! stopped && ! over_budget; then
    V7=
    for b in 16 8 4; do
        if smoke "smoke_v7_b$b"; then V7="pi05_sg2_bin_v7_full_b$b"; break; fi
    done
    if [ -n "$V7" ]; then train "$V7"; else say "v7 skipped: out of memory at batch 16, 8 and 4"; fi
fi
say "queue done (ACT and MolmoAct2 are handled by the assistant after reading this log)"
