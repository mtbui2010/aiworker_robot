#!/usr/bin/env bash
# After the auxiliary-task and learning-curve chain: the centimetre ruler (probe_cm.py) on the main checkpoints, step fixed in advance.
# usage: chain_cm.sh AUX_CHAIN_PID
set -u
FT=${FT_ROOT:-/opt/ft}
while kill -0 "${1:?aux chain pid}" 2>/dev/null; do sleep 30; done
specs=()
for spec in "sd_smolvla_3000 sd_smolvla 003000" "sd_smolvla_s1_3000 sd_smolvla_s1 003000" "sd_smolvla_s2_3000 sd_smolvla_s2 003000" \
            "sd_smolvla_s3_3000 sd_smolvla_s3 003000" "sd_smolvla_long_3000 sd_smolvla_long 003000" "sd_smolvla_long_8000 sd_smolvla_long 008000" \
            "nh_smolvla_s1_3000 nh_smolvla_s1 003000" "nh_smolvla_s2_3000 nh_smolvla_s2 003000" "nh_smolvla_s3_3000 nh_smolvla_s3 003000" \
            "aux_smolvla_s1_3000 aux_smolvla_s1 003000" "aux_smolvla_s2_3000 aux_smolvla_s2 003000" "aux_smolvla_s3_3000 aux_smolvla_s3 003000" \
            "act_20000 act_sg2_bin_v5 020000"; do
    set -- $spec
    if [ -e "$FT/runs/$2/checkpoints/$3/pretrained_model" ]; then specs+=("$spec"); else echo "cm $1: no checkpoint"; fi
done
bash "$FT/analysis/run_cm.sh" "${specs[@]}"
echo "$(date '+%F %T') chain: cm ruler done" | tee -a "$FT/logs/queue_status.log"
