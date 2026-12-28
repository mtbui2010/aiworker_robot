# Experiment scripts of the SG2 "bin the green bottle" policies

The scripts that built the training sets, trained, scored and probed the policies, copied from the training machine as they
were run. The story and the results are in the "AI Worker: train a policy" section of the
[Robot Framework Guide](https://mtbui2010.github.io/robot_agent/).

| Folder | Holds |
|---|---|
| `.` | the first training rounds and the pruning of old checkpoints |
| `sg2_v4/`, `sg2_v5/`, `sg2_v6/`, `sg2_aug/`, `sg2_all/` | earlier rounds, per data version |
| `sg2_1223/` | the 12-23 data: build, train, score |
| `sg2_1223/plan/` | the later variants (sim co-training, vision LoRA, relative actions, phases) and their queues |
| `sg2_1223/dissect/`, `sg2_1223/old_on_new/`, `sg2_1223/sim_eval_1226/` | diagnosis |
| `analysis/` | probes: swap, object position, grasp time |
| `real_1228/` | reading the logs of the real-robot runs |

## Run them

Set the folders first. Data, checkpoints and the Python environment are **not** in this repository.

```bash
export FT_ROOT=/path/to/ft          # datasets, runs, the lerobot env
export WORK_ROOT=/path/to/workdir   # this repository and its neighbours
```

These are records, not a package: most were run once, on one GPU of 24 GB, and were **not re-run after the copy**
(only the paths were changed, and the syntax checked).

## Training configs

The `*.json` files are the LeRobot training configs as run. JSON does not expand variables: replace `$FT_ROOT` and
`$WORK_ROOT` with your folders before use.
