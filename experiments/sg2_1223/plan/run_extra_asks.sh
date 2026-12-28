#!/usr/bin/env bash
# Carry and release asks of the pure fp32 models (absolute and relative), into plan/stitch/. Finished ones are skipped.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/run_extra_asks.sh     log: plan/logs/extra_asks.log
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
jobs=()
for spec in fp32-real:smolvla_fp32_real_s:1:2:3 rel-real:smolvla_rel_real_s:1:2:3 strip-abs:smolvla_strip_abs_s:1:2 \
    strip-rel:smolvla_strip_rel_s:1:2; do
    IFS=: read -r row prefix seeds <<< "$spec"
    for s in ${seeds//:/ }; do
        ckpt=$PLAN/runs/$prefix$s/checkpoints/008000/pretrained_model
        has_weights "$ckpt" && jobs+=("${row}__$((1000 + s))=$ckpt")
    done
done
systemd-run --user --scope --quiet -p MemoryMax=20G -p MemorySwapMax=0 \
    timeout 3h "$PY" "$PLAN/extra_asks.py" "$PLAN/stitch" "${jobs[@]}" > "$LOGS/extra_asks.log" 2>&1
