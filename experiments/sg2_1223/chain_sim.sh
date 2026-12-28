#!/usr/bin/env bash
# SmolVLA on real + sim (two seeds) -> evaluation on the same real held-out sets -> rows added to results.md.
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/chain_sim.sh     log: logs/chain_sim.log, stop: create sg2_1223/STOP
set -euo pipefail
source ${FT_ROOT:-/opt/ft}/sg2_1223/lib.sh
exec >> "$LOGS/chain_sim.log" 2>&1
cd "$FT"
trap 'code=$?; [ $code -ne 0 ] && say "chain_sim FAILED (exit $code)"' EXIT

[ -e "$HERE/STOP" ] && { say "STOP file present"; exit 98; }
[ "$(free_gb)" -ge 15 ] || { say "not started: $(free_gb) GB free, needs 15"; exit 1; }
say "build the co-training set"
"$PY" "$HERE/build_cotrain.py"

for s in 1 2; do
    name=smolvla_sim_s$s
    if ! has_weights "$HERE/runs/$name/checkpoints/008000/pretrained_model"; then
        [ -e "$HERE/runs/$name" ] && { say "$name: half-trained folder exists, move it away first"; exit 1; }
        wait_gpu || { say "$name not started: GPU busy or STOP"; exit 1; }
        say "train $name start ($(free_gb) GB free)"
        guarded "$name" 3 0.5 3000,5000,8000
    fi
done
for s in 1 2; do
    for step in 3000 5000 8000; do
        evaluate "$HERE/runs/smolvla_sim_s$s/checkpoints/$(printf %06d $step)/pretrained_model" "$HERE/eval/smolvla-sim__$((1000 + s))__${step}.json"
        "$PY" "$HERE/make_results.py"
    done
done
say "chain_sim done: $HERE/results.md"
