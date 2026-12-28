#!/usr/bin/env bash
# E8/E7 after chain_e9. E8 = only the 27 real training episodes of 2026-12-23, no sim; E7 = those plus the 200 rb sim
# episodes with the real share held at E0's. Same seeds, steps, scoring, resume, STOP file and guard as chain_plan.sh.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_rb.sh     log: plan/logs/chain_rb.log, stop: create sg2_1223/STOP
#   waits until chain_e9 has logged done, then for the chain lock (FORCE=1 skips the first wait)
set -uo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
cd "$FT"
FAILED=()

echo "log: $LOGS/chain_rb.log"
exec >> "$LOGS/chain_rb.log" 2>&1

# E9 runs first: wait for its "done" line without holding the lock, so that chain_e9 is the one that gets it
say "chain_rb waits for chain_e9 to log done"
until [ "${FORCE:-0}" = 1 ] || [ "$(grep -a -o 'chain_e9 \(waits\|done\)' "$LOGS/chain_e9.log" 2>/dev/null | tail -1)" = "chain_e9 done" ]; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_rb ends"; exit 98; }
    sleep 60
done
# the lock is shared with the other chains: holding it keeps them from starting while this chain runs
exec 9>"$PLAN/.chain.lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_rb ends"; exit 98; }
done
[ -e "$HERE/STOP" ] && { say "STOP file present: chain_rb ends"; exit 98; }

# run_one TAG SEED_INDEX : as in chain_plan.sh
run_one() {
    local tag=$1 s=$2 name=smolvla_$1_s$2 ckpt
    ckpt=$PLAN/runs/$name/checkpoints/008000/pretrained_model
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        "$PY" "$PLAN/build_plan.py" config "$name" "$s" "$SET_ROOT" || return 1
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start (share ${PLAN_REAL_SHARE:-natural})"
        guarded "$name" "$PLAN/configs/$name.json" 4 || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    evaluate "$ckpt" "$HERE/eval/smolvla-${tag//_/-}__$((1000 + s))__8000.json" || return 1
    "$PY" "$HERE/make_results.py" > /dev/null
}

experiment() {
    local s code
    for s in 1 2; do
        [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
        code=0; run_one "$1" "$s" || code=$?
        [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
        [ $code -ne 0 ] && { say "$1 seed $s FAILED (exit $code), see $LOGS"; FAILED+=("$1_s$s"); }
    done
}

# build_set new|rb : sets PLAN_REAL_EPISODES
build_set() {
    local out
    out=$("$PY" "$PLAN/build_rb.py" "$1") || return $?
    say "$(echo "$out" | grep "^set $1:")"
    PLAN_REAL_EPISODES=$(echo "$out" | tail -1)
}

export PLAN_REAL_EPISODES=27
unset PLAN_REAL_SHARE PLAN_DOMAIN_SUFFIX PLAN_ALIGN_WEIGHT PLAN_ALIGN_PROBE

if build_set new; then
    SET_ROOT=$PLAN/data/sg2_new_only
    experiment e8_new_only
else
    say "E8 FAILED: cannot build the 12-23 subset"; FAILED+=(e8_new_only)
fi

code=0; build_set rb || code=$?
if [ $code -eq 0 ]; then
    SET_ROOT=$PLAN/data/sg2_cotrain_rb
    if share=$("$PY" "$PLAN/build_rb.py" share); then
        PLAN_REAL_SHARE=$share experiment e7_rb_sim
    else
        say "E7 FAILED: cannot read E0's real share"; FAILED+=(e7_rb_sim)
    fi
elif [ $code -eq 3 ]; then
    say "E7 NOT STARTED: data_rb_1225 (DONE file and lerobot/sg2_sim_bin_rb, 200 episodes) is not finished; rerun this script when it is"
    FAILED+=(e7_rb_sim)
else
    say "E7 FAILED: cannot build new-only + rb (exit $code)"; FAILED+=(e7_rb_sim)
fi

say "chain_rb done: $HERE/results.md; failed: ${FAILED[*]:-none}"
[ ${#FAILED[@]} -eq 0 ]
