#!/usr/bin/env bash
# usage: chain.sh JOBS   -- every model on both tests; finished episodes are skipped on a rerun
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
FT=${FT_ROOT:-/opt/ft}
RUNS=$FT/sg2_1223/plan/runs
export HANDOVER_SCENE=room MUJOCO_GL=egl HF_HOME=$FT/hf
for test in in out; do
  for model in smolvla_1223_s2 smolvla_e0_base_s2 smolvla_e1_real80_s2 smolvla_e2_pos_s2 \
               smolvla_e6_more_realbase_s2 smolvla_e9a_phase_real_s2; do
    dir=$RUNS/$model
    [ "$model" = smolvla_1223_s2 ] && dir=$FT/sg2_1223/runs/$model
    echo "== $(date +%T) $test $model"
    $HOME/miniforge3/envs/sim/bin/python "$HERE/run_eval.py" "$test" \
      --checkpoint "$dir/checkpoints/008000/pretrained_model" --name "$model" --condition as_run \
      --policy-python "$FT/lerobot05/bin/python" --out "$HERE/results_$test" --jobs "$1" \
      || echo "FAILED $test $model"
  done
done
echo "== $(date +%T) ALL DONE"
