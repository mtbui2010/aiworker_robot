#!/usr/bin/env bash
# A few training steps of each new mechanism, nothing saved. Uses the existing real + room (first room set) co-training set.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/smoke_plan.sh [NAME ...]     logs: plan/logs/smoke_*.log
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
cd "$FT"
SMOKE_SET=$FT/data_room_1224/lerobot/sg2_cotrain_room
LATE=$HERE/runs/smolvla_room_s1/checkpoints/008000/pretrained_model
STAMP=$(date +%H%M%S)
export PLAN_REAL_EPISODES=78

# smoke NAME STEPS [PRETRAINED_PATH]
smoke() {
    local name=smoke_$1 cfg=$PLAN/configs/smoke_$1.json
    "$PY" "$PLAN/build_plan.py" config "$name" 1 "$SMOKE_SET" || return 1
    "$PY" - "$cfg" "$2" "$PLAN/runs/$name.$STAMP" "${3:-}" <<'EOF'
import json, sys
path, steps, out, pretrained = sys.argv[1:5]
cfg = json.load(open(path))
cfg.update(steps=int(steps), save_checkpoint=False, output_dir=out, log_freq=5)
if pretrained:
    cfg['policy']['pretrained_path'] = pretrained
json.dump(cfg, open(path, 'w'), indent=2)
EOF
    wait_gpu || { say "smoke not started: GPU busy or STOP"; return 1; }
    PLAN_STATS_EVERY=10 guarded "$name" "$cfg" 0.3 || return $?
    grep -a -o '\[plan\].*' "$LOGS/$name.log" | tail -12
    grep -a -o 'step:[0-9]* .*' "$LOGS/$name.log" | tail -1
}

for test in ${@:-ratio50 ratio80 label align_start align_late}; do
    case $test in
        ratio50) PLAN_REAL_SHARE=0.5 smoke ratio50 40 ;;
        ratio80) PLAN_REAL_SHARE=0.8 smoke ratio80 40 ;;
        label) PLAN_DOMAIN_SUFFIX=' in simulation' smoke label 10 ;;
        align_start) PLAN_ALIGN_WEIGHT=0.1 PLAN_ALIGN_PROBE=1 smoke align_start 10 ;;
        align_late) PLAN_ALIGN_WEIGHT=0.1 PLAN_ALIGN_PROBE=1 smoke align_late 10 "$LATE" ;;
    esac || say "smoke $test FAILED"
done
