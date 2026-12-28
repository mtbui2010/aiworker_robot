#!/usr/bin/env bash
# SmolVLA seeds 1, 2 -> evaluation (rows into results.md) -> ACT seeds 1, 2 -> evaluation -> pi0.5 seed 1 -> evaluation ->
# pi0.5 seed 2 (only if it fits under 11 h) -> evaluation. Stops at the first failure; earlier rows stay in results.md.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/chain.sh     (safe in the background; log sg2_1223/logs/chain.log)
# Stop: create the file sg2_1223/STOP. Run again after a failure: finished runs and evaluations are skipped; the folder of a
# half-trained run under sg2_1223/runs must be moved away first (nothing is deleted by this script).
set -euo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/lib.sh
exec >> "$LOGS/chain.log" 2>&1
cd "$FT"
trap 'code=$?; [ $code -ne 0 ] && say "chain FAILED (exit $code)"' EXIT

exec 9> "$HERE/.chain.lock"
flock -n 9 || { say "another chain.sh is running"; exit 1; }
[ -e "$HERE/STOP" ] && { say "STOP file present"; exit 98; }
mkdir -p "$HERE/runs" "$HERE/eval"

# train NAME HOURS DROP SAVE_STEPS NEED_GB
train() {
    local name=$1 need=$5 last
    last=$(printf %06d "${4##*,}")
    if has_weights "$HERE/runs/$name/checkpoints/$last/pretrained_model"; then say "$name already trained"; return 0; fi
    [ -e "$HERE/runs/$name" ] && { say "$name: half-trained folder $HERE/runs/$name exists, move it away first"; return 1; }
    [ $(($(free_gb) - need)) -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs $need GB and 10 GB left"; return 1; }
    wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
    say "train $name start ($(free_gb) GB free)"
    guarded "$name" "$2" "$3" "$4"
}

results() { "$PY" "$HERE/make_results.py"; }

# score LABEL SEED RUN_DIR STEP...
score() {
    local label=$1 seed=$2 run=$3 step
    shift 3
    for step in "$@"; do
        evaluate "$run/checkpoints/$(printf %06d "$step")/pretrained_model" "$HERE/eval/${label}__${seed}__${step}.json"
        results
    done
}

say "chain start"
CHAIN_START=$(date +%s)
for s in 1 2; do train smolvla_1223_s$s 2.5 0.5 3000,5000,8000 4; done
score smolvla-v5 1000 "$FT/runs/sd_smolvla" 3000
for s in 1 2 3; do score smolvla-v5 $((1000 + s)) "$FT/runs/sd_smolvla_s$s" 3000; done
for s in 1 2; do score smolvla-1223 $((1000 + s)) "$HERE/runs/smolvla_1223_s$s" 3000 5000 8000; done
say "SmolVLA results written"
for s in 1  ; do train act_1223_s$s 3.5 0 6000,20000 2; done
score act-v5 1000 "$FT/runs/act_sg2_bin_v5" 6000 20000
for s in 1  ; do score act-1223 $((1000 + s)) "$HERE/runs/act_1223_s$s" 6000 20000; done
say "SmolVLA and ACT results written"

# ----- pi0.5 LoRA with state hiding (settings of sd_pi05lora). Its peak is about 17.8 GB and the guard stops at 22 GB,
# so it starts only when other jobs hold at most 3.5 GB.
exit 0  # pi0.5 is run later           
PI05_TIME=$HERE/runs/pi05_1223_s1.seconds
t0=$(date +%s)
already=$(has_weights "$HERE/runs/pi05_1223_s1/checkpoints/003000/pretrained_model" && echo 1 || echo 0)
train pi05_1223_s1 6 0.5 2000,3000 1
[ "$already" = 1 ] || echo $(($(date +%s) - t0)) > "$PI05_TIME"

# the earlier v5-only pi0.5 checkpoints are comparisons only: one that cannot be scored is reported and skipped
reference() {
    local label=$1 run=$2 step=$3
    evaluate "$FT/runs/$run/checkpoints/$(printf %06d "$step")/pretrained_model" "$HERE/eval/${label}__1000__${step}.json" \
        || say "reference $label step $step not scored"
    results
}
reference pi05-v5-sd sd_pi05lora 2000
reference pi05-v5-sd sd_pi05lora 3000
reference pi05-v5 pi05_sg2_bin_v5_green 5000
score pi05-1223 1001 "$HERE/runs/pi05_1223_s1" 2000 3000

# seed 2 only when elapsed time plus the measured duration of seed 1 stays under 11 h
elapsed=$(($(date +%s) - CHAIN_START))
if [ -e "$PI05_TIME" ] && [ $((elapsed + $(cat "$PI05_TIME"))) -lt $((00 * 3600)) ]; then
    train pi05_1223_s2 6 0.5 2000,3000 1
    score pi05-1223 1002 "$HERE/runs/pi05_1223_s2" 2000 3000
else
    say "pi05 seed 2 not started: elapsed ${elapsed} s + seed 1 $(cat "$PI05_TIME" 2>/dev/null || echo '?') s is not under 11 h"
fi
say "chain done: $HERE/results.md"
