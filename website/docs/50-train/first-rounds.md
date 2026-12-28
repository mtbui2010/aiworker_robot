# The first training rounds (pi0.5, SmolVLA, ACT)

**Level: Understand.** For someone repeating or judging the training. Read [Pipeline](pipeline.md) and [Data](data.md) first.

**In one sentence:** eleven rounds show which changes helped a policy aim at the bottle, scored offline.

Eleven rounds, 2026-12-16 to 12-22. Each has its question, hypothesis, change, command, run time, result, reason and
reproduction steps. All scores are **offline**: computed on recorded demos, the robot does not move.

![Five steps: pi0.5 on v3 and v4, new data v5, three policies, hide the joint state, merge v4 and v5](img/exp-05-rounds.svg)

!!! note "About the commands"
    The scripts were copied into `experiments/` from the training PC and **not re-run after the copy**. No command on this
    page was run while writing it. A line marked "reconstructed" was not recorded at the time. The "hypothesis" lines
    state what each run was set up to test, read from the scripts and notes.

## Words used here

<!-- no-code: glossary of words, nothing to run -->

| Word | Meaning |
|---|---|
| policy | the trained network: camera images, joint state and a sentence in, joint targets out |
| pi0.5, SmolVLA, ACT | three kinds of policy. pi0.5 and SmolVLA also read the sentence (vision-language-action, VLA) |
| chunk | one predicted sequence of 50 future actions (3.3 s at 15 frames per second) |
| step | one weight update. A **checkpoint** is the weights saved at a step |
| batch | samples used in one step |
| frozen | a part of the network that is not trained |
| LoRA | a small set of added trainable weights on top of frozen ones |
| episode, demo | one recorded run of the task |
| held out, validation | episodes never trained on, used for scoring |
| eval loss | training loss on held-out episodes; comparable only inside one data set and model family |
| seed | the random start number of one training |
| probe | a script that asks a trained policy about recorded moments |

## Before the first round

=== "Idea"

    **In one line:** set two folder variables, copy the scripts, install the packages.

    <!-- no-diagram: the table lists what is needed -->

    You need the demos, one GPU PC and the training folder. Recording and export are on [Dashboard and demos](../30-software/dashboard-and-demos.md),
    [Data](data.md) and [Pipeline](pipeline.md).

    | Need | What was used | Note |
    |---|---|---|
    | GPU | NVIDIA RTX PRO 5000 Blackwell (laptop), 24 GB | ACT needs about 9 GB, SmolVLA 8 GB, pi0.5 17-20 GB |
    | Python | 3.12.16 | |
    | packages | lerobot 0.6.1, torch 2.10.0, torchvision 0.25.0, torchcodec 0.10.0, transformers 5.5.4, peft 0.22.0, av 15.1.0 | versions read from the environment |
    | system | Ubuntu with `systemd` user services, `nvidia-smi` | the guard scripts use both |
    | disk | base models and cache 42 GB; data sets 1-6 GB each; a SmolVLA checkpoint about 1.3 GB; all runs together 122 GB | |

    **Why:** every script finds data, checkpoints and Python through two variables.

    ```bash
    export FT_ROOT=<ft>          # the training folder: datasets, runs, the Python environment
    export WORK_ROOT=<workdir>   # holds aiworker_robot, robot_teleop and the raw recordings
    cp -r "$WORK_ROOT/aiworker_robot/experiments/." "$FT_ROOT/"   # the scripts expect to live in $FT_ROOT
    mkdir -p "$FT_ROOT"/{logs,runs,hf}
    # the training configs (*.json) hold the words $FT_ROOT and $WORK_ROOT: write your folders into the copies
    for f in "$FT_ROOT"/sg2_*/*.json; do sed -i "s|\$FT_ROOT|$FT_ROOT|g; s|\$WORK_ROOT|$WORK_ROOT|g" "$f"; done
    ```

    The `*.json` files are the LeRobot training configs **as run** (`experiments/README.md`).

    **Check:** `ls $FT_ROOT` shows `sg2_aug sg2_v4 sg2_v5 sg2_v6 sg2_all sg2_1223 analysis`.

    **Why:** the training scripts call `$FT_ROOT/lerobot05/bin/python`. The exact install commands were **not recorded**.
    This is the reconstructed form:

    ```bash
    python3.12 -m venv "$FT_ROOT/lerobot05"
    "$FT_ROOT/lerobot05/bin/pip" install torch==2.10.0 torchvision==0.25.0 --index-url https://download.pytorch.org/whl/cu128
    "$FT_ROOT/lerobot05/bin/pip" install "lerobot[pi,smolvla]==0.6.1" peft==0.22.0
    HF_HOME="$FT_ROOT/hf" "$FT_ROOT/lerobot05/bin/hf" download lerobot/pi05_base
    HF_HOME="$FT_ROOT/hf" "$FT_ROOT/lerobot05/bin/hf" download lerobot/smolvla_base
    HF_HOME="$FT_ROOT/hf" "$FT_ROOT/lerobot05/bin/hf" download HuggingFaceTB/SmolVLM2-500M-Video-Instruct
    HF_HOME="$FT_ROOT/hf" "$FT_ROOT/lerobot05/bin/hf" download google/paligemma-3b-pt-224   # gated: accept its licence, then `hf auth login`
    ```

    **Check:** `"$FT_ROOT/lerobot05/bin/lerobot-train" --help` prints the options. The training scripts then run offline
    (`HF_HUB_OFFLINE=1`).

    | Symptom | Cause | Fix |
    |---|---|---|
    | a model is "not found" during training | offline mode and the model is not in `$FT_ROOT/hf` | download it first |
    | a path with `$FT_ROOT` fails | the variable is not set in this shell | export both variables again |
    | a long run dies when the terminal closes | it is a child of the terminal | start it with `systemd-run --user --unit=<name> bash <script>` |

=== "Real code"

    ```bash linenums="1" title="aiworker_robot/experiments/sg2_aug/train.sh, lines 1-5 (train one config, offline)"
    --8<-- "experiments/sg2_aug/train.sh:1:5"
    ```

## The data versions

=== "Idea"

    **In one line:** four data sets; the v5 held-out demos stay fixed.

    <!-- no-diagram: the table shows it -->

    | Set | Demos | What it holds | Median length | Still frames |
    |---|---|---|---|---|
    | v3 | 40 | recorded 12-14 and 12-15, prompt `bin the bottle` | 39.0 s | not checked |
    | v4 | 98 | 39 of v3 + 59 of 12-17 | 33.5 s | 19.1 % |
    | v5 ("v5 green") | 59 | demos of 12-18, one start pose, green bottle; 51 train, 8 held out | 25.0 s | 12.7 % |
    | all | 149 | 98 of v4 + 51 of v5 (the 8 held out are left out) | 30.4 s | cut: 1.7 % (v4), 0.4 % (v5) |

    Source: `datasets.json` of the training report, computed from the datasets.
    "v6" and "v7" are **not data versions**. They are training recipes on the v5 data (round 5).

    The v5 split is fixed, so later rounds can be compared:

    ??? note "Details: with your own recordings"
        The episode numbers, the counts (59, 8 held out), the folder names and the prompt are written into the scripts.
        For another data set, edit `VAL`, `N` and `DATA` in the `make_configs.py` files and `probe_ckpt.py`.
        Sets are expected at `$FT_ROOT/data_v4/lerobot/sg2_bin_v4`, `$FT_ROOT/data_v5/lerobot/sg2_bin_v5_green` and so on.
        The export manifests of v3, v4 and v5 are **not** in the repository. The committed configs expect v3 at
        `$WORK_ROOT/aiworker_data/vla_data/lerobot/sg2_bin_v3`.

=== "Real code"

    ```python linenums="14" title="aiworker_robot/experiments/sg2_v5/make_configs.py, lines 14-15 (the fixed split)"
    --8<-- "experiments/sg2_v5/make_configs.py:14:15"
    ```

## How to read the numbers

<!-- no-code: definitions of the measures; the probe code is on the Diagnosis page -->

| Word | Meaning | Value on the 8 held-out demos of v5 |
|---|---|---|
| grasp error | mean error of the 7 left-arm joints, asked 49 frames (3.3 s) before the grasp | lower is better |
| guess the mean | always answer the mean grasp pose of the training demos | 0.101 rad |
| line on the bottle | straight line: bottle position in the image to grasp pose | 0.045 rad |
| floor | recorded action against the recorded grasp pose | 0.050 rad |
| joint-state swap | put another demo's joint state in; how far the answer moves | the two recorded poses differ by 0.155 rad |
| camera swap | the same with all three cameras | |

Source: `<ft>/analysis/out/grasp_a49_*.json`. Gaps under about 0.01 rad are noise (8 demos).
Rounds 1-4 had no grasp measure yet. Why it matters: [Diagnosis](diagnosis.md).

## Round 1: does image augmentation help? (v3)

=== "Idea"

    **In one line:** augmentation showed no effect on eval loss.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | Do random colour and brightness changes help pi0.5 learn from 40 demos? |
    | Hypothesis | with few demos, changed images reduce overfitting (learning the demos by heart) |
    | Changed | augmentation on / off. pi0.5, vision and language frozen, batch 8, 10000 steps |
    | Data | v3: 32 train, 8 eval demos (both grasp styles, both recording days) |
    | Time | 2026-12-16 17:26 to 12-17 06:22; about 43 min per 1000 steps, about 7 h per run |

    **Why:** the two configs differ only in augmentation. Both are in the repository.

    ```bash
    bash "$FT_ROOT/sg2_aug/train.sh" pi05_sg2_bin_v3_aug     # log: $FT_ROOT/logs/pi05_sg2_bin_v3_aug.log
    bash "$FT_ROOT/sg2_aug/train.sh" pi05_sg2_bin_v3_noaug
    grep eval_loss "$FT_ROOT"/logs/pi05_sg2_bin_v3_*.log
    ```

    The `make_configs.py` of `sg2_aug`, `sg2_v4` and `sg2_v5` wrote these files from the saved config of one earlier run
    (`pi05_sg2_bin_v3`, not in the repository). You do not need to run them.

    **What you should see** (the augmented log):

    ```text
    step 1000: eval_loss=0.0769
    step 3000: eval_loss=0.0732
    step 10000: eval_loss=0.0855
    ```

    | Step | augmented | not augmented |
    |---|---|---|
    | 1000 | 0.0769 | 0.0765 |
    | 3000 (best) | **0.0732** | **0.0732** |
    | 8000 | 0.0827 | 0.0831 |
    | 10000 | 0.0855 | not logged |

    - **Why we think so:** eval loss rises after step 3000 while training goes on: overfitting (measured). The two runs are
      equal, so augmentation showed no effect **on eval loss**.
    - **Mistake:** eval loss was the only measure. It cannot say if the arm aims at the bottle.
    - Rotation and shift stay off: the bottle must stay where the joint angles expect it.

    ??? note "Details: queue and server alias"
        `bash $FT_ROOT/sg2_aug/run_all.sh` runs both and then `add_alias.py`, which adds the best checkpoint to
        `~/.config/vlaserve/models.yaml` (alias `sg2-bin-aug`, step 3000, loss 0.0732).

=== "Real code"

    ```python linenums="12" title="aiworker_robot/experiments/sg2_aug/make_configs.py, lines 12-18 (config of both runs)"
    --8<-- "experiments/sg2_aug/make_configs.py:12:18"
    ```

=== "Config"

    Read, not run.

    ```json linenums="48" title="aiworker_robot/experiments/sg2_aug/pi05_sg2_bin_v3_aug.json, lines 48-62 (augmentation on, first part)"
    --8<-- "experiments/sg2_aug/pi05_sg2_bin_v3_aug.json:48:62"
    ```

    ```json linenums="253" title="aiworker_robot/experiments/sg2_aug/pi05_sg2_bin_v3_aug.json, lines 253-260 (batch and steps)"
    --8<-- "experiments/sg2_aug/pi05_sg2_bin_v3_aug.json:253:260"
    ```

## Round 2: does the path to the robot work? (v3)

<!-- no-code: the measurement is recorded in docs/vla_bin.md; the replay script of this round is not in experiments/ -->

| | |
|---|---|
| Question | Does policy server to `vla_bin` to arms work? |
| Hypothesis | a checkpoint trained on demos can be replayed on the robot at the recording rate (15 Hz) |
| Changed | the v3 checkpoint connected to the robot |
| Command | serve the checkpoint, then the skill `vla_bin` ([Pipeline](pipeline.md), "Serve and run") |
| Time | 2026-12-16; duration not recorded |

| Measured | Value |
|---|---|
| first version (through the motion service) | only 1.6 commands per second; the arms barely moved |
| after the fix: one `JointTrajectory` point per arm at 15 Hz, straight to the controller | runs |
| replay of 12 frames of 3 **trained** demos | error 0.050 rad (0.086 rad if the arm did not move) |
| server time per chunk | 195 ms |

- **Why we think so:** the replay error is well under "do not move", so the path carries the policy's answer.
- **To reproduce:** dry run first (`execute=False`), a person at the E-STOP. See [Real robot](real-robot.md).
- **Mistake:** no file records which run put the bottle in the box.

Source: `aiworker_robot/docs/vla_bin.md`, measured 2026-12-16.
Robot setup: [AI Worker demo](https://mtbui2010.github.io/robot_agent/60-demos/aiworker-robot/).

??? note "Details: what was not measured"
    Success rate on the robot was not measured in this round.
    The run logs say why a run stopped, not whether the bottle went into the box.

## Round 3: do more demos help? (v4)

=== "Idea"

    **In one line:** lower eval loss, but two things changed, so no conclusion.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | Do 59 more demos (12-17) help pi0.5? |
    | Hypothesis | more demos lower the eval loss |
    | Changed | data v3 to v4, **and** batch 8 to 16 |
    | Data | 98 episodes: 82 train, 16 eval |
    | Time | 12-17 17:00 to 23:11: 6 h 11 min for 4000 steps of batch 16 |

    ```bash
    bash "$FT_ROOT/sg2_v4/train.sh" smoke_sg2_v4_b16          # 10 steps: does batch 16 fit in the GPU?
    bash "$FT_ROOT/sg2_v4/train.sh" pi05_sg2_bin_v4_aug_b16   # log: $FT_ROOT/logs/pi05_sg2_bin_v4_aug_b16.log
    ```

    | Step (batch 16) | 500 | 1500 | 2500 | 3500 | 4000 |
    |---|---|---|---|---|---|
    | eval loss | 0.0837 | 0.0722 | 0.0697 | **0.0678** | 0.0682 |

    - **Result:** best 0.0678 at step 3500 (v3: 0.0732).
    - **Why we do not conclude:** "v4 is better" is only assumed.
    - **Mistake:** two things changed, and the eval set changed too: the two losses cannot be compared.

    ??? note "Details: the first look at whether v4 uses the image"
        Images of 7 real runs (12-18) were edited and the served v4 policy was asked again with the same seed
        (`analysis/probe.py`). A white label on the bottle changed the arm action by at most 0.0057 rad. Moving the bottle by up
        to 80 px: 0.0053 rad. Only the head camera was edited, so the conclusion "it ignores the images" was too strong
        ([Diagnosis](diagnosis.md)).

=== "Real code"

    ```python linenums="14" title="aiworker_robot/experiments/sg2_v4/make_configs.py, lines 14-18 (fixed eval demos)"
    --8<-- "experiments/sg2_v4/make_configs.py:14:18"
    ```

=== "Config"

    Read, not run.

    ```json linenums="311" title="aiworker_robot/experiments/sg2_v4/pi05_sg2_bin_v4_aug_b16.json, lines 311-318 (batch, steps, eval interval)"
    --8<-- "experiments/sg2_v4/pi05_sg2_bin_v4_aug_b16.json:311:318"
    ```

## Round 4: one uniform data set (v5 green)

=== "Idea"

    **In one line:** pi0.5 beats guessing and loses to a straight line.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | What does pi0.5 learn from data of one style? |
    | Hypothesis | one start pose and one clear bottle colour make the task easier to learn than mixed days |
    | Changed | new data: 59 demos of 12-18, prompt `bin the green bottle`; 5000 steps, batch 16, augmentation on |
    | Time | started 12-18 11:50, one resume, finished by about 22:00; about 40 min per 500 steps |

    ```bash
    bash "$FT_ROOT/sg2_v5/train.sh" smoke_sg2_v5
    bash "$FT_ROOT/sg2_v5/train.sh" pi05_sg2_bin_v5_green
    # score (after the two files of "Diagnosis: build the references" exist)
    cd "$FT_ROOT" && GRASP_AHEAD=49 bash analysis/run_grasp.sh "a49_v5_5000 pi05_sg2_bin_v5_green 005000"
    ```

    **Check:** `analysis/out/grasp_a49_v5_5000.json` has `"model": 0.063` under `val` in the original run.

    | pi0.5 v5 | Value |
    |---|---|
    | grasp error, step 5000 | 0.063 rad |
    | guess the mean / line on the bottle | 0.101 / 0.045 rad |
    | best eval loss | 0.0790 at step 1500 (0.0832 at 5000) |

    - **Result:** better than guessing, worse than a straight line on the bottle.
    - **Why we think so:** a line on the bottle position reaches 0.045 rad, so the information is in the data; the policy does
      not use all of it.
    - **Mistake:** 1 seed. v3 and v4 were never scored with this measure, so "v5 is better data" is not measured.

    Source: `<ft>/analysis/out/grasp_b49_v5_5000.json`.

=== "Real code"

    ```python linenums="18" title="aiworker_robot/experiments/sg2_v5/make_configs.py, lines 18-24 (v5 train config)"
    --8<-- "experiments/sg2_v5/make_configs.py:18:24"
    ```

=== "Config"

    Read, not run.

    ```json linenums="251" title="aiworker_robot/experiments/sg2_v5/pi05_sg2_bin_v5_green.json, lines 251-253 (frozen parts, learning rate)"
    --8<-- "experiments/sg2_v5/pi05_sg2_bin_v5_green.json:251:253"
    ```

    ```json linenums="272" title="aiworker_robot/experiments/sg2_v5/pi05_sg2_bin_v5_green.json, lines 272-279 (batch, steps)"
    --8<-- "experiments/sg2_v5/pi05_sg2_bin_v5_green.json:272:279"
    ```

## Round 5: train the vision part too (pi0.5 "v6", "v7")

=== "Idea"

    **In one line:** training the vision part with LoRA did not help.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | Does training the "eyes" make pi0.5 follow the bottle? |
    | Hypothesis | the frozen vision part is what keeps the policy from using the image |
    | Changed | v6: LoRA r=16 on vision, language and expert. v7: all layers trained. Learning rate 1e-4 (v5: 2.5e-5) |
    | Time | v6: 12-18 22:05 to 12-19 05:32 (7 h 27 min, 5000 steps). v7: did not start |

    ```bash
    "$FT_ROOT/lerobot05/bin/pip" install peft==0.22.0
    "$FT_ROOT/lerobot05/bin/python" "$FT_ROOT/sg2_v6/make_configs.py"
    cd "$FT_ROOT"
    bash sg2_v6/queue2.sh smoke_v6:pi05_sg2_bin_v6_lora:8                     # SMOKE:TRAIN:HOURS
    bash sg2_v6/queue2.sh smoke_v7_b16:pi05_sg2_bin_v7_full_b16:8 smoke_v7_b8:pi05_sg2_bin_v7_full_b8:8 \
                          smoke_v7_b4:pi05_sg2_bin_v7_full_b4:8
    GRASP_AHEAD=49 bash analysis/run_grasp.sh "a49_v6_5000 pi05_sg2_bin_v6_lora 005000"
    ```

    **What you should see** in `logs/queue_status.log` (original run):

    ```text
    train pi05_sg2_bin_v6_lora exit 0 peak 17292 MiB
    smoke smoke_v7_b16 exit 1 peak 22954 MiB
    v7 skipped: out of memory at batch 16, 8 and 4
    ```

    | Run | Grasp error (rad) | Joint-state swap | Camera swap | Best eval loss | Peak GPU |
    |---|---|---|---|---|---|
    | v5, vision frozen | 0.063 | 0.151 | 0.080 | 0.0790 | 19.5 GB |
    | v6, LoRA r=16 on vision, language, expert | 0.076 | 0.126 | 0.078 | 0.0831 (0.0906 at 5000) | 17.3 GB |

    | Did not fit in 24 GB | Outcome |
    |---|---|
    | pi0.5, all layers trained (v7), batch 16, 8 and 4 | out of memory, peak 22.9-23.9 GB |
    | pi0.5 LoRA on every linear layer with a fully trained expert | stopped, peak 23.1-23.6 GB |
    | SmolVLA with everything unfrozen | dropped, 23.9 GB |

    - **Result: no.** v6 is not better than v5.
    - **Why (a guess):** LoRA changes the vision part too little.
    - **Mistakes:** the learning rate changed too. 1 seed. The run time was guessed: 5000 steps need about 7 h.

    Source: `aiworker_robot/docs/vla_lessons.md` section 2, `<ft>/analysis/out/grasp_b49_v6_5000.json`.

    ??? note "Details: the two larger LoRA / SmolVLA tries"
        `make_grid_configs.py` writes `pi05_lora_all`, `smolvla_full` and `act_nostate`. The pi0.5 LoRA-all run started at
        batch 8 (smoke 20308 MiB) and the guard stopped it at 23573 MiB after about 71 min.

=== "Real code"

    ```python linenums="15" title="aiworker_robot/experiments/sg2_v6/make_configs.py, lines 15-18 (LoRA targets)"
    --8<-- "experiments/sg2_v6/make_configs.py:15:18"
    ```

=== "Config"

    Read, not run.

    ```json linenums="251" title="aiworker_robot/experiments/sg2_v6/pi05_sg2_bin_v6_lora.json, lines 251-253 (nothing frozen, learning rate)"
    --8<-- "experiments/sg2_v6/pi05_sg2_bin_v6_lora.json:251:253"
    ```

    ```json linenums="321" title="aiworker_robot/experiments/sg2_v6/pi05_sg2_bin_v6_lora.json, lines 321-327 (LoRA)"
    --8<-- "experiments/sg2_v6/pi05_sg2_bin_v6_lora.json:321:327"
    ```

## Round 6: other policies (ACT and SmolVLA on v5)

=== "Idea"

    **In one line:** ACT follows the cameras; pi0.5 follows the joint state more.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | Is the problem pi0.5 itself? |
    | Hypothesis | another policy on the same demos follows the bottle better |
    | Changed | the policy only: ACT (trained from scratch, batch 8, 20000 steps), SmolVLA (from `smolvla_base`, batch 16, 8000 steps), ACT without the joint state |
    | Time | ACT 1 h 38 min; SmolVLA 70 min (8000 steps, about 30 min per 3000) |

    ```bash
    cd "$FT_ROOT"
    lerobot05/bin/python sg2_v6/make_smolvla_config.py
    lerobot05/bin/python sg2_v6/make_act_config.py
    lerobot05/bin/python sg2_v6/make_grid_configs.py                  # act_nostate
    bash sg2_v6/run_guarded.sh act_sg2_bin_v5 3                       # NAME, max hours
    bash sg2_v6/run_guarded.sh smolvla_sg2_bin_v5 3
    bash sg2_v6/queue2.sh smoke_act_nostate:act_nostate:3
    GRASP_AHEAD=49 bash analysis/run_grasp.sh "a49_act_20000 act_sg2_bin_v5 020000" \
        "a49_act_nostate act_nostate 020000" "a49_smolvla_2000 smolvla_sg2_bin_v5 002000"
    ```

    | Run | Grasp error (rad) | Joint-state swap | Camera swap |
    |---|---|---|---|
    | ACT, step 20000 | 0.070 | 0.038 | 0.162 |
    | ACT without the joint state | 0.074 | 0.000 | 0.168 |
    | SmolVLA (frozen vision-language), step 2000 | 0.123 | 0.081 | 0.103 |
    | pi0.5 v5, step 5000 | 0.063 | 0.151 | 0.080 |

    SmolVLA eval loss (this data set): 0.2619 (step 1000), **0.2536** (2000), 0.2781 (3000), 0.3435 (8000).

    - **Result:** the policies differ in **what they listen to**. ACT follows the cameras. pi0.5 follows the joint state more
      than the cameras.
    - **Why we think so:** swapping the cameras moves ACT's answer by 0.162 rad, about the real difference (0.155).
    - Removing the joint state from ACT changed little: it already relied on the images.
    - Actions are absolute joint angles, so some use of the joint state is normal.
    - **Mistake:** SmolVLA trained 8000 steps although its loss was best at 2000; later runs stop at 3000. 1 seed each.

    Source: `<ft>/analysis/out/grasp_a49_act_20000.json`, `..._act_nostate.json`, `..._smolvla_2000.json`.

=== "Real code"

    ```python linenums="9" title="aiworker_robot/experiments/sg2_v6/make_smolvla_config.py, lines 9-20 (SmolVLA config)"
    --8<-- "experiments/sg2_v6/make_smolvla_config.py:9:20"
    ```

=== "Config"

    Read, not run.

    ```json linenums="192" title="aiworker_robot/experiments/sg2_v6/smolvla_sg2_bin_v5.json, lines 192-202 (seed, batch, steps)"
    --8<-- "experiments/sg2_v6/smolvla_sg2_bin_v5.json:192:202"
    ```

## Round 7: point at the bottle (coordinates, masked image)

=== "Idea"

    **In one line:** no consistent gain from coordinates or a masked image.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | Does telling the policy where the bottle is help? |
    | Hypothesis | two extra state numbers (bottle x, y) or a head image with only the table help the policy find it |
    | Changed | three data copies: `coords`, `mask`, `both`. ACT, SmolVLA and pi0.5 LoRA trained on them |
    | Time | ACT about 1 h 39 min per variant (12-19 20:39 to 12-20 01:34 for three); SmolVLA about 29 min per variant; pi0.5 LoRA capped at 5 h |

    ```bash
    cd "$FT_ROOT"
    lerobot05/bin/python analysis/bottle_map.py            # bottle position in every first head frame
    lerobot05/bin/python sg2_v6/make_variant_data.py       # builds sg2_bin_v5_green_{coords,mask,both}
    lerobot05/bin/python sg2_v6/make_variant_configs.py    # ACT configs
    lerobot05/bin/python sg2_v6/make_variant_configs2.py   # SmolVLA and pi0.5 LoRA configs
    bash sg2_v6/queue2.sh smoke_act_coords:act_coords:3 smoke_act_mask:act_mask:3 smoke_act_both:act_both:3
    bash sg2_v6/queue2.sh smoke_smolvla_coords:smolvla_coords:2 smoke_smolvla_mask:smolvla_mask:2 smoke_smolvla_both:smolvla_both:2
    # score: the 4th word tells the probe which data copy to read
    GRASP_AHEAD=49 bash analysis/run_grasp.sh "a49_smolvla_coords smolvla_coords 002000 coords" \
        "a49_smolvla_mask smolvla_mask 002000 mask" "a49_smolvla_both smolvla_both 002000 both"
    ```

    | Policy | Base | + bottle coordinates | + head image masked | Both |
    |---|---|---|---|---|
    | ACT (rad) | 0.070 | 0.074 | 0.084 | 0.082 |
    | SmolVLA, step 2000 (rad) | 0.123 | 0.072 | 0.061 | 0.070 |
    | pi0.5 (rad) | 0.063 (v5) | 0.086 (LoRA) | - | - |

    - **Result: no consistent gain.** ACT got worse. SmolVLA only looks better because its base run is unusually bad
      (later seeds without any change give 0.087-0.095).
    - **Why we think so:** the three policies disagree on the same change.
    - **Mistake:** the pi0.5 comparison changes more than one thing (LoRA, step 2500). 1 seed each.
    - **Decision:** no more GPU time on coordinates or masks.

    Source: `<ft>/analysis/out/grasp_a49_*_coords.json`, `_mask.json`, `_both.json`.

=== "Real code"

    ```python linenums="53" title="aiworker_robot/experiments/sg2_v6/make_variant_data.py, lines 53-61 (add coordinates)"
    --8<-- "experiments/sg2_v6/make_variant_data.py:53:61"
    ```

## Round 8: hide the joint state in half of the samples

=== "Idea"

    **In one line:** hiding the joint state helped SmolVLA, not pi0.5.

    ![During training a coin flip replaces the joint state by the dataset mean; validation and the robot keep the real state](img/exp-05-statedrop.svg)

    | | |
    |---|---|
    | Question | Does the policy copy its current pose instead of looking for the bottle? |
    | Hypothesis | if the joint state is often missing in training, the policy must aim from the cameras |
    | Changed | `STATE_DROP_P=0.5`: in half of the training samples the state is the dataset mean. SmolVLA 3000 steps, pi0.5 LoRA 5000 steps |
    | Time | SmolVLA 28 min; pi0.5 LoRA stopped by its 5 h cap |

    ```bash
    cd "$FT_ROOT"
    lerobot05/bin/python sg2_v6/make_statedrop_configs.py
    lerobot05/bin/python sg2_v6/test_statedrop.py          # CPU check: hidden in training, never in validation
    # smoke, train, then the three probes of steps 2000 and 3000
    bash sg2_v6/stage_statedrop.sh sd_smolvla 2 002000 003000
    bash sg2_v6/stage_statedrop.sh sd_pi05lora 5 002000 003000
    ```

    The library is not patched on disk. A small wrapper replaces the state in the training process only:

    | Run | Step | Grasp error (rad) | Joint-state swap (rad) |
    |---|---|---|---|
    | SmolVLA, state always shown | 2000 | 0.123 | 0.081 |
    | SmolVLA, state hidden 50 % | 2000 | **0.050** | 0.037 |
    | pi0.5 v6 LoRA, shown | 5000 | 0.076 | 0.126 |
    | pi0.5 LoRA, hidden 50 % | 2000 / 3000 | 0.074 / 0.093 | 0.110 / 0.097 |

    - **Result: helped SmolVLA, did not help pi0.5** (1 seed here; seeds in round 9).
    - **Why (a guess):** pi0.5 writes the state into the prompt as numbers. A mean state then reads as a real, wrong pose,
      not as "no information".
    - **Mistake:** the 5 h cap cut the pi0.5 run at about step 3200 of 5000, so step 5000 does not exist.

    ??? note "Details: if a probe says 'no checkpoint'"
        The stage scored only the steps you name. The pi0.5 run never reached 005000. Name steps it saved.

=== "Real code"

    ```python linenums="19" title="aiworker_robot/experiments/sg2_v6/train_statedrop.py, lines 19-27 (hide the state)"
    --8<-- "experiments/sg2_v6/train_statedrop.py:19:27"
    ```

## Round 9: how much hiding, and is it real?

=== "Idea"

    **In one line:** with seeds, the gain from hiding is real.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | Which hidden share is best, and does the gain survive other seeds? |
    | Hypothesis | 50 % is not special; the round 8 gain may be luck |
    | Changed | shares 25, 75, 100 % (1 seed each); 3 more seeds at 50 % and 3 seeds at 0 % |
    | Time | about 35 min per run with its probes; levels 1 h 45 min, seeds 3 h 34 min (12-20) |

    ```bash
    cd "$FT_ROOT"
    lerobot05/bin/python sg2_v6/make_statedrop_levels.py
    for level in 25 75 100; do
        STATE_DROP_P=$(python3 -c "print($level / 100)") bash sg2_v6/stage_statedrop.sh sd_smolvla_p$level 2 002000 003000
    done
    lerobot05/bin/python sg2_v6/make_seed_configs.py       # seeds 1001-1003
    for seed in 1 2 3; do
        STATE_DROP_P=0.5 bash sg2_v6/stage_statedrop.sh sd_smolvla_s$seed 2 002000 003000
        STATE_DROP_P=0.0 bash sg2_v6/stage_statedrop.sh nh_smolvla_s$seed 2 002000 003000
    done
    ```

    | Hidden share | Seeds | Error, step 2000 (rad) | Error, step 3000 (rad) | State swap |
    |---|---|---|---|---|
    | 0 % | 3 | 0.086-0.105 | 0.087-0.095 | 0.095-0.111 |
    | 25 % | 1 | 0.046 | 0.062 | 0.059 |
    | 50 % | 4 | 0.050-0.069 | 0.057-0.062 | 0.036-0.038 |
    | 75 % | 1 | 0.068 | 0.066 | 0.024 |
    | 100 % | 1 | 0.074 | 0.067 | 0.028 |

    - **Result:** with 4 and 3 seeds the ranges do not overlap: the gain is real.
    - 75-100 % is not better. 25 % against 50 % is inside the noise.
    - **Why we think so:** the gap (0.03 rad) is far above the spread of the seeds (0.002 rad at step 3000).
    - **Mistake:** 0.050 from one checkpoint was quoted as the level. It was a lucky checkpoint.
    - From here on the step is fixed (3000) **before** looking at results.

    Source: `aiworker_robot/docs/vla_lessons.md` section 2.

=== "Real code"

    ```python linenums="8" title="aiworker_robot/experiments/sg2_v6/make_seed_configs.py, lines 8-15 (seed repeats)"
    --8<-- "experiments/sg2_v6/make_seed_configs.py:8:15"
    ```

## Round 10: longer training, more demos, an extra task

=== "Idea"

    **In one line:** more demos help; longer training and the extra task do not.

    <!-- no-diagram: the table shows it -->

    | Question | Hypothesis | Changed | Time |
    |---|---|---|---|
    | Is 8000 steps better? | the loss was still falling at 3000 | `sd_smolvla_long`: 8000 steps, evaluation every 500 | 1 h 23 min, with early stop and one resume |
    | Does "guess where the bottle is" help? | the extra task makes the vision features keep the position | extra loss, weight 0.1, seeds 1001-1003 | about 29 min per run |
    | How many demos are enough? | fewer demos give a worse policy; the curve tells if more would help | 13 / 26 / 38 of the 51 training demos, spread over bottle x | 24-28 min per run |

    ```bash
    cd "$FT_ROOT"
    lerobot05/bin/python sg2_v6/make_long_config.py
    bash sg2_v6/queue2.sh smoke_sd_smolvla_long:sd_smolvla_long:2 &          # STATE_DROP_P=0.5 and TRAIN_CMD as in stage_statedrop.sh
    lerobot05/bin/python sg2_v6/early_stop.py sd_smolvla_long                 # stops after 4 evaluations above the minimum
    lerobot05/bin/python sg2_v6/make_aux_configs.py                           # aux_* and lc25/50/75
    for seed in 1 2 3; do bash sg2_v6/stage_aux.sh aux_smolvla_s$seed 2 002000 003000; done
    for run in lc25_s1 lc25_s2 lc50_s1 lc75_s1; do bash sg2_v6/stage_statedrop.sh $run 2 002000 003000; done
    ```

    For the long run set `export STATE_DROP_P=0.5 TRAIN_CMD="$FT_ROOT/lerobot05/bin/python $FT_ROOT/sg2_v6/train_statedrop.py"`
    first (reconstructed; without it the state is not hidden).

    | Test (step 3000, same 8 held-out demos) | Seeds | Grasp error (rad) |
    |---|---|---|
    | 51 demos (base) | 4 | 0.057-0.062 |
    | 51 demos + bottle task | 3 | 0.057-0.064 |
    | 38 demos | 1 | 0.100 |
    | 26 demos | 1 | 0.095 |
    | 13 demos | 2 | 0.132-0.135 |
    | 8000-step run, at step 3000 | 1 | 0.105 (swings 0.057 to 0.105 between checkpoints) |

    - **Longer:** no. Eval loss does not choose the checkpoint.
    - **Extra task:** no gain, dropped.
    - **More demos:** help. With 13 demos the policy is worse than guessing the mean (0.101 rad).
    - **Why we think so:** every level uses the same held-out demos; 26 and 38 have 1 seed, so their order is not a result.

=== "Real code"

    ```python linenums="95" title="aiworker_robot/experiments/sg2_v6/train_aux.py, lines 95-108 (the extra loss)"
    --8<-- "experiments/sg2_v6/train_aux.py:95:108"
    ```

=== "Config"

    Read, not run.

    ```json linenums="199" title="aiworker_robot/experiments/sg2_v6/sd_smolvla_long.json, lines 199-206 (steps, eval and save intervals)"
    --8<-- "experiments/sg2_v6/sd_smolvla_long.json:199:206"
    ```

## Round 11: merge v4 and v5

=== "Idea"

    **In one line:** three times more demos of mixed style gave no clear gain.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | Are three times more demos of another style better? |
    | Hypothesis | the learning curve of round 10 says more demos help |
    | Changed | set `sg2_bin_all` (149 episodes, still frames cut), one prompt `bin the bottle`, 8000 steps, seeds 1001 and 1002 |
    | Time | 12-22: 63 min and 62 min; peak GPU 8150 MiB |

    ```bash
    cd "$FT_ROOT"
    lerobot05/bin/python sg2_all/build_all.py                       # -> data_all/lerobot/sg2_bin_all (must not exist)
    lerobot05/bin/python sg2_all/verify_all.py <dataset root> <mapping.json> <folder for JPEGs>
    lerobot05/bin/python sg2_all/make_configs.py
    bash sg2_all/chain_all.sh                                       # needs 15 GB of disk left
    bash sg2_all/eval.sh all_sd_smolvla_s1 8000                     # same probes, prompt "bin the bottle"
    bash sg2_all/eval.sh all_sd_smolvla_s2 8000
    ```

    | Run (SmolVLA, hidden 50 %) | Step | Grasp error (rad) | At the gripper, 49 frames before (cm) | Handover, 10-20 frames before (cm) |
    |---|---|---|---|---|
    | v5 only, 4 seeds | 3000 | 0.057-0.062 | 4.0-4.5 (the merged-data note says 4.0-4.1) | 2.5-3.3 |
    | v4 + v5, 2 seeds | 8000 | 0.071 / 0.067 | 3.9 / 3.8 | 2.1-2.6 |

    - **Result: no clear gain.** Worse in joint angles, about equal in cm.
    - **Why we think so:** v4 is longer because the arm moves more slowly (grasp at 13 s against 8 s), so the two styles
      differ. Cutting still frames removed only 1.7 % of v4.
    - The state swap rose to 0.16-0.19: v4 start poses vary, so the state says something again.
    - **Mistake:** data, step count and prompt changed together. Steps 3000 and 5000 were not scored.

    Source: `aiworker_robot/docs/vla_lessons.md`, "Merged data (2026-12-22)".

    A frame is "still" when no joint moves more than these limits for 0.33 s:

    ??? note "Details: the `make_*config*.py` commands above"
        They rewrite config files that are already in the repository. Skip them to train with the files as run; run them after
        you change a data set or a setting.

=== "Real code"

    ```python linenums="18" title="aiworker_robot/experiments/sg2_all/trim_plan.py, lines 18-23 (still-frame limits)"
    --8<-- "experiments/sg2_all/trim_plan.py:18:23"
    ```

=== "Config"

    Read, not run.

    ```json linenums="132" title="aiworker_robot/experiments/sg2_all/all_sd_smolvla_s1.json, lines 132-146 (seed, batch, steps)"
    --8<-- "experiments/sg2_all/all_sd_smolvla_s1.json:132:146"
    ```

## If a run fails

=== "Idea"

    **In one line:** the exit code in the log says why a run stopped.

    <!-- no-diagram: the table shows it -->

    | Symptom (in `logs/`) | Cause | Fix |
    |---|---|---|
    | exit 97 | the guard stopped it: GPU at the limit (22000 MiB) or free RAM under the floor | free the GPU; lower the batch |
    | exit 98 | the file `$FT_ROOT/STOP` exists | remove the file when you mean to run |
    | exit 124 | the hour cap | raise the hours, or accept the last saved step |
    | exit 130 | stopped by a signal (early stop) | expected for the long run |
    | smoke "exit 1", the run is "skipped" | the 10-step test failed or used over 22000 MiB | read `logs/<smoke name>.log` |
    | probe "skipped: GPU used ... MiB" | more than 14000 MiB in use | probe after training |

    A probe beside a training added about 10 GB and killed two short runs (1 h lost). Train first, then probe.

=== "Real code"

    ```bash linenums="38" title="aiworker_robot/experiments/sg2_v6/run_guarded.sh, lines 38-47 (guard stop, exit 97 and 98)"
    --8<-- "experiments/sg2_v6/run_guarded.sh:38:47"
    ```

## What these rounds settled

<!-- no-code: summary of decisions, no code of its own -->

| Keep | Drop |
|---|---|
| SmolVLA, joint state hidden 50 %, fixed step 3000 (8000 on the later 78-demo set) | choosing a checkpoint by eval loss |
| Fixed held-out demos, 3-4 seeds before believing a gap | changing two things in one round |
| Ask at the grasp, compare with simple baselines | coordinates, masks, the extra task |
| Measure the time per step before planning | unfreezing the vision part first on 24 GB |

??? note "Details: limits of everything on this page"
    Offline only. 8 held-out demos from one day; their bottle positions are 9-19 px from the nearest training position,
    so a truly new position was never tested. pi0.5 has 1 seed per setting.

## Sources and status

<!-- no-code: sources list -->

| Item | State |
|---|---|
| Read | the scripts and `*.json` configs under `experiments/`; `docs/vla_lessons.md`; `docs/vla_bin.md`; outputs under `<ft>/analysis/out` |
| **Not run** | every command on this page; the scripts were not re-run after the copy |
| Not recorded | the exact install commands (the form shown is reconstructed) |

Next: [Diagnosis](diagnosis.md).
