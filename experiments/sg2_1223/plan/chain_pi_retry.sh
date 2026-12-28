#!/usr/bin/env bash
# Re-run the two pi0.5 runs that the RAM guard stopped on 2026-12-26, after every queued chain: chain_act_pi.sh skips
# the runs that already have weights, so only pi05-real and pi05-phase-real train again. Stop: create sg2_1223/STOP.
set -u
PLAN=${FT_ROOT:-/opt/ft}/sg2_1223/plan
until grep -aq 'chain_simonly done' "$PLAN/logs/chain_simonly.log" 2>/dev/null; do
    [ -e "$PLAN/../STOP" ] && exit 98
    sleep 300
done
exec bash "$PLAN/chain_act_pi.sh"
