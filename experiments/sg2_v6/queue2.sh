#!/usr/bin/env bash
# Grid queue of 2026-12-19: each item = a smoke run (peak GPU must stay <= 22000 MiB) then the real run, both under run_guarded.sh.
# usage: queue2.sh SMOKE:TRAIN:HOURS ...      status lines go to ft/logs/queue_status.log; ft/STOP ends the queue.
# Total budget 24 h from the start; a died run resumes once (not after the guard, STOP or the time cap).
set -u
FT=${FT_ROOT:-/opt/ft}
G=$FT/sg2_v6/run_guarded.sh
STATUS=$FT/logs/queue_status.log
START=$(date +%s)
BUDGET_S=$((24 * 3600))
PEAK_LIMIT_MIB=22000

say() { echo "$(date '+%F %T') $*" | tee -a "$STATUS"; }

for item in "$@"; do
    IFS=: read -r smoke train hours <<< "$item"
    [ -e "$FT/STOP" ] && { say "STOP file, queue ends"; exit 98; }
    [ $(( $(date +%s) - START )) -ge $BUDGET_S ] && { say "time budget used, $train not started"; continue; }
    say "smoke $smoke"
    bash "$G" "$smoke" 1 > "$FT/logs/$smoke.guard_out" 2>&1
    code=$?
    peak=$(cat "$FT/logs/$smoke.peak" 2>/dev/null || echo 0)
    say "smoke $smoke exit $code peak ${peak} MiB"
    if [ "$code" -ne 0 ] || [ "$peak" -gt "$PEAK_LIMIT_MIB" ]; then
        say "$train skipped: smoke failed or peak above ${PEAK_LIMIT_MIB} MiB"
        continue
    fi
    say "train $train start (cap ${hours} h)"
    bash "$G" "$train" "$hours" > "$FT/logs/$train.guard_out" 2>&1
    code=$?
    say "train $train exit $code peak $(cat "$FT/logs/$train.peak" 2>/dev/null) MiB"
    if [ "$code" -ne 0 ] && [ "$code" -ne 97 ] && [ "$code" -ne 98 ] && [ "$code" -ne 124 ] && [ ! -e "$FT/STOP" ]; then
        say "train $train died, resuming once"
        bash "$G" "$train" "$hours" resume > "$FT/logs/${train}_resume.guard_out" 2>&1
        say "train $train resume exit $?"
    fi
done
say "grid queue done"
