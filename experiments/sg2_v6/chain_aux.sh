#!/usr/bin/env bash
# After the seed repeats: 3 seeds of SmolVLA with the auxiliary bottle task (hiding 50%), then the learning curve (25% x2 seeds, 50%, 75%
# of the training episodes). Probes of the FIXED steps 2000 and 3000 each. ft/STOP ends the training part.
# usage: chain_aux.sh SEEDS_CHAIN_PID
set -u
FT=${FT_ROOT:-/opt/ft}
while kill -0 "${1:?seeds chain pid}" 2>/dev/null; do sleep 30; done
for seed in 1 2 3; do
    bash "$FT/sg2_v6/stage_aux.sh" "aux_smolvla_s${seed}" 2 002000 003000
done
for name in lc25_s1 lc25_s2 lc50_s1 lc75_s1; do
    STATE_DROP_P=0.5 bash "$FT/sg2_v6/stage_statedrop.sh" "$name" 2 002000 003000
done
echo "$(date '+%F %T') chain: auxiliary task and learning curve done" | tee -a "$FT/logs/queue_status.log"
