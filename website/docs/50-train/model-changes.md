# Model changes

**Level: Internals.** For someone who trains the policy. Read [the pipeline](pipeline.md) first.

**In one sentence:** what we changed in the model and the training, how to run each change, and what it gave.

| You want | Go to |
|---|---|
| the words and how to read a number | [Words you need](#words-you-need), [How to read the numbers](#how-to-read-the-numbers) |
| all results at a glance | [Overview](#overview) |
| to run a change | [Before you run any change](#before-you-run-any-change), then its section |

Each change is explained from zero.

!!! note "Not run for this page"
    No command on this page was run while writing it. Numbers come from `<ft>/sg2_1223/results.md` and the training logs.
    `<ft>` is the training folder (`$FT_ROOT`).

## Words you need

<!-- no-code: glossary table -->

| Word | Meaning here |
|---|---|
| Policy | the trained network: camera images, joint values and a text in, arm commands out |
| SmolVLA | a small vision-language-action model (450 million parameters) that we fine-tune |
| VLM | the vision-language part of SmolVLA; it reads images and text; **frozen** in the base recipe |
| Expert | the second part of SmolVLA; it turns what the VLM saw into arm commands; **trained** |
| Frozen / trained | weights that stay as downloaded / weights that training changes |
| Chunk | the next 50 actions, predicted in one go (15 actions per second) |
| Action | 16 numbers: 7 joint angles and 1 gripper per arm |
| State | the 16 measured joint values when the policy is asked |
| State hiding | in 50% of training samples the state is replaced by its average, so the policy must look |
| Seed | the random start of a training run; two seeds give two different models from the same data |
| Held-out | recorded episodes that training never saw |

??? note "Details: the base recipe that every change is compared with"
    | Setting | Value |
    |---|---|
    | Start weights | `lerobot/smolvla_base` |
    | Data | 78 demos (51 of 12-18, 27 of 12-23), 14 more held out |
    | Batch / steps | 16 / 8000 |
    | Learning rate | 2.5e-5 peak |
    | Chunk | 50 |
    | State hidden | 50% |
    | Software | LeRobot 0.6.1, torch 2.10.0, Python 3.12, one 24 GB GPU |

## Before you run any change

=== "Idea"

    **In one line:** get the data, the Python environment, the scripts and the base config, then start a queue.

    <!-- no-diagram: a checklist, shown as tables -->

    | Need | How | Check |
    |---|---|---|
    | Datasets | [the data](data.md), then `build_1223.py` | `<ft>/data_1223/lerobot/sg2_1223_train` exists |
    | Python env | LeRobot 0.6.1 at `<ft>/lerobot05` | `<ft>/lerobot05/bin/python -c "import lerobot"` |
    | Scripts | copy `aiworker_robot/experiments/sg2_1223` to `<ft>/sg2_1223` | the paths in the scripts start at `$FT_ROOT` |
    | Base config | `<ft>/sg2_1223/smolvla_1223_s1.json` | every variant copies it |
    | Disk | at least 10 GB free; a SmolVLA checkpoint is about 0.9 GB | the queue refuses below 10 GB |
    | GPU | 24 GB; other jobs hold at most 7000 MiB | the queue waits up to 6 h |
    | Offline models | `HF_HOME=<ft>/hf`, `HF_HUB_OFFLINE=1` | download `smolvla_base` once before this |

    !!! warning "The template of the base config is read from the training folder"
        `make_configs.py` copies it from `<ft>/sg2_all/all_sd_smolvla_s1.json`. The repository holds that file in
        `experiments/sg2_all/`, so copy it to `<ft>/sg2_all/` too. Running from that copy is **not verified**.
        Each checkpoint's `train_config.json` holds the full settings of its run.

    The variants are driven by queue scripts. A queue writes the config, waits for the GPU, trains, scores and updates
    `results.md`. To stop it, create the file `<ft>/sg2_1223/STOP`. See [the queue and its guards](pipeline.md#the-training-queue-and-its-guards).

    In the step tables below, `python` means `<ft>/lerobot05/bin/python`, run inside `<ft>/sg2_1223/plan`.

    ```bash
    export FT_ROOT=<ft> WORK_ROOT=<workdir>
    bash $FT_ROOT/sg2_1223/plan/chain_fp32rel.sh     # fp32, relative and table-strip runs
    tail -f $FT_ROOT/sg2_1223/plan/logs/chain_fp32rel.log
    ```

    What you should see in the log (from the real run):

    ```text
    2026-12-27 19:03:25 train smolvla_fp32_real_s1 start (fp32 1, relative 0, seed 1001, all, 53 GB free)
    2026-12-27 20:09:18 train smolvla_fp32_real_s1 exit 0, peak GPU 8782 MiB, 52 GB free
    ```

    | Run type | Time per 8000 steps (our logs) |
    |---|---|
    | fp32 or relative | about 1 h 05 min |
    | vision LoRA | about 2 h 05 min to 2 h 20 min |

=== "Real code"

    ```python linenums="19" title="aiworker_robot/experiments/sg2_1223/make_configs.py, lines 19-24 (config: what a copy changes)"
    --8<-- "experiments/sg2_1223/make_configs.py:19:24"
    ```

=== "Config"

    Read, not run. The base config of seed 1. `$FT_ROOT` is the training folder.

    ```json linenums="132" title="aiworker_robot/experiments/sg2_1223/smolvla_1223_s1.json, lines 132-139 (seed, batch, steps)"
    --8<-- "experiments/sg2_1223/smolvla_1223_s1.json:132:139"
    ```

    ```json linenums="148" title="aiworker_robot/experiments/sg2_1223/smolvla_1223_s1.json, lines 148-165 (optimizer and schedule)"
    --8<-- "experiments/sg2_1223/smolvla_1223_s1.json:148:165"
    ```

## How to read the numbers

<!-- no-code: definitions of the measure -->

| Item | Meaning |
|---|---|
| Error | left-hand distance in cm between the predicted and the recorded grasp pose, asked 49 frames (3.3 s) before the grasp; lower is better |
| Old / new | 8 held-out episodes of 12-18 / 6 of 12-23 |
| Baseline for comparison | the average pose of the training set: 15.0 / 14.6 cm |
| Noise | gaps under about 0.5 cm are noise; 1-3 seeds |
| Offline | the robot did not move; this is not a success rate |

## Overview

<!-- no-code: summary table of the sections below -->

| Change | Seeds | Old | New | Compare with (old / new) | Verdict |
|---|---|---|---|---|---|
| baseline | 3 | 3.8 | 4.9 | - | - |
| phase weighting | 3 | 4.1 | 4.9 | 3.8 / 4.9 | no gain |
| vision LoRA rank 16 | 2 | 3.1 | 4.2 | 3.8 / 4.9 | small gain, near noise |
| vision LoRA 16 + sim | 2 | 3.6 | 3.8 | 3.1 / 4.2 (no sim) | mixed |
| vision LoRA rank 64 | 2 | 4.0 | 5.1 | 3.8 / 4.9 | no gain |
| vision + expert LoRA 64 | 2 | 3.7 | 5.8 | 4.0 / 5.1 (vision 64) | worse on new |
| train the connector | 2 | 4.0 | 7.0 | 3.8 / 4.9 | worse |
| fp32 expert | 3 | 3.9 | 4.9 | 3.8 / 4.9 | no change |
| relative actions | 3 | 5.3 | 5.1 | 3.9 / 4.9 (fp32) | worse at familiar places |

The ledger `docs/vla_lessons.md` quotes the baseline as 3.6 / 4.7 (first two seeds). This table uses all three.

## Phase weighting

=== "Idea"

    **In one line:** most frames are easy travel; the grasp and the handover are short and hard, so show them more often.

    <!-- no-diagram: a sampling window, shown as a table -->

    | Item | Value |
    |---|---|
    | Window | 60 frames before to 15 frames after the event (4 s to 1 s at 15 fps) |
    | Weight | grasp 3, handover 2, everything else 1 |
    | What changes | only which frames are drawn; the model is the same |

    | Step | Command | You should see |
    |---|---|---|
    | 1. weights | `python build_phase.py <train set> weights.npy` | `phase weights: N episodes, N frames, weight 3: N, weight 2: N` (Expected, from the code) |
    | 2. train | `PLAN_PHASE_WEIGHTS=weights.npy python train_e9.py --config_path=<config>` | `[plan] step N: weighted-frame share X` |
    | all at once | `bash $FT_ROOT/sg2_1223/plan/chain_e9.sh` | rows `e9a-phase-real` in `results.md` |

    | Run | Old | New |
    |---|---|---|
    | SmolVLA, weighted (3 seeds) | 4.1 | 4.9 |
    | SmolVLA, not weighted | 3.8 | 4.9 |
    | ACT, weighted (2 seeds) | 3.8 | 4.1 |
    | ACT, not weighted (3 seeds) | 3.6 | 4.2 |

    **Result: no gain.** The ledger says do not propose it again.

=== "Real code"

    ```python linenums="18" title="aiworker_robot/experiments/sg2_1223/plan/build_phase.py, lines 18-29"
    --8<-- "experiments/sg2_1223/plan/build_phase.py:18:29"
    ```

## Vision and expert LoRA

=== "Idea"

    **In one line:** keep the big layers frozen and train two small tables beside them.

    ??? note "Details: what LoRA is"
        A layer of the network is a big table of numbers `W`. Fully training it needs much GPU memory and can
        damage what it already knows. LoRA keeps `W` frozen and adds two small tables beside it: `down` squeezes the input to a few
        numbers (the **rank**, here 16), and `up` expands them again. The layer output is `W x + up(down(x))`. Only `down` and `up`
        are trained. `up` starts at zero, so training starts exactly from the original model.

    ![LoRA: the frozen layer plus a small trained side path](img/exp-08-lora.svg)

    | Variant | What is trained | Old / new (cm) | Verdict |
    |---|---|---|---|
    | vision LoRA 16 | 48 vision attention layers, 1,179,648 adapter numbers, plus the usual expert | 3.1 / 4.2 | small gain |
    | vision LoRA 64 | same, bigger | 4.0 / 5.1 | do not go larger on 78 demos |
    | + expert LoRA 64 | expert base frozen, adapters only | 3.7 / 5.8 | the expert needs full training |

    The `recomputed` wrapper is **gradient checkpointing**: layer results are computed again in the backward pass instead of
    stored. It trades time for GPU memory (the ledger reports 23.8 GB down to 9 GB).

    | Step | Command | You should see |
    |---|---|---|
    | rank 16 queue | `bash $FT_ROOT/sg2_1223/plan/chain_lora.sh` | `[lora] 48 vision modules (...), rank 16, 1179648 adapter parameters` |
    | trainable part | same log | `[lora] trainable parameters: {'expert_and_projections': 99880992, 'vision_lora': 1179648}` |
    | rank 64 queue | `bash $FT_ROOT/sg2_1223/plan/chain_lora64.sh` | the rank is taken from `LORA_RANK=64` |
    | score | done by the queue with `eval_lora.py` | rows `lora-real`, `lora-sim` |

    !!! warning "Trap: a loader can drop the adapters silently"
        A loader that does not call `lora.install()` ignores the adapter keys and runs the base model. Nothing fails.
        Scoring code must attach the same rank. A rank other than 16 must be set again at load time.

    **Before serving a LoRA model.** The served checkpoints `sg2-top04-lora` and `sg2-top05-lora-sim` are **merged** copies:
    for each adapted layer `W_new = W + up x down`, so the file has plain weight names and no adapter keys (checked: 0 adapter
    keys, against 96 in the training checkpoint). The script that made these copies is **not in the repository**, and whether the
    merged model scores the same as the adapter model is **not verified**.

    ??? note "Details: the connector experiment"
        The connector passes VLM features to the expert. `connector.py` trains it in float32 and leaves the rest of the VLM frozen.
        Queue: `chain_connector.sh`. Result 4.0 / 7.0 cm against 3.8 / 4.9: worse. A lower learning rate was not tried.

    | If it fails | Cause | Fix |
    |---|---|---|
    | `guard: GPU memory ... >= 23200` | the whole GPU is full, often by another process | free the GPU, start the queue again (finished runs are skipped) |
    | `guard: RAM available ... < 5000` | other programs use the RAM | keep 15 GB free; run one model process at a time |
    | the score equals the base model | adapters not installed at load | use `eval_lora.py`, not `eval_1223.py` |

=== "Real code"

    ```python linenums="15" title="aiworker_robot/experiments/sg2_1223/plan/lora.py, lines 15-23 (one adapter)"
    --8<-- "experiments/sg2_1223/plan/lora.py:15:23"
    ```

    ```python linenums="36" title="aiworker_robot/experiments/sg2_1223/plan/lora.py, lines 36-48 (attach to the vision attention)"
    --8<-- "experiments/sg2_1223/plan/lora.py:36:48"
    ```

## fp32 expert

=== "Idea"

    **In one line:** train the expert with 32-bit numbers, so that very small training steps are not lost.

    <!-- no-diagram: one number format against another, shown as a table -->

    ??? note "Details: why 16 bits lose a training step"
        A number can be stored with 16 bits (`bfloat16`, about 3 digits) or 32 bits (`float32`, about 7 digits).
        The downloaded expert loads as bfloat16. A training step is very small, and in 3 digits `1.00 + 0.0001` stays `1.00`.
        So the expert is cast to float32 before training and before loading. The VLM stays bfloat16.

    | Item | bfloat16 | float32 |
    |---|---|---|
    | Expert parameters | 98,245,840 | 98,245,840 |
    | Weight names in the file | standard | standard |
    | Old / new (cm, 3 seeds) | 3.8 / 4.9 | 3.9 / 4.9 |

    | Step | Command | You should see |
    |---|---|---|
    | config | `python config_fp32rel.py smolvla_fp32_real_s1 1001 all 8000` | `plan/configs/smolvla_fp32_real_s1.json` |
    | train | `FP32=1 REL=0 STATE_DROP_P=0.5 SAVE_STEPS=8000 python train_fp32rel.py --config_path=<that file>` | `[fp32] expert cast to float32: 98245840 parameters` |
    | check | same log | `[fp32rel] FP32=1 REL=0 trainable by dtype: {'torch.float32': ...}` |

    **Result: no change** at this data size.

    !!! warning "Serving does not keep float32"
        vlaserve loads this expert as bfloat16, not as it was scored. On 24 held-out moments of the relative model, keeping
        float32 gave the same numbers to the printed digit (`docs/vla_bin.md`).

=== "Real code"

    ```python linenums="30" title="aiworker_robot/experiments/sg2_1223/plan/fp32rel.py, lines 30-36 (install_fp32)"
    --8<-- "experiments/sg2_1223/plan/fp32rel.py:30:36"
    ```

## Relative actions

=== "Idea"

    **In one line:** predict "move this far from where you are" instead of the target angle.

    **What it is.** An **absolute** action is the target joint angle itself. A **relative** action is the target minus the joint
    angle at the start of the chunk: "move this far from where you are". Before the command goes to the arm, the current angle is
    added back. Grippers stay absolute.

    ![Relative actions: subtract the state for training, add it back before the arm](img/exp-08-relative.svg)

    | Example, one joint | Value (rad) |
    |---|---|
    | joint now | 0.70 |
    | target 1 s later | 0.55 |
    | absolute action | 0.55 |
    | relative action | -0.15 |

    The normaliser also needs new statistics, computed on the differences.

    State hiding moves too. If the dataset hid the state first, the subtraction would use a wrong state. So the hiding happens
    **after** the subtraction.

    | Step | Command | You should see |
    |---|---|---|
    | config | `python config_fp32rel.py smolvla_rel_real_s1 1001 all 8000` | the config file |
    | train | `FP32=1 REL=1 STATE_DROP_P=0.5 SAVE_STEPS=8000 python train_fp32rel.py --config_path=<file>` | `[rel] relative joints, absolute grippers; state hidden 0.50 after the conversion; action std [...]` |
    | check the saved form | `python check_fp32rel.py served <checkpoint>` | a line starting `served` |
    | score | the queue uses `eval_fp32rel.py` | rows `rel-real` |

    The checkpoint saves the conversion in its `policy_postprocessor.json` (`absolute_actions_processor`), so it returns absolute
    joints when LeRobot's processors run. No extra file is needed for this kind.

    | Run | Seeds | Old, grasp | New, grasp | Old / new, 10 frames before handover |
    |---|---|---|---|---|
    | absolute (fp32) | 3 | 3.9 | 4.9 | 2.5 / 3.6 |
    | relative, state hidden 50% | 3 | 5.3 | 5.1 | 1.7 / 3.2 |
    | relative, state hidden 20% | 1 | 4.6 | 4.9 | 1.9 / 3.3 |

    **Result:** relative helps the handover and hurts the grasp at familiar places.

    | If it fails | Cause | Fix |
    |---|---|---|
    | assert `the dataset still hides the state` | `STATE_DROP_P` handled twice | start through `train_fp32rel.py`, which sets it to 0 for the dataset |
    | assert `a trainable weight is not float32` | `FP32=1` missing for a relative run | set `FP32=1 REL=1` together |
    | served actions look like small numbers near 0 | the loader skipped the postprocessor | load through LeRobot's processors (vlaserve does) |

=== "Real code"

    ```python linenums="61" title="aiworker_robot/experiments/sg2_1223/plan/fp32rel.py, lines 61-66 (add_steps)"
    --8<-- "experiments/sg2_1223/plan/fp32rel.py:61:66"
    ```

    ```python linenums="46" title="aiworker_robot/experiments/sg2_1223/plan/train_fp32rel.py, lines 46-59 (statistics and steps)"
    --8<-- "experiments/sg2_1223/plan/train_fp32rel.py:46:59"
    ```

## Table strip removal

=== "Idea"

    **In one line:** hide one strip of bottle places in training, then score on it.

    **Question:** which action type works at bottle places the policy never saw?

    **Method.** The 15 training episodes with the bottle furthest to one side are removed. The model trains on the rest and is
    scored on the removed 15.

    ![Remove a strip of demos, train on the rest, score on the strip](img/exp-08-strip.svg)

    | Step | Command |
    |---|---|
    | pick the strip (once) | `python strip.py show` prints the places; `python strip.py` writes `strip_episodes.json` |
    | config without the strip | `python config_fp32rel.py smolvla_strip_rel_s1 1001 strip 8000` |
    | all runs | part of `chain_fp32rel.sh` (rows `strip-abs`, `strip-rel`) |

    | Run (scored on the 15 strip episodes) | Seeds | Error |
    |---|---|---|
    | absolute | 2 | 10.9 cm |
    | relative, hidden 50% | 2 | 6.8 cm |
    | relative, hidden 20% | 1 | 7.3 cm |
    | always guess the average pose | - | 23.3 cm |

    - Relative is better at unseen places. This is why both types are kept.
    - A fixed rule chose 50% hiding over 20% (status log, 2026-12-28).

=== "Real code"

    ```python linenums="55" title="aiworker_robot/experiments/sg2_1223/plan/strip.py, lines 55-61"
    --8<-- "experiments/sg2_1223/plan/strip.py:55:61"
    ```

## Two models mixed by phase

=== "Idea"

    **In one line:** relative at the grasp and the handover, absolute elsewhere.

    The skill `vla_bin_mix` asks one
    of two served models, chosen by the **phase** (which part of the task the arms are in). The phase is worked out from joint and
    gripper values only.

    ![The joint states give the phase, the phase picks the model](img/exp-08-two-models.svg)

    | Phase | Ends when | Model (default) |
    |---|---|---|
    | start | left hand is 10 cm from its start | absolute |
    | grasp | left gripper closes (above 0.534 rad) | relative |
    | carry | right hand is 10 cm from where it waited | absolute |
    | handover | right gripper closes (above 0.551 rad) | relative |
    | after | end of run | absolute |

    | Check before the robot | Command | Our result |
    |---|---|---|
    | the skill finds the same phases as the training code | `tools/check_vla_mix.py`, part `phases` | 92 episodes, 34974 frames, 0 differ |
    | both models on 12 grasp and 12 handover moments | part `policies` | absolute 2.9 / 3.3 cm, relative 3.1 / 2.8 cm (grasp / handover) |

    !!! note "Mistake found: the right arm's waiting pose is not its start pose"
        In all 78 training demos the right arm moves to a ready pose before the left grasp.
        So the handover phase is measured from where the hand was when the left gripper closed.

    On the robot (2026-12-28): 8 of 10 counted runs did the full task, 1 more unclear. **An AI agent labelled the outcomes from
    images, not a person.** Too few runs to rank models. How to run it: [real robot](real-robot.md#two-policies-in-one-run-vla_bin_mix).

=== "Real code"

    ```python linenums="97" title="aiworker_robot/aiworker_robot/skills/vla_bin_mix.py, lines 97-105 (act)"
    --8<-- "aiworker_robot/skills/vla_bin_mix.py:97:105"
    ```

## One model that reports its own representation

=== "Idea"

    **In one line:** one model predicts the joints plus two flags that say how to read them.

    Two models need two loads and a hand-written rule. So one model predicts 18 values instead of 16. The extra two,
    `left_relative` and `right_relative`, say how to read its chunk. At run time the server averages each flag over the chunk and
    picks one reading.

    ![The model predicts joints and flags, the server converts them](img/exp-08-flags.svg)

    | Attempt | How the choice is made | Old | New | 10 frames before handover, old / new |
    |---|---|---|---|---|
    | text in the task prompt (1 seed) | rule at run time | 3.4 | 4.7 | 1.9 / 3.5 |
    | flags from the model (1 seed) | the model | 4.3 | 4.4 | 1.9 / 2.8 |

    The flags matched the training rule in 94-100% of held-out decisions, by phase (`<ft>/sg2_1223/eval`).

    | Step | Command | You should see |
    |---|---|---|
    | 1. label frames | `python phase.py prepare <name> all` | `[phase] <name>: N episodes, frames per phase {...}` |
    | 2. train | `LORA=0 PHASE_FILE=plan/phase_data/<name>.json STATE_DROP_P=0.5 SAVE_STEPS=8000 python train_self.py --config_path=<file>` | `[self] action dimensions 18 (...)` |
    | or the queue | `bash $FT_ROOT/sg2_1223/plan/chain_self.sh` | row `phase-self` |
    | 3. keep the labels | copy `<name>.json` to `<checkpoint>/phase.json` | the file is there |
    | 4. make the served folder | `python serve_phase_self.py <checkpoint> <ft>/sg2_1223/plan/serve/phase_self_s1` | `[serve] <checkpoint> -> <folder>` |

=== "Real code"

    ```python linenums="26" title="aiworker_robot/experiments/sg2_1223/plan/phase_self.py, lines 26-37"
    --8<-- "experiments/sg2_1223/plan/phase_self.py:26:37"
    ```

## Served through `action_decode.json`

=== "Idea"

    **In one line:** a file next to the checkpoint tells vlaserve how to turn the raw output into joints.

    <!-- no-diagram: the keys of one file, shown as a table -->

    Clients see only joints.

    | Key | Holds |
    |---|---|
    | `kind` | `flagged_relative` |
    | `joint_dim` | 16 |
    | `mean`, `std` | one row each for absolute, left relative, right relative |
    | `state_mask` | 1 where the current joint value is added back |

    A wrong or unknown description is refused, so raw numbers never reach the robot.

    - The strip test of the flag model was stopped by the GPU memory guard and restarted: no result found.
    - **On the robot:** run logs show 6 runs with this model on 2026-12-28 (5 ended on the release rule, 1 stopped by a person).
      They have **no outcome labels**, so nothing can be said about success. The alias description still says "not tried".

=== "Real code"

    The second block is copied by hand from the sibling repository vlaserve; `make ci` does not check it.

    ```python linenums="21" title="aiworker_robot/experiments/sg2_1223/plan/serve_phase_self.py, lines 21-23"
    --8<-- "experiments/sg2_1223/plan/serve_phase_self.py:21:23"
    ```

    ```python linenums="40" title="vlaserve/vlaserve/decode.py, lines 40-45 (ActionDecode)"
        def __call__(self, actions: np.ndarray, state: np.ndarray) -> np.ndarray:
            """(H, raw_dim) raw output and the (joint_dim,) current state -> (H, joint_dim) absolute joints."""
            flags = actions[:, self.joint_dim:].mean(0)
            row = int(flags.argmax()) + 1 if flags.max() > 0 else 0
            joints = actions[:, :self.joint_dim] * self.std[row] + self.mean[row]
            return (joints + state * self.state_mask[row]).astype(np.float32)
    ```

## Runs on 119 episodes

=== "Idea"

    **In one line:** the same recipe on 119 episodes; one run is scored, the queue is still running.

    <!-- no-diagram: a status table and the commands -->

    Data: 78 demos plus 41 episodes recorded from policy runs (see [the data](data.md)). Each run has vision LoRA 16, fp32
    expert, state hidden 50%, 8000 steps.

    | Kind | Seeds planned | Status on 2026-12-29 |
    |---|---|---|
    | absolute | 2 | seed 1001 scored; seed 1002 not started |
    | relative | 2 | seed 1001 training now, no result yet |
    | flag model | 2 | not started |

    | Run | cm: old / new day | Seeds |
    |---|---|---|
    | absolute, 119 episodes | 2.9 / 4.0 | 1 |
    | for comparison: absolute, 78 demos, vision LoRA 16 | 3.1 / 4.2 | 2 |

    The gap is under the noise (about 0.5 cm), with one seed: no gain is shown. The comparison run also differs in the
    expert's number type (fp32 here).

    | Step | Command | Check |
    |---|---|---|
    | build the set and train | `systemd-run --user --unit=chain-p119 bash $FT_ROOT/sg2_1223/plan/run_p119.sh` | keeps running after you log out |
    | watch | `tail -f $FT_ROOT/sg2_1223/plan/logs/chain_p119.log` | `p119 abs smoke ok`, then `train ... start` |
    | stop | create `$FT_ROOT/sg2_1223/STOP` | `STOP file: chain ends` |

    The queue first runs a 60-step **smoke test** (a tiny run that only proves the code works) for each kind.

    This is also the first try of vision LoRA with relative actions. An earlier attempt (2026-12-28) ended as `smoke FAILED` after
    waiting for a busy GPU; no training log of it exists.

=== "Real code"

    ```bash linenums="9" title="aiworker_robot/experiments/sg2_1223/plan/run_p119.sh, lines 9-15 (build the set, then the queue)"
    --8<-- "experiments/sg2_1223/plan/run_p119.sh:9:15"
    ```

## Sources and status

<!-- no-code: sources list -->

Files read, under `experiments/sg2_1223/`: `make_configs.py`, `smolvla_1223_s1.json`, `plan/build_phase.py`,
`plan/lora.py`, `plan/connector.py`, `plan/fp32rel.py`, `plan/train_fp32rel.py`, `plan/strip.py`, `plan/phase_self.py`,
`plan/serve_phase_self.py`, `plan/run_p119.sh`. Also `aiworker_robot/skills/vla_bin_mix.py`, `docs/vla_lessons.md`,
`docs/vla_bin.md` and, from the sibling repository vlaserve, `vlaserve/decode.py`.

- **Not run:** every command on this page.
- **Not verified:** the gaps named in the sections above (merged LoRA copies, the template of the base config).
- **No result yet:** the runs on 119 episodes, except absolute seed 1001.
