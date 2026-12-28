# Diagnosis: how the failures were analysed

**Level: Understand.** For someone asking why a policy misses. Read [First rounds](first-rounds.md) first.

**In one sentence:** probes change one input of a trained policy on recorded frames and measure what moves.

The probes that asked **why** the policy missed the bottle, and the wrong answers they gave first.
A **probe** runs a trained policy on recorded frames, changes one thing and measures what moves. No robot moves.

![The measure changed from eval loss, to the first frame, to the grasp time, to centimetres, to swapping parts](img/exp-06-measure.svg)

The rounds these probes scored: [First rounds](first-rounds.md). The words used there apply here.

!!! note "About the commands"
    The scripts were copied into `experiments/` and **not re-run after the copy**. No command on this page was run while
    writing it. Numbers come from the outputs of the original runs.

## Before you probe

=== "Idea"

    **In one line:** have the data, checkpoints, robot model and a free GPU; build the references once.

    <!-- no-diagram: the table shows it -->

    | Need | How |
    |---|---|
    | the training folder and Python | [First rounds, "Before the first round"](first-rounds.md) (`FT_ROOT`, `WORK_ROOT`, scripts copied to `$FT_ROOT`) |
    | the v5 data set | `$FT_ROOT/data_v5/lerobot/sg2_bin_v5_green` (59 episodes; 8 held out: 3, 10, 17, 25, 32, 39, 46, 54) |
    | trained checkpoints | `$FT_ROOT/runs/<name>/checkpoints/<step>/pretrained_model` |
    | the robot model (URDF) | `$WORK_ROOT/aiworker_robot/profile/ffw_sg2/ffw_sg2_follower.urdf`, for results in cm |
    | a free GPU | the `run_*.sh` wrappers skip when more than 14000 MiB are in use |

    ### Build the references (once)

    **Why:** every grasp probe needs to know where the bottle stands and when the grasp happens.

    ```bash
    cd "$FT_ROOT"
    lerobot05/bin/python analysis/bottle_map.py     # green-blob detection on the first head frame, CPU
    lerobot05/bin/python analysis/grasp_pose.py     # grasp frame and the 7 joint angles there
    cp analysis/out/grasp_pose.json analysis/       # probe_grasp.py reads analysis/grasp_pose.json
    ```

    **Check:** open `analysis/out/bottle_map_ep00.jpg` and look that the mark sits on the bottle.
    `analysis/out/grasp_pose.json` shows `"arms": {"l": 59, "r": 0}` for the original data.

    | If it fails | Cause | Fix |
    |---|---|---|
    | the mark is on another green thing | the detector takes the largest green blob | clear other green objects, or edit the found position |
    | `"r"` is not 0 | the analysis picked the arm by gripper range | keep the left arm, see below |

=== "Real code"

    ```bash linenums="10" title="aiworker_robot/experiments/analysis/run_grasp.sh, lines 10-11 (skip when the GPU is busy)"
    --8<-- "experiments/analysis/run_grasp.sh:10:11"
    ```

## Why the measure changed

<!-- no-code: a table of past measures; the current probes are in the sections below -->

| Measure | Problem found | Replaced by |
|---|---|---|
| eval loss | does not say if the arm aims at the bottle; disagrees with the grasp error | a behaviour probe |
| edit the head image only | every policy changes little, so "it ignores the images" was too strong | swap all cameras; move only the bottle |
| pose 40-49 steps after the **first** frame | the grasp is around frame 121 (8 s); the chunk (50 predicted actions) ends at 3.3 s | ask 49 frames before the grasp |
| "the arm with the larger gripper range" | both grippers move in every demo; the right arm was picked in 53 demos | the left arm, checked on all 59 |
| radians | the same error can be 1.6 cm or 3.9 cm at the gripper | cm at the gripper (robot model, URDF) |
| one number, no reference | a small error can be what a trivial answer also gets | baselines on the same episodes |
| one seed, one checkpoint | checkpoints of one run differ as much as methods | 3-4 seeds, step fixed first |
| 8 held-out demos of one day | a second recording day behaves differently | 14 held out (8 old day, 6 new day) |

## Check the data before blaming the model

=== "Idea"

    **In one line:** a straight line on the bottle shows the rule is in the data.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | Does the recorded grasp pose depend on the bottle position at all? |
    | Hypothesis | if it does not, no policy can learn to aim |
    | Method | a straight line from bottle position to grasp pose, leave-one-out (fit on all but one demo, test on that one) |
    | Time | seconds, CPU (the command is in "Build the references") |

    | Fit on recorded demos (59) | Value |
    |---|---|
    | R2 of a straight line, leave-one-out | 0.76 |
    | R2 on the 8 held-out demos | 0.77 |
    | grasp error: always the mean pose | 0.101 rad |
    | grasp error: straight line on the bottle | 0.045 rad |

    R2 is the share of the variation that the line explains (1 = all). Source: `<ft>/analysis/out/grasp_pose.json`.
    The notes quote 0.77 as leave-one-out; the file says 0.76.

    - **Result:** the rule "bottle here, arm there" **is in the data**.
    - **Why we think so:** the line halves the error of the mean pose.

    The arm choice is written down in the code, because it once produced a false conclusion:

=== "Real code"

    ```python linenums="21" title="aiworker_robot/experiments/analysis/grasp_pose.py, lines 21-29 (arm and grasp frame)"
    --8<-- "experiments/analysis/grasp_pose.py:21:29"
    ```

## Swap probe: what does the policy listen to?

=== "Idea"

    **In one line:** put another demo's state or cameras in, and see what moves.

    ![One input of episode A is replaced by that of episode B; the change of the answer is measured](img/exp-06-swap.svg)

    | | |
    |---|---|
    | Question | Does the answer depend on the cameras or on the joint state? |
    | Hypothesis | a policy that aims at the bottle changes when the cameras change |
    | Changed | at the same moment, the state (or all three cameras) of the next held-out demo is put in |
    | Script | `analysis/probe_grasp.py`; one run also gives the grasp error and the bottle edits below |
    | Time | a few minutes per checkpoint (all three probes of one SmolVLA run took about 5 min) |

    ```bash
    cd "$FT_ROOT"
    # each argument: "label run step"  ->  analysis/out/grasp_<label>.json
    GRASP_AHEAD=49 bash analysis/run_grasp.sh "a49_act_20000 act_sg2_bin_v5 020000" \
        "a49_v5_5000 pi05_sg2_bin_v5_green 005000" "a49_sd_smolvla_002000 sd_smolvla 002000"
    ```

    **What you should see:** a line `grasp a49_act_20000 exit 0` and the JSON with `val.model` (grasp error),
    `swap.state`, `swap.cameras` and `swap.true_diff`.

    | Policy (grasp probe, 8 demos, 1 seed) | Joint state swapped (rad) | 3 cameras swapped (rad) |
    |---|---|---|
    | ACT | 0.038 | 0.162 |
    | pi0.5 v5 | 0.151 | 0.080 |
    | SmolVLA, state shown (step 2000) | 0.081 | 0.103 |
    | SmolVLA, state hidden 50 % (step 2000) | 0.037 | 0.124 |

    - The two recorded grasp poses differ by 0.155 rad on average. A policy that follows the scene gets near that.
    - Compare rows with each other, not with 0: actions are absolute angles, so some state use is normal.

    Source: `<ft>/analysis/out/grasp_a49_*.json`, `grasp_b49_v5_5000.json`.

    ??? note "Details: the wrong conclusion from swapping one camera"
        The first swap probe (`run_probe.sh LABEL <checkpoint>`, script `probe_ckpt.py`) changed only the head image, at 0,
        1/3 and 2/3 of each demo. For pi0.5 v5 the change was 0.017 rad with the head swapped, 0.065 rad with all cameras,
        0.084 rad with the state. The head-only number led to "pi0.5 hardly looks at the scene". The wrist cameras carry much
        of it. Source: `<ft>/analysis/out/ckpt_c_v5_5000.json`.

=== "Real code"

    ```python linenums="106" title="aiworker_robot/experiments/analysis/probe_grasp.py, lines 106-119 (swap test)"
    --8<-- "experiments/analysis/probe_grasp.py:106:119"
    ```

## Object edit tests: move or erase the bottle

=== "Idea"

    **In one line:** edit only the bottle and check whether the arm follows.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | Does the arm follow the bottle when only the bottle changes? |
    | Hypothesis | a policy that follows the bottle moves its aim as the demos do |
    | Changed | only the head image, around the bottle |
    | Script | `probe_grasp.py` (same run as above); `probe_object.py` through `run_object.sh "label run step"` |

    | Test (on the head image) | What it asks | Control |
    |---|---|---|
    | paint the bottle out | does the answer change? | paint a patch of table elsewhere |
    | move it 60 px left and right | does the arm follow? `follow` 1 = like the demos, 0 = not at all | - |

    | Policy (grasp probe) | follow | bottle removed (rad) | control (rad) |
    |---|---|---|---|
    | pi0.5 v5, step 5000 | 0.05 | 0.019 | 0.006 |
    | ACT, step 20000 | 0.18 | 0.034 | 0.016 |
    | SmolVLA, state shown, step 2000 | 0.03 | 0.119 | 0.011 |
    | SmolVLA, state hidden 50 %, step 3000 | 0.12 | 0.149 | 0.015 |

    1 seed each. Source: the `edit` field of `<ft>/analysis/out/grasp_a49_*.json`.

    - **Result:** removing the bottle moves the answer more than the control, but no policy follows a moved bottle well.
    - An edited image looks unnatural, and only the head camera is edited: read the numbers as a direction, not a size.

    ??? note "Details: the first version, on real-robot images"
        7 runs of 12-18, pi0.5 v4 as served by `vlaserve` (`probe.py`, `probe2.py`, `probe3.py` read a `vla_bin` run folder).
        Check first that the server answers the same for the same seed: `python analysis/sanity.py <run folder name>`.
        White label painted on: at most 0.0057 rad. Bottle moved up to 80 px: 0.0053 rad. With the left wrist camera blacked
        out while reaching, the arms changed by 0.082 rad (head: 0.034, right wrist: 0.050).
        Source: `early_probe.json` of the training report.

=== "Real code"

    ```python linenums="22" title="aiworker_robot/experiments/analysis/probe3.py, lines 22-31 (move the bottle)"
    --8<-- "experiments/analysis/probe3.py:22:31"
    ```

## Grasp-time probe: ask at the hard moment

=== "Idea"

    **In one line:** ask 49 frames before the grasp, not at the first frame.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | Does the policy aim the left arm at the bottle? |
    | Hypothesis | the first tests scored about 0 because they asked too early |
    | Changed | the moment of the question: 49 frames before the grasp instead of the first frame |
    | Command | `GRASP_AHEAD=49 bash analysis/run_grasp.sh ...`; first-frame version: `bash analysis/run_object.sh "label run step"` |

    | "First frame" skill (0 = no better than the average path) | Skill | Grasp-time error (rad) |
    |---|---|---|
    | pi0.5 v5 | -0.19 | 0.063 |
    | ACT | -0.07 | 0.070 |
    | SmolVLA, state hidden (step 3000) | -0.19 | 0.059 |
    | straight line on the bottle | 0.18 | 0.045 |

    - **Wrong conclusion:** "the data holds no bottle information", because every policy scored about 0 at frame 0.
    - **Truth:** at frame 0 the chunk does not reach the grasp. The test looked at the wrong moment.
    - Now: ask 49 frames before the grasp; step 49 of the chunk should be the grasp pose.

    Source: `<ft>/analysis/out/object_*.json`, `grasp_*49*.json`.

    ??? note "Details: 40 frames in the script, 49 in the results"
        The script's default is `GRASP_AHEAD=40`. The quoted results were run with 49. Why it changed is **not recorded**.
        pi0.5 v5 gives 0.060 rad at 40 and 0.063 rad at 49. Always set `GRASP_AHEAD=49`.

=== "Real code"

    ```python linenums="63" title="aiworker_robot/experiments/analysis/probe_grasp.py, lines 63-70 (ask before the grasp)"
    --8<-- "experiments/analysis/probe_grasp.py:63:70"
    ```

## The ruler in centimetres

=== "Idea"

    **In one line:** measure the error at the gripper, in cm, beside baselines.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | Where does the hand go, in cm, far from and near to the grasp? |
    | Hypothesis | the same joint error can mean very different distances; the loss of the bottle happens at one stage |
    | Changed | the measure: joints to gripper position (URDF forward kinematics), 8 draws per question, baselines beside it |
    | Time | about 2 min per checkpoint (13 checkpoints in 27 min) |

    ```bash
    cd "$FT_ROOT"
    bash analysis/run_cm.sh "sd_smolvla_s1_3000 sd_smolvla_s1 003000" "nh_smolvla_s1_3000 nh_smolvla_s1 003000" \
        "act_20000 act_sg2_bin_v5 020000"           # -> analysis/out/cm_<label>.json and .npz
    CM_QUICK=1 bash analysis/run_cm.sh "quick sd_smolvla 003000"   # 2 episodes, 2 draws: a fast test
    ```

    | Asked before the grasp | SmolVLA hidden | SmolVLA shown | ACT | Line on the bottle | Line on the joint state |
    |---|---|---|---|---|---|
    | 100 frames | 3.1-3.4 cm | 3.7-3.8 cm | 3.4 cm | 3.0 cm | 15 cm |
    | 49 frames | 4.0-4.5 cm | 6.0-7.1 cm | 3.8 cm | 1.8 cm | 4.9 cm |

    - Far away, every policy is as good as "knows where the bottle is".
    - The weak part is the **last approach**. Without hiding, the policy drifts to the joint state there.
    - SmolVLA samples its action: two draws differ by 1.1-1.9 cm. ACT has no draws.
    - Kinematics come from the URDF and were not checked on the real robot. An independent calculation gave 9.9 cm instead of
      15 cm for the joint-state line.

    Source: `aiworker_robot/docs/vla_lessons.md` section 2, `<ft>/analysis/out/cm_*.json`.

    ??? note "Details: how far each swapped input moves the gripper toward the other target (49 frames before, 1 seed)"
        1 = all the way. Hidden state: head 0.51, wrists 0.19, state 0.18. Shown state: head 0.14, wrists 0.06, state 0.62.
        ACT: head 0.62, wrists 0.11, state 0.17. The other demo is the held-out one with the farthest bottle.
        Source: `<ft>/analysis/out/cm_sd_smolvla_s1_3000.json`, `cm_nh_smolvla_s1_3000.json`, `cm_act_20000.json`.

=== "Real code"

    ```python linenums="189" title="aiworker_robot/experiments/analysis/probe_cm.py, lines 189-195 (bias and spread in cm)"
    --8<-- "experiments/analysis/probe_cm.py:189:195"
    ```

## A test a trivial answer also passes tells nothing

<!-- no-code: a rule for judging tests, no code of its own -->

| Criterion | Why it looked good | Why it is empty |
|---|---|---|
| "right gripper closes, then left opens" | every policy does it | the mean chunk of the training demos does it too |
| predicting the handover pose | error below the mean pose | the operator chooses it freely: R2 about 0 on the bottle and on the grasp pose |

So the handover cannot be judged offline. It needs a real-robot trial.
**Rule:** run every baseline (mean pose, stand still, a line, the nearest demo) through the same test.

## Per-part dissection (78 demos, 12-23 to 12-27)

=== "Idea"

    **In one line:** each part of the model was tested alone.

    The later model (SmolVLA, state hidden, 78 real demos, 14 held out) still missed by about 4 cm. Each part was tested alone.

    ![Probes along the chain: camera images, frozen vision, action expert, predicted hand, and the arm's own pose](img/exp-06-parts.svg)

    | Question | Probe | Result (cm = left hand) | Conclusion |
    |---|---|---|---|
    | Sampling noise? | 1 draw against 8 draws | 3.79 against 3.63 | not the cause |
    | Underfitting? | error on training demos | 1.8 train; 3.6 / 4.7 held out (old / new day) | not underfit |
    | Is the image enough? | quadratic fit on the bottle pixel | 1.9 / 1.3 | the image has the position |
    | Does frozen vision lose the bottle? | linear probe per stage (a straight-line read-out from the features) | 3-3.7 at every stage | no |
    | Is the bottle used? | erase it from the head image (real-only) | hand moves 11.9 (control 0.6) | yes |
    | Better than copying? | nearest training demo | policy 4.1-5.8; lookup 2.9; pixel fit 1.6 | no |
    | New places? | move the bottle | follows about 1/2 inside the demo places, 1/5 outside | weak generalisation |
    | Which word? | change the task text | hand moves about 1 | the text hardly matters |

    Old / new day = the 12-18 / 12-23 held-out demos. 2 seeds in most rows, offline, gaps under 0.5 cm are noise.
    The nearest-demo row: real-only 4.1, two sim co-trained models 5.5 and 5.8 (1 seed each).

    **To reproduce the part that is in the repository** (needs the [simulation runs](simulation.md)):

    ```bash
    cd "$FT_ROOT/sg2_1223/dissect"
    bash run.sh probe_inputs.py smolvla_1223_s1:008000 smolvla_1223_s2:008000   # -> inputs_<run>.json
    bash run.sh report.py          # tables: error per phase and joint, input swaps
    bash run.sh features.py        # what the image encoders hold -> features.json
    bash run.sh pose_stats.py      # sim against real poses
    bash run.sh bias_check.py      # is a constant offset the cause of the sim models' extra error?
    ```

    | Source (under `<ft>/sg2_1223/dissect`) | In the repository? |
    |---|---|
    | `probe_inputs.py`, `features.py`, `pose_stats.py`, `bias_check.py`, `report.py` | yes, `experiments/sg2_1223/dissect/` |
    | `causal/`, `grasp_error/`, `bottleneck/`, `layers/` | yes, the scripts; their outputs stay under `<ft>` |

    ```bash
    cd "$FT_ROOT/sg2_1223/dissect"
    bash run.sh grasp_error/predict.py && bash run.sh grasp_error/analyze.py   # training against held-out error, bottle edits
    bash run.sh layers/layers.py                                               # where position precision is lost, per layer
    # bottleneck/: render.py (sim Python), then predict.py (CPU, stops itself under 15 GB free RAM), then analyze.py
    ```

    Every variant of a sample gets the same noise, so a change comes from the swapped input only:

    ??? note "Details: rules written before the run"
        The bottleneck study wrote its reading rules first (`bottleneck/prereg.txt`, "before any new prediction was computed"):
        what share counts as "the arm decides", when a hidden region "matters" (at least 1 cm more than its control),
        and when a lookup of the nearest demo explains the answer. Writing the rule first stops a result being read to fit.

=== "Real code"

    ```python linenums="30" title="aiworker_robot/experiments/sg2_1223/dissect/probe_inputs.py, lines 30-43 (the variants)"
    --8<-- "experiments/sg2_1223/dissect/probe_inputs.py:30:43"
    ```

## Why simulated images did not help

=== "Idea"

    **In one line:** sim images are not read like real ones.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | Does a policy read a sim render like a real image? |
    | Hypothesis | if yes, swapping real for sim images barely moves the hand |
    | Changed | the images only; state and noise kept |
    | Date | 2026-12-26, 14 held-out episodes |

    | Probe (14 held-out, 2 seeds) | Result |
    |---|---|
    | give the real-only policy sim images instead of real | hand moves 12.7 cm, error 4.0 to 14.7 cm (seed 1) |
    | same, policies co-trained with sim | hand moves 8.5-9.3 cm |
    | one part of the sim image replaced by the real one | no part removes more than a third of the difference |
    | colour matching | changes under 1 cm |
    | sim images, arm pose against bottle, 49 frames before | arm share 0.05 (real-only), 0.59-0.61 (co-trained) |
    | re-fit the sim camera mounts | difference not smaller: no camera fault found |
    | all parts pasted together | stopped before a result: **not measured** |

    - Sim images are not read like real ones, mostly in height.
    - In sim images the co-trained models follow the arm's own heading, not the bottle.
    - Suspected, not proven: appearance (bottle, light, scene).

    The scripts are in `experiments/sg2_1223/dissect/causal/`; their order and the table by camera are on
    [Simulation](simulation.md). Sources: `aiworker_robot/docs/vla_lessons.md` (ledger), `<ft>/sg2_1223/dissect/causal`.

    The sim poses themselves were also compared with the real ones before training on them:

=== "Real code"

    ```python linenums="8" title="aiworker_robot/experiments/sg2_1223/dissect/pose_stats.py, lines 8-12 (hand positions)"
    --8<-- "experiments/sg2_1223/dissect/pose_stats.py:8:12"
    ```

## Old-data models on a new day

=== "Idea"

    **In one line:** a model of one day does worse on the next day.

    <!-- no-diagram: the table shows it -->

    | | |
    |---|---|
    | Question | How well does a model trained on one day work on the next recording day? |
    | Method | models of 12-18 data scored on all 33 demos of 12-23, on CPU so a running training is not disturbed |
    | Command | `bash $FT_ROOT/sg2_1223/old_on_new/queue.sh`, then `split.py` for the summary table |

    | Scored on | Error |
    |---|---|
    | own day | 3.6-4 cm |
    | 33 demos of the new day | 7.6-8.3 cm |

    A lift that stands 5 cm lower explains part of it (ACT). The rest grows with the distance to the old bottle places.
    Source: `docs/vla_lessons.md` (ledger).

=== "Real code"

    ```bash linenums="3" title="aiworker_robot/experiments/sg2_1223/old_on_new/queue.sh, lines 3-8 (asks, prompts, one evaluation)"
    --8<-- "experiments/sg2_1223/old_on_new/queue.sh:3:8"
    ```

## Wrong conclusions that were later corrected

<!-- no-code: history of claims and how they were corrected -->

| First claim | Truth | How it was found |
|---|---|---|
| The data has no bottle information | a line explains R2 0.77; the test asked at the wrong moment | fit on the data, ask at grasp time |
| The bottle moves in a narrow band: record more places | the whole reachable area was recorded; demos per place are missing | ask the person who recorded |
| The arm grasps with one pose for every bottle | the right arm was analysed in 53 demos; left arm: Spearman 0.64 | the left arm grasps in all 59 |
| pi0.5 hardly looks at the images | only the head was swapped | swap all cameras |
| 0.050 rad is what state hiding reaches | 4 seeds: 0.057-0.062 | repeat with seeds |
| Robot logs do not show the hand following the bottle | they do: SmolVLA hidden is 3.8 cm from the bottle line (mean pose 8.5 cm), 50 runs of 12-21/22 | find the bottle in the first image |
| MolmoAct2 does not fit 24 GB | stored as fp32 (21.8 GB); about 11 GB in bf16 (estimate) | read the weight type |

??? note "Details: the robot-log number"
    It compares the hand position when the left gripper closes with a line fitted on the demos.
    The line itself has an error, the head camera may have moved between days, and it is not a success rate.
    Source: training report, `robot.json`.

## Checklist for your own failure

<!-- no-code: a checklist, the probes are shown above -->

| Step | Do |
|---|---|
| 1 | fit the data: does the target depend on what you think (R2)? |
| 2 | pick the moment where the decision is made, not the first frame |
| 3 | measure in cm at the hand |
| 4 | run trivial baselines through the same test |
| 5 | swap one input at a time, then all cameras together |
| 6 | repeat with 3 seeds at a step fixed in advance |
| 7 | then try it on the robot |

## Still not known

<!-- no-code: open points, nothing to show -->

| Open point | Why |
|---|---|
| Truly new bottle places | each held-out place is 9-19 px from a training place (first set) |
| Real-robot effect of any probe | probes are offline; real runs (2026-12-28) are too few to rank models |
| Real-run outcomes | labels were assigned by an **AI agent** looking at recorded images, not by a person |
| pi0.5 | 1 seed per setting |
| The experiment scripts | copied into the repository, **not re-run** after the copy |

## Sources and status

<!-- no-code: sources list -->

| Item | State |
|---|---|
| Read | `experiments/analysis/`, `experiments/sg2_1223/`; `docs/vla_lessons.md`; outputs under `<ft>` |
| **Not run** | every command on this page; the scripts were not re-run after the copy |
| Not measured | real-robot effect of any probe (see "Still not known") |

Next: [Simulation](simulation.md). Every script: [Experiment scripts](../80-reference/experiments.md).
