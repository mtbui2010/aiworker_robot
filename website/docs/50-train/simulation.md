# Simulation data and co-training

**Level: Understand.** For someone deciding whether to train with sim data. Read [First rounds](first-rounds.md) first.

**In one sentence:** MuJoCo demos were added to real demos, with no clear gain on held-out real demos.

| Held-out error (cm), old / new day | Value |
|---|---|
| real only, 3 seeds | 3.8 / 4.9 |
| E0 (78 real + 200 sim), 2 seeds | 4.5 / 5.0 |
| E6 (78 real + 1000 sim, E0's real share), 2 seeds | 4.5 / 5.2 |

**Co-training** means one training set with both real and simulated (sim) demos. **MuJoCo** is the physics simulator.
All runs below use SmolVLA, vision-language part frozen, joint state hidden in 50 % of samples, 8000 steps,
seeds 1001 and 1002 (dates 2026-12-23 to 12-26).

!!! note "About the commands"
    No command on this page was run while writing it. The scripts in `experiments/` were copied from the training PC and
    **not re-run after the copy**. A line marked "reconstructed" was not recorded at the time.

## What you need first

=== "Idea"

    **In one line:** the training folder, the real set, a sim Python; then the real-only baseline.

    <!-- no-diagram: the table shows it -->

    | Need | How |
    |---|---|
    | the training folder and Python | [First rounds, "Before the first round"](first-rounds.md) |
    | real set of 78 demos and 14 held out | `data_1223/lerobot/sg2_1223_train` and `..._heldout` (step 0 below) |
    | raw demos of 12-23 | `$WORK_ROOT/aiworker_data/...`, read for textures and calibration (`sim/handover/config.json`, `data.dir`) |
    | a sim Python with MuJoCo | see [Set up](../30-software/setup.md); the host environment used for generation was a conda environment whose package list was **not recorded** |
    | `robot_teleop` | the exporter that writes the LeRobot data set |
    | disk | a 200-episode sim set 3.3-5.9 GB; the 800-episode set 14 GB; a SmolVLA checkpoint about 1.3 GB |
    | GPU time | 60-90 min per run, one seed |

    ### Step 0: the real-only baseline

    **Why:** every co-training config is copied from the real-only config of the same seed.

    ```bash
    cd "$FT_ROOT"
    lerobot05/bin/python sg2_1223/make_manifest.py    # export list of the 12-23 demos; needs the v5 manifest in data_v5/exports
    # export the raw folder with robot_teleop/tools/export_lerobot.py (see Pipeline)
    lerobot05/bin/python sg2_1223/build_1223.py       # 78 train, 14 held out, still frames cut
    lerobot05/bin/python sg2_1223/verify_1223.py
    lerobot05/bin/python sg2_1223/make_configs.py
    bash sg2_1223/chain.sh                            # SmolVLA seeds 1 and 2, ACT seed 1, then scoring
    ```

    **What you should see** in `sg2_1223/logs/status.log` (original run):

    ```text
    2026-12-23 17:36:06 train smolvla_1223_s1 start (39 GB free)
    2026-12-23 18:46:42 train smolvla_1223_s1 exit 0, peak GPU 8117 MiB, 35 GB free
    ```

    **Check:** `sg2_1223/results.md` has rows `smolvla-1223` for the old and the new held-out set.

=== "Real code"

    ```bash linenums="44" title="aiworker_robot/experiments/sg2_1223/chain.sh, lines 44-47 (train and score SmolVLA)"
    --8<-- "experiments/sg2_1223/chain.sh:44:47"
    ```

=== "Config"

    Read, not run.

    ```json linenums="132" title="aiworker_robot/experiments/sg2_1223/smolvla_1223_s1.json, lines 132-146 (seed, batch, steps)"
    --8<-- "experiments/sg2_1223/smolvla_1223_s1.json:132:146"
    ```

## How the sim demos were made

=== "Idea"

    **In one line:** a scripted expert records successful episodes in a copy of the room.

    ![Measure the room, script the task, keep successes, mix with real](img/exp-07-make.svg)

    | Part | What it does | Where (`aiworker_robot/sim/handover/`) |
    |---|---|---|
    | Expert | a script that knows the bottle position; it is not a policy | `expert.py` |
    | Bottle place | near the places seen in real demos | `sampling.py` |
    | Recording day | copies lift, start pose, places and pace of one real day | `config.json` `days` |
    | Scene looks | flat look (pictures of real frames) or 3D room (measured) | `HANDOVER_SCENE=room`, `room*.py` |
    | Unattended run | records until N episodes succeed, then exports them | `generate.py` |

    ### Generate a set

    **Why:** a set of successful episodes in the same format as the real one.

    ```bash
    cd "$WORK_ROOT/aiworker_robot"
    <sim python> sim/handover/generate.py \
        --out "$FT_ROOT/data_room2_1224" --name sg2_sim_bin_room2 --count 200 --seed 20000 \
        --lerobot "$FT_ROOT/lerobot05/bin/python" --teleop "$WORK_ROOT/robot_teleop" \
        --manifest "$FT_ROOT/data_1223/exports/sg2_bin_1223_green.json" \
        --real "$FT_ROOT/data_1223/lerobot/sg2_1223_train"          # reconstructed command line
    ```

    `--real` is only used to check that the format matches. **What you should see** in `<out>/status.txt` (the 200-episode
    `data_pos_1224` run):

    ```text
    21:41:49 chunk seed 40000 n 100 on GPU; 0/200 done
    22:01:14 recorded: 202 successful of 214 attempts
    22:22:19 format check exit 0; 41 min in all
    ```

    **Check:** the file `<out>/DONE` exists; look at `<out>/dataset_frames.jpg`.

    | Set | Extra arguments | Seed | Successes / attempts | Time |
    |---|---|---|---|---|
    | `data_pos_1224` (places outside the demos) | `--places <places.json>` from `outside.py` | 40000 | 202 / 214 | 41 min, mostly GPU |
    | `data_rb_1225` (newest day only) | `--day 2026-12-23` | 50000 | 203 / 222 | 49 min, GPU |
    | `data_more_1224` (800 more) | `--count 800` | 30000 | 803 / 827 | 332 min, mostly CPU |
    | `data_simonly_1226` | `--count 390 --day 2026-12-18` | 60000 | 396 / 397 | 316 min, CPU |

    | If it fails | Cause | Fix |
    |---|---|---|
    | "the GPU got another user" | a training run took the GPU | nothing: the chunk is redone on the CPU; `--beside-training` allows sharing |
    | `an export failed` | the exporter or its manifest | read `<out>/export_*.log` |
    | `run.py failed` | simulator error | read `<out>/generate.log` |
    | format check exit not 0 | the set differs from the real one | read `<out>/check.log` |

=== "Real code"

    ```python linenums="28" title="aiworker_robot/sim/handover/sampling.py, lines 28-36 (bottle_xy)"
    --8<-- "sim/handover/sampling.py:28:36"
    ```

    ```python linenums="61" title="aiworker_robot/sim/handover/sampling.py, lines 61-72 (day)"
    --8<-- "sim/handover/sampling.py:61:72"
    ```

=== "Config"

    Read, not run.

    ```json linenums="4" title="aiworker_robot/sim/handover/config.json, lines 4-14 (data source, lift and head)"
    --8<-- "sim/handover/config.json:4:14"
    ```

## Sim scenes and sets

=== "Idea"

    **In one line:** several sim sets; compare their poses with real ones before training.

    <!-- no-diagram: the table shows it -->

    | Set (under `<ft>`) | Episodes | Scene | Used in |
    |---|---|---|---|
    | `data_sim_1223` | 200 | flat look: pictures of real frames | "flat look" run |
    | `data_room_1224` | 200 | 3D room, grasp 3.8 cm too high | first room run |
    | `data_room2_1224` | 200 | 3D room, height fixed | E0 to E6 |
    | `data_pos_1224` | 200 | bottle places outside the demos | E2 |
    | `data_more_1224` | 800 | 3D room | E5, E6 |
    | `data_rb_1225` | 200 | newest recording day only | E7 |
    | `data_simonly_1226`, `..._inside` | 390, 32 | for a sim-only study | no result found |

    !!! warning "Mistake: the room look lifted the hand"

        The first room scene raised the hand so the wrist picture matched. The policy learned that height.
        Error on the newest day went to 6.9 cm (real only: 4.7 cm). Fix: compare sim poses with real poses
        before training.

    ### Compare poses before training

    **Why:** a policy copies the heights and places of its data.

    ```bash
    cd "$FT_ROOT/sg2_1223/dissect" && bash run.sh pose_stats.py
    ```

    Gap between sim and real training poses (left-hand position, joint state; source `<ft>/data_room2_1224/pose_stats.txt`):

    | Moment | Flat look, 200 ep. | Fixed room, 200 ep. |
    |---|---|---|
    | grasp | 2.1 cm | 0.1 cm |
    | handover | 5.2 cm | 1.1 cm |
    | release | 7.2 cm | 5.8 cm |

    **Check:** keep the grasp shift within 1 cm and the spread within 1 cm (`docs/vla_lessons.md`, section 6).

=== "Real code"

    ```python linenums="24" title="aiworker_robot/experiments/sg2_1223/dissect/pose_stats.py, lines 24-29 (shift against the real set)"
    --8<-- "experiments/sg2_1223/dissect/pose_stats.py:24:29"
    ```

## Flat look and first room run (before the E rounds)

=== "Idea"

    **In one line:** neither the flat look nor the too-high room beat real only.

    <!-- no-diagram: the table shows it -->

    | | Flat look | First 3D room |
    |---|---|---|
    | Question | do 200 sim demos help? | does a measured 3D room help more than flat pictures? |
    | Hypothesis | more bottle places seen in sim improve the hand | a room that looks right is read like the real one |
    | Changed | + 200 sim episodes (natural mix) | + 200 room episodes |
    | Time | 70 min and 110 min (two seeds) | 70 and 72 min |

    ```bash
    cd "$FT_ROOT"
    bash sg2_1223/chain_sim.sh      # build_cotrain.py, then seeds 1, 2 and scoring
    bash sg2_1223/chain_room.sh     # build_room.py, then seeds 1, 2 and scoring
    ```

    | Run (cm, old / new day) | Result |
    |---|---|
    | real only | 3.6 / 4.7 |
    | flat look | 3.9 / 4.6 |
    | room, 3.8 cm too high | 4.7 / 6.9 |

    The flat set's own generation command was not recorded. `run.py` without `HANDOVER_SCENE=room` renders the flat look
    (`--save --episodes 200 --seed 20000`, then `export_lerobot.py`; reconstructed).

=== "Real code"

    ```bash linenums="15" title="aiworker_robot/experiments/sg2_1223/chain_sim.sh, lines 15-23 (train the two seeds)"
    --8<-- "experiments/sg2_1223/chain_sim.sh:15:23"
    ```

## The E rounds

=== "Idea"

    **In one line:** each round changes one thing: share, coverage, label, loss or amount.

    <!-- no-diagram: the table shows it -->

    The **real share** is the fraction of real samples the sampler draws.

    | Round | Question / hypothesis | Data | Real share | What changed |
    |---|---|---|---|---|
    | E0 | does sim help once the height is right? | 78 real + 200 sim | 29 % (natural mix) | base co-training run |
    | E1 | is the natural mix too much sim? | same | 50 %, 80 % | share only |
    | E2 | do sim places outside the demos widen what it can do? | E0 + 200 outside places | 29 % | sim coverage |
    | E3 | does the policy do better if told which samples are sim? | same as E0 | 29 % | task text of sim samples gets " in simulation" |
    | E4 | does pulling sim and real features together help? | same as E0 | 29 % | MMD loss, weight 0.2 |
    | E5 | do many more sim demos help? | 78 real + 1000 sim | 10 % | much more sim |
    | E6 | control for E5: is it the amount or the share? | 78 real + 1000 sim | 29 % | E5 control |
    | E7 | would only the newest day, plus sim, be better on that day? | 27 newest real + 200 sim | 29 % (E0's share) | newest day only, with sim |
    | E8 | the same without sim | 27 newest real | 100 % | newest day only, no sim |
    | E9a / E9b | see [phase weighting](model-changes.md) | real / E5 data | natural / 10 % | grasp x3, handover x2 |

    **MMD** (maximum mean discrepancy) is a number for how different two groups of features are; training lowers it.

    ### Run them

    **Why:** one queue per group; each waits for the GPU, trains, scores and writes a row. Finished runs are skipped, so the
    same command resumes.

    ```bash
    cd "$FT_ROOT"
    bash sg2_1223/plan/smoke_plan.sh          # a few steps of each new mechanism, nothing saved
    bash sg2_1223/plan/chain_plan.sh          # E0 E1 E2 E3 E4   (needs data_room2_1224, data_pos_1224)
    bash sg2_1223/plan/chain_more.sh          # E5 E6            (needs data_more_1224)
    bash sg2_1223/plan/chain_e9.sh            # E9a E9b
    bash sg2_1223/plan/chain_rb.sh            # E8 E7            (needs data_rb_1225)
    bash sg2_1223/plan/chain_e9_s3.sh         # third seed of E9a, E9b
    touch sg2_1223/STOP                       # to stop: the running training is interrupted
    ```

    Each chain waits for the one before it. `FORCE=1` skips that wait. For E2 only when `data_pos_1224` is missing, the
    chain says so and goes on.

    **What you should see** (`sg2_1223/plan/logs/status.log`, original run):

    ```text
    2026-12-24 22:12:31 set room2: 278 episodes, 102839 frames, 29746 real frames
    2026-12-24 22:12:31 chain_plan start, natural real share 0.2892
    2026-12-25 13:18:34 chain_plan done: .../sg2_1223/results.md; failed: none
    ```

    | Queue | Runs | Took |
    |---|---|---|
    | `chain_plan` (E0-E4) | 10 runs of 8000 steps | 12-24 22:12 to 12-25 13:18 (15 h) |
    | `chain_more` (E5, E6) | 4 | 12-25 13:18 to 18:15 (5 h) |
    | `chain_e9` | 4 | 18:15 to 22:43 (4.5 h) |
    | `chain_rb` (E8, E7) | 4 | 22:44 to 12-26 02:54 (4 h) |
    | `chain_e9_s3` | 2 | 02:55 to 05:05 (2 h) |

    | If it fails | Cause | Fix |
    |---|---|---|
    | `not started: N GB free, needs 10` | disk full | free space; the chain resumes |
    | `GPU busy or STOP` | another job, or the STOP file | free the GPU, remove `STOP` |
    | `STOP file present` | left over from a stop | delete `sg2_1223/STOP` |
    | `FAILED (exit 97)` | GPU or RAM guard | close memory users; run the chain again |

=== "Real code"

    ```python linenums="51" title="aiworker_robot/experiments/sg2_1223/plan/train_plan.py, lines 51-64 (real share)"
    --8<-- "experiments/sg2_1223/plan/train_plan.py:51:64"
    ```

## Results

=== "Idea"

    **In one line:** no sim round is clearly better than real only.

    <!-- no-diagram: the table shows it -->

    Left-hand error in cm, asked 3.3 s (49 frames) before the grasp. Lower is better. "Old" = 8 held-out episodes
    of 12-18, "new" = 6 of 12-23. Offline only. Gaps under about 0.5 cm are noise.
    Source: `<ft>/sg2_1223/results.md`.

    | Run | Seeds | Old | New |
    |---|---|---|---|
    | real only | 3 | 3.8 | 4.9 |
    | real only (first two seeds, as in the ledger) | 2 | 3.6 | 4.7 |
    | + 200 sim, flat look | 2 | 3.9 | 4.6 |
    | + 200 sim, room 3.8 cm too high | 2 | 4.7 | 6.9 |
    | E0 | 2 | 4.5 | 5.0 |
    | E1, 50 % real | 2 | 4.3 | 5.1 |
    | E1, 80 % real | 2 | 3.4 | 5.8 |
    | E2 | 2 | 4.7 | 5.6 |
    | E3 | 2 | 4.4 | 5.5 |
    | E4 | 2 | 4.5 | 5.1 |
    | E5 | 2 | 4.7 | 5.2 |
    | E6 | 2 | 4.5 | 5.2 |
    | E7 | 2 | 18.5 | 7.1 |
    | E8 | 2 | 17.7 | 7.1 |
    | E9a | 3 | 4.1 | 4.9 |
    | E9b | 3 | 4.5 | 5.7 |
    | ACT, real only | 3 | 3.6 | 4.2 |

    - No sim round is clearly better than real only.
    - E7 and E8 are much worse on the new day too (7.1 cm). Keep both recording days.
    - **Why we think so:** the differences between sim rounds are mostly within 0.5 cm, and the seeds of one run differ as
      much (E0 old day: 5.4 and 3.7 cm).

=== "Real code"

    ```python linenums="40" title="aiworker_robot/experiments/sg2_1223/make_results.py, lines 40-55 (one row per run, mean over seeds)"
    --8<-- "experiments/sg2_1223/make_results.py:40:55"
    ```

## Closed loop inside the simulator

=== "Idea"

    **In one line:** inside the sim, sim-trained models do better.

    <!-- no-diagram: the table shows it -->

    The policy drives the simulated robot until the task ends. It **favours sim-trained models** and says **nothing** about
    the real robot.

    ```bash
    bash "$FT_ROOT/sg2_1223/sim_eval_1226/chain.sh" 4        # 4 parallel processes; finished episodes are skipped
    "$FT_ROOT/lerobot05/bin/python" "$FT_ROOT/sg2_1223/sim_eval_1226/summarize.py"
    ```

    The two scripts hold paths of the training PC (checkpoint folder, sim Python); edit them first. The run of
    2026-12-26 took about 1.5 h (seed 2 of each model, 50 episodes per cell, inside and outside the demos' bottle places).

    | Model | Successes of 50, inside demo places (95 % interval) | Outside |
    |---|---|---|
    | real only | 10 (11-33 %) | 4 (3-19 %) |
    | E9a (real only, phase weighted) | 12 (14-37 %) | 1 (0-10 %) |
    | E0 | 24 (35-61 %) | 9 (10-31 %) |
    | E1, 80 % real | 24 (35-61 %) | 12 (14-37 %) |
    | E2 | 19 (26-52 %) | 25 (37-63 %) |
    | E6 | 35 (56-81 %) | 20 (28-54 %) |

    - In the sim, more sim data (E6) is best inside, and sim places outside the demos (E2) is best outside.
    - Many handover failures were the client stopping the run on a right-arm "jump".

    Source: `<ft>/sg2_1223/sim_eval_1226`.

=== "Real code"

    ```python linenums="27" title="aiworker_robot/experiments/sg2_1223/sim_eval_1226/run_eval.py, lines 27-33 (the outside test)"
    --8<-- "experiments/sg2_1223/sim_eval_1226/run_eval.py:27:33"
    ```

## Real robot, sim-trained models

<!-- no-code: outcome labels of a few real runs, no code of its own -->

2026-12-28. **An AI agent labelled the outcomes from recorded images, not a person.** Very few runs, not at matched bottle
places. Source: `<ft>/real_1228/labels.csv`.

| Model | Full task / counted runs |
|---|---|
| vision LoRA + sim | 3 / 4 |
| 1000 sim episodes | 3 / 4 |

This is too few to say that sim helps or hurts. See [Real robot](real-robot.md).

## Why sim helped little

=== "Idea"

    **In one line:** swapping real images for sim renders moves the predicted hand.

    ![Swapping real images for sim images moves the predicted hand](img/exp-07-swap.svg)

    We kept state and noise, replaced real images by sim renders, and measured how far the predicted hand moved.
    Seed 1, 14 held-out episodes, 49 frames before the grasp, offline, 2026-12-26.
    Source: `<ft>/sg2_1223/dissect/causal/analyze.log`.

    To reproduce (needs the E0 and E6 checkpoints):

    ```bash
    cd "$FT_ROOT/sg2_1223/dissect/causal"
    "$FT_ROOT/lerobot05/bin/python" dump.py          # step 0: joints, grasp frames -> eps.npz
    <sim python> render.py                           # step 1: paired sim images -> sim.npz
    "$FT_ROOT/lerobot05/bin/python" predict.py m13   # step 2: predictions, CPU
    "$FT_ROOT/lerobot05/bin/python" predict.py m2    # features for the linear probe
    "$FT_ROOT/lerobot05/bin/python" analyze.py       # step 3: the numbers below
    ```

    | Images swapped | Real-only model | E0 | E6 |
    |---|---|---|---|
    | all three cameras | 12.7 cm | 8.5 cm | 9.3 cm |
    | head only | 6.1 cm | 5.3 cm | 5.9 cm |
    | left wrist only | 5.3 cm | 4.2 cm | 4.3 cm |
    | right wrist only | 1.1 cm | 1.5 cm | 1.7 cm |
    | sampling noise (4 against 4 draws) | 0.8 cm | 2.0 cm | 1.9 cm |

    So a model does not read a sim image like a real one, even after co-training.

=== "Real code"

    ```python linenums="136" title="aiworker_robot/experiments/sg2_1223/dissect/causal/predict.py, lines 136-141 (the image variants)"
    --8<-- "experiments/sg2_1223/dissect/causal/predict.py:136:141"
    ```

## What we found about the sim-real gap

<!-- no-code: findings of the probes; their scripts are under Why sim helped little -->

| Question | Finding |
|---|---|
| Does the frozen vision part lose the bottle? | No: a linear probe finds it within 3-3.7 cm at every stage |
| Do co-trained models use the images better? | No clear sign: they do not use what they have |
| Is a moved bottle followed? | About half inside the demo places, a fifth outside; co-training no better |
| Is a sim camera mounted wrong? | No fault found: a re-fit left a 9-15 cm hand difference |
| Which image part causes the gap? | No single part (bottle, arm, background) removes more than a third; colour matching under 1 cm |
| All parts pasted together? | Stopped before a result: not measured |

Sources: `aiworker_robot/docs/vla_lessons.md` (ledger) and `<ft>/sg2_1223/dissect/causal`.

## Check before you train on sim data

<!-- no-code: a gate list; the pose script is under Sim scenes and sets -->

| Gate | Pass when | State on 2026-12-27 |
|---|---|---|
| poses | sim grasp within 1 cm of real, spread too | passed for the fixed room |
| images | swapping real for sim images moves the hand little | **not passed** (8-14 cm) |
| days | every real recording day is copied, by its share | done from E0 |

- Suspected cause (inferred): appearance of bottle, light and scene.
- Not tried: demos that start off-course and correct towards the bottle.

Every script: [Experiment scripts](../80-reference/experiments.md).

## Sources and status

<!-- no-code: sources list -->

| Item | State |
|---|---|
| Read | `sim/handover/`, `experiments/sg2_1223/`; `docs/vla_lessons.md`; outputs under `<ft>` |
| **Not run** | every command on this page; the scripts were not re-run after the copy |
| Not recorded | the sim Python package list; the generation command of the flat set |
| Not measured | all image parts pasted together; matched real-robot comparison |
