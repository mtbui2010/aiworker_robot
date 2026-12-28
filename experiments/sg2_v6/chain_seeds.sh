#!/usr/bin/env bash
# After the level search: 3 seeds of SmolVLA with hidden state and 3 seeds without (3000 steps each), probes of the FIXED step 2000 and of 3000.
# usage: chain_seeds.sh LEVELS_CHAIN_PID
set -u
FT=${FT_ROOT:-/opt/ft}
while kill -0 "${1:?levels chain pid}" 2>/dev/null; do sleep 30; done
for seed in 1 2 3; do
    STATE_DROP_P=0.5 bash "$FT/sg2_v6/stage_statedrop.sh" "sd_smolvla_s${seed}" 2 002000 003000
    STATE_DROP_P=0.0 bash "$FT/sg2_v6/stage_statedrop.sh" "nh_smolvla_s${seed}" 2 002000 003000
done
echo "$(date '+%F %T') chain: SmolVLA seeds done" | tee -a "$FT/logs/queue_status.log"
