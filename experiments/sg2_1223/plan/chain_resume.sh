#!/usr/bin/env bash
# The queues after the running chain_rel20 (its phase-mix strip run is refused by phase.py), one at a time, each by its own
# (resumable) chain script: chain_self, chain_lc, chain_simonly, the pi0.5 retry.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_resume.sh     log: plan/logs/chain_resume.log, stop: sg2_1223/STOP
#   it waits until chain_rel20 and its training have ended
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common_lora.sh
export -n GPU_LIMIT_MIB    # each block keeps its own guard limit
cd "$FT"

echo "log: $LOGS/chain_resume.log"
exec >> "$LOGS/chain_resume.log" 2>&1
exec 7>"$PLAN/.resume.lock"
flock -n 7 || { say "another chain_resume is running"; exit 1; }

stop_check() { [ -e "$HERE/STOP" ] && { say "STOP file present: chain_resume ends"; exit 98; }; return 0; }

say "chain_resume waits for the running chain_rel20 and its training to end"
# the lock is free once that chain has ended, however it ended
until flock -n "$PLAN/.rel20.lock" true && ! pgrep -f 'train_(fp32rel|phase)\.py --config_path' > /dev/null; do
    stop_check
    sleep 60
done

# step NAME COMMAND... : one block; a failed block is reported and does not stop the later ones
step() {
    local name=$1 code=0
    shift
    stop_check
    say "resume: $name start"
    "$@" 7>&- || code=$?
    [ $code -eq 98 ] && { say "STOP file: chain_resume ends"; exit 98; }
    say "resume: $name end (exit $code)"
}

# phase-mixed actions announced by the model (rows phase-self, phase-self-strip): before the older queues
step "chain_self" bash "$PLAN/chain_self.sh"
# vision LoRA 16 with relative actions (rows lora-rel, lora-rel-strip)
step "chain_lora_rel" bash "$PLAN/chain_lora_rel.sh"
# two more seeds of phase-self, so it can be compared with the three-seed models
step "chain_self seeds" env SEEDS="1002 1003" bash "$PLAN/chain_self.sh"
# FORCE=1: the order is kept here, so neither waits for a log line of its predecessor
step "chain_lc" env FORCE=1 bash "$PLAN/chain_lc.sh"
step "chain_simonly" env FORCE=1 bash "$PLAN/chain_simonly.sh"
# what chain_pi_retry.sh ran; finished ACT runs are skipped
step "pi0.5 retry (chain_act_pi)" bash "$PLAN/chain_act_pi.sh"

"$PY" "$HERE/make_results.py" > /dev/null
say "chain_resume done"
