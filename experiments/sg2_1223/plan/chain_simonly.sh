#!/usr/bin/env bash
# Sim-only study: is it too few bottle places, or the model / training?  SmolVLA on sim episodes only, scored (g49 hand error,
# cm) on 40 held-out sim places inside the same region and on 50 training episodes. One seed, 8000 steps, state hidden 50 %,
# recording day 2026-12-18 only.  Runs: 50, 200, 1000 places with vision frozen; 200, 1000 with vision LoRA.
#
# READING, FIXED BEFORE THE RUNS: if the held-out error falls to about 1-2 cm with 1000 places, DATA (places) is the
# bottleneck; if it stays near 4 cm, the MODEL or the TRAINING is.
#
# usage: bash ${FT_ROOT:-/opt/ft}/sg2_1223/plan/chain_simonly.sh    log: plan/logs/chain_simonly.log, stop: sg2_1223/STOP
#   first records the missing episodes on the CPU (beside running trainings), then waits until chain_lc has logged done
set -uo pipefail
export GPU_LIMIT_MIB=23200
source ${FT_ROOT:-/opt/ft}/sg2_1223/plan/common.sh
GEN=$FT/data_simonly_1226
FAILED=()

echo "log: $LOGS/chain_simonly.log"
exec >> "$LOGS/chain_simonly.log" 2>&1
exec 8>"$PLAN/.simonly.lock"
flock -n 8 || { say "another chain_simonly is running"; exit 1; }
[ -e "$HERE/STOP" ] && { say "STOP file present: chain_simonly ends"; exit 98; }

if [ ! -e "$GEN/DONE" ]; then
    [ "$(free_gb)" -ge 50 ] || { say "not generated: $(free_gb) GB free, needs 50 (10 for this, the rest for the queued runs)"; exit 1; }
    say "record 390 sim episodes of 2026-12-18 on the CPU"
    cd ${WORK_ROOT:-/opt/workdir}/aiworker_robot_wt_sim-room
    CUDA_VISIBLE_DEVICES= nice -n 10 $HOME/miniforge3/envs/sim/bin/python "$PLAN/gen_cpu.py" --out "$GEN" \
        --name sg2_sim_bin_1218b --count 390 --seed 60000 --day 2026-12-18 --lerobot "$PY" \
        --teleop ${WORK_ROOT:-/opt/workdir}/robot_teleop --manifest "$FT/data_v5/exports/sg2_bin_v5_green.json" \
        --real "$FT/data_1223/lerobot/sg2_bin_1223_green" > "$LOGS/gen_simonly.log" 2>&1 &
    gen=$!
    while kill -0 "$gen" 2>/dev/null; do
        # the recording chunk has its own session: end our generator and its children on STOP
        if [ -e "$HERE/STOP" ]; then
            for p in $(pgrep -f "run\.py .*--out $GEN/episodes"); do kill "$p" 2>/dev/null; done
            kill "$gen" 2>/dev/null
            say "STOP file present: generation stopped"; exit 98
        fi
        sleep 30
    done
    wait "$gen" || { say "generation FAILED, see $LOGS/gen_simonly.log"; exit 1; }
    [ -e "$GEN/DONE" ] || { say "generation ended without DONE (format check), see $GEN/check.log"; exit 1; }
    say "generation done"
fi
cd "$FT"

say "chain_simonly waits for chain_lc to log done"
until [ "${FORCE:-0}" = 1 ] || [ "$(grep -a -o 'chain_lc \(waits\|done\)' "$LOGS/chain_lc.log" 2>/dev/null | tail -1)" = "chain_lc done" ]; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_simonly ends"; exit 98; }
    sleep 60
done
exec 9>"$PLAN/.chain.lock"
until flock -w 60 9; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain_simonly ends"; exit 98; }
done

[ -e "$PLAN/data/sg2_sim_all/meta/info.json" ] || [ "$(free_gb)" -ge 22 ] || { say "not built: $(free_gb) GB free, needs 22"; exit 1; }
built=$("$PY" "$PLAN/build_simonly.py") || { say "chain_simonly FAILED: cannot build the set or the episode lists"; exit 1; }
echo "$built"
mkdir -p "$PLAN/simonly"

# the guard of common.sh, once with the baseline's training script and once with the vision LoRA wrapper
eval "$(declare -f guarded | sed -e 's#^guarded#guarded_frozen#' -e 's#\$PLAN/train_plan\.py#$HERE/train_save_at.py#')"
eval "$(declare -f guarded | sed -e 's#^guarded#guarded_lora#' -e 's#train_plan\.py#train_lora.py#')"

# run_one KIND PLACES : KIND = frozen or lora
run_one() {
    local kind=$1 n=$2 name ckpt cfg out
    name=smolvla_sim${n}_${kind}
    ckpt=$PLAN/runs/$name/checkpoints/008000/pretrained_model
    cfg=$PLAN/configs/$name.json
    out=$PLAN/simonly/$name.json
    if ! has_weights "$ckpt"; then
        [ -e "$PLAN/runs/$name" ] && mv "$PLAN/runs/$name" "$PLAN/runs/$name.failed.$(date +%H%M%S)"
        [ "$(free_gb)" -ge 10 ] || { say "$name not started: $(free_gb) GB free, needs 10"; return 1; }
        "$PY" "$PLAN/build_plan.py" config "$name" 1 "$PLAN/data/sg2_sim_all" || return 1
        "$PY" -c "
import json
cfg = json.load(open('$cfg'))
cfg['dataset']['episodes'] = json.load(open('$PLAN/simonly_episodes.json'))['subsets']['$n']
json.dump(cfg, open('$cfg', 'w'), indent=2)" || return 1
        wait_gpu || { say "$name not started: GPU busy or STOP"; return 1; }
        say "train $name start ($(free_gb) GB free)"
        "guarded_$kind" "$name" "$cfg" 5 || return $?
        has_weights "$ckpt" || { say "$name: no checkpoint after training"; return 1; }
    fi
    [ -e "$out" ] && return 0
    wait_gpu || return 1
    timeout 40m "$PY" "$PLAN/eval_sim.py" "$ckpt" "$n" "$out" > "$LOGS/eval_$name.log" 2>&1 || { say "eval failed, see $LOGS/eval_$name.log"; return 1; }
    say "$(grep -a '^sim g49' "$LOGS/eval_$name.log")"
}

for run in "frozen 50" "frozen 200" "frozen 1000" "lora 200" "lora 1000"; do
    [ -e "$HERE/STOP" ] && { say "STOP file present: chain ends"; exit 98; }
    code=0; run_one $run || code=$?
    [ $code -eq 98 ] && { say "STOP file: chain ends"; exit 98; }
    [ $code -ne 0 ] && { say "$run FAILED (exit $code), see $LOGS"; FAILED+=("${run// /-}"); }
done

say "chain_simonly done (1-2 cm at 1000 places = data is the bottleneck, near 4 cm = model/training); failed: ${FAILED[*]:-none}"
grep -a 'sim g49' "$LOGS/chain_simonly.log" | tail -5
[ ${#FAILED[@]} -eq 0 ]
