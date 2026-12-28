#!/usr/bin/env bash
# After the long SmolVLA chain: the hiding LEVEL search for SmolVLA (25, 75, 100 percent; 50 percent is sd_smolvla).
# Each stage = smoke + train 3000 steps + probes of steps 2000 and 3000 (stage_statedrop.sh).
# usage: chain_levels.sh CHAIN_PID
set -u
FT=${FT_ROOT:-/opt/ft}
while kill -0 "${1:?chain pid}" 2>/dev/null; do sleep 30; done
for level in 25 75 100; do
    STATE_DROP_P=$(python3 -c "print($level / 100)") bash "$FT/sg2_v6/stage_statedrop.sh" "sd_smolvla_p${level}" 2 002000 003000
done
echo "$(date '+%F %T') chain: SmolVLA hiding levels done" | tee -a "$FT/logs/queue_status.log"
