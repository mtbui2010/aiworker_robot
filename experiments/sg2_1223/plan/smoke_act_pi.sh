#!/usr/bin/env bash
# Short runs of each new mechanism, nothing saved: ACT with the phase sampler and with the two real shares, pi0.5 with the phase
# sampler; then eval_1223.py on the earlier v5 pi0.5 checkpoint (same format as the new ones), written under plan/smoke_eval.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/smoke_act_pi.sh [NAME ...]     logs: plan/logs/smoke_*.log
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common_ap.sh
cd "$FT"
STAMP=$(date +%H%M%S)
mkdir -p "$PLAN/smoke_eval"
"$PY" "$PLAN/build_phase.py" "$REAL_SET" "$PLAN/data/phase_real.npy" || exit 1

# smoke NAME MODEL SET_ROOT STEPS
smoke() {
    local name=smoke_$1 cfg=$PLAN/configs/smoke_$1.json
    "$PY" "$PLAN/build_act_pi.py" "$2" "$name" 1001 "$3" || return 1
    "$PY" -c "
import json
cfg = json.load(open('$cfg'))
cfg.update(steps=$4, save_checkpoint=False, log_freq=10, output_dir='$PLAN/runs/$name.$STAMP')
json.dump(cfg, open('$cfg', 'w'), indent=2)"
    wait_gpu || { say "smoke not started: GPU busy or STOP"; return 1; }
    SAVE_AT=$4
    PLAN_STATS_EVERY=20 guarded "$name" "$cfg" 0.3 || return $?
    grep -a -o '\[plan\].*' "$LOGS/$name.log" | grep -v ' task ' | tail -5
    grep -a -o 'step:[0-9]* .*mem_gb:[0-9.]*' "$LOGS/$name.log" | tail -2
}

for test in ${@:-act_phase act_real29 act_real80 pi05_phase pi05_eval}; do
    case $test in
        act_phase) PLAN_PHASE_WEIGHTS=$PLAN/data/phase_real.npy smoke act_phase act "$REAL_SET" 60 ;;
        act_real29) PLAN_REAL_SHARE=0.29 smoke act_real29 act "$ROOM2_SET" 60 ;;
        act_real80) PLAN_REAL_SHARE=0.80 smoke act_real80 act "$ROOM2_SET" 60 ;;
        pi05_phase) PLAN_PHASE_WEIGHTS=$PLAN/data/phase_real.npy smoke pi05_phase pi05 "$REAL_SET" 40 ;;
        pi05_eval)
            start=$SECONDS
            evaluate "$FT/runs/pi05_sg2_bin_v5_green/checkpoints/005000/pretrained_model" "$PLAN/smoke_eval/pi05_v5.json" \
                && echo "pi05 eval ok in $((SECONDS - start)) s" ;;
    esac || say "smoke $test FAILED"
done
