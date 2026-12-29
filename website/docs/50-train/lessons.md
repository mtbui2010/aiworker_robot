# Lessons

**Level: Understand.** For anyone who plans the next experiment or a new task. Read this before [model changes](model-changes.md).

**In one sentence:** what helped, what did not, what we got wrong, and a start-to-end checklist for a new task.

![The working order: check the data, run baselines, repeat seeds, measure in cm, try the robot](img/exp-10-method.svg)

## Words used here

<!-- no-code: glossary table -->

| Word | Meaning |
|---|---|
| Baseline | a trivial answer every model must beat: average pose, nearest demo, a straight line on the object position |
| Held-out | episodes not used for training |
| Seed | the random start of a run; repeat with 2-3 to see the spread |
| "cm" | left-hand error 49 frames before the grasp, old day / new day held-out, offline, unless stated |
| Noise | gaps under about 0.5 cm are noise |

## 1. What helped

=== "Idea"

    **In one line:** five changes with evidence, each with its limit.

    <!-- no-diagram: an evidence table -->

    | Change | Evidence | Caveat |
    |---|---|---|
    | Hide the joint state in 50% of SmolVLA training samples | grasp error 0.057-0.062 rad (4 seeds) against 0.087-0.095 (3 seeds); 8 held-out demos | did not help pi0.5 (1 seed) |
    | More demos | 13 episodes: about 0.13 rad; 51 episodes: about 0.060 rad | 1-2 seeds at the small sizes |
    | Keep both recording days | newest day only: 17.7 / 7.1 cm; both days: 3.8 / 4.9 cm | offline |
    | Vision LoRA rank 16 | 3.1 / 4.2 cm against 3.8 / 4.9 cm (2 and 3 seeds) | small gain, near the noise |
    | Relative actions, on an unseen table strip | 6.8 cm against 10.9 cm absolute (2 seeds each) | 5.3 / 5.1 cm on the usual held-out sets, so worse there |

    Sources: `<ft>/sg2_1223/results.md`, `docs/vla_lessons.md`.

    The one change that clearly worked is a small wrapper, not a patch of the training library.

    ??? note "Details: why hiding the state helps"
        The next joint target is close to the current joint values. So a model can copy "where my arm is now" and ignore the
        cameras. Its loss still looks fine. Hiding the state half of the time forces it to use the images. Measure it with the
        [swap probe](diagnosis.md#swap-probe-what-does-the-policy-listen-to).

=== "Real code"

    ```python linenums="19" title="aiworker_robot/experiments/sg2_1223/train_statedrop.py, lines 19-27 (hide the state)"
    --8<-- "experiments/sg2_1223/train_statedrop.py:19:27"
    ```

## 2. What did not help

<!-- no-code: a result table; the scripts are linked from the model changes page -->

| Idea | Evidence (cm: old / new day) | Seeds |
|---|---|---|
| Bottle coordinates in the state; masked head image | no consistent gain (8 held-out, rad) | 1 |
| Extra task "guess the bottle position" | 0.057-0.064 rad, same as hiding alone | 3 |
| Sim co-training (several shares and sizes) | 3.4-4.7 / 4.6-5.8 against 3.6 / 4.7 real only; no share clearly wins | 2 |
| Heavier sampling at grasp and hand-over | 4.1 / 4.9 against 3.8 / 4.9 | 3 |
| Train the vision-to-language connector | 4.0 / 7.0 against 3.8 / 4.9 | 2 |
| Vision LoRA rank 64 | 4.0 / 5.1 | 2 |
| LoRA on the action expert instead of full training | 3.7 / 5.8 against 4.0 / 5.1 | 2 |
| Action expert in fp32 | 3.9 / 4.9 against 3.8 / 4.9 | 3 |
| Merge older data of another style | about the same | 2 |

??? note "Details: the sim result needs care"
    In closed loop inside the MuJoCo scene, sim-trained models did better: 35 of 50 inside and 20 of 50 outside (the demos'
    bottle places). Real only scored 10 and 4. That test favours sim-trained models and says nothing about the real robot.
    The 3.6 / 4.7 cm baseline is the 2-seed value of that round; with 3 seeds it is 3.8 / 4.9.

??? note "Details: ledger out of date"
    `docs/vla_lessons.md` still lists fp32 and relative actions as "no result yet" in one row.
    `results.md` has both, and these pages use those numbers.

## 3. Mistakes and how each was caught

=== "Idea"

    **In one line:** each wrong belief was caught by looking at data, images or poses.

    <!-- no-diagram: a mistake table -->

    | What we believed or did | The truth | Caught by |
    |---|---|---|
    | The data has no information on the bottle position | a straight line on the bottle explains R2 0.77 of the grasp pose; we asked at the wrong frame | checking the rule on the data, then asking at grasp time |
    | Record more bottle places, further right and far | the whole reachable area was recorded; demos per place were missing | asking the person who recorded |
    | The arm grasps the same way wherever the bottle is | the script picked the right arm in 53 episodes; the left arm grasps | reading which arm grasps |
    | pi0.5 hardly looks at the scene | only the head image had been swapped | swapping all three cameras, moving only the bottle |
    | Robot logs do not show the hand following the bottle | they do, once the bottle place is measured per run | finding the bottle in each run's first image |
    | One checkpoint at 0.050 rad shows the level | 4 seeds give 0.057-0.062 rad | more seeds |
    | Lowest eval loss means best policy | grasp error and loss moved in opposite directions | probing every checkpoint |
    | MolmoAct2 does not fit in 24 GB | stored as fp32; about 11 GB in bf16 (estimate) | reading the weight type |
    | The sim room look was fine | it lifted the hand 3.8 cm and the policy learned it | comparing sim and real poses |
    | Wrist images rotated 270 degrees, as the recorder said | 90 degrees; 270 gives upside-down images | looking at the images |
    | Motion service is fine for policy commands | 1.6 commands per second | the arms barely moving; measuring the command rate |
    | Run probes beside training | the guard stopped training; about 1 h lost | the guard log |

    Check a sim set against real poses before training on it.

=== "Real code"

    ```python linenums="30" title="aiworker_robot/experiments/sg2_1223/dissect/pose_stats.py, lines 30-39 (approach distance)"
    --8<-- "experiments/sg2_1223/dissect/pose_stats.py:30:39"
    ```

## 4. Checklist for a new task, start to end

<!-- no-code: a checklist; each step links to its page -->

![A new task: define, record, train, score offline, try the robot](img/exp-10-newtask.svg)

Do the phases in order. Do not start a phase until the one before passes.

### Phase A: define the task (before recording)

| # | Do this | How | Pass when |
|---|---|---|---|
| A1 | Write one prompt | the same text in data, training and run | one sentence, never changed |
| A2 | Fix which arm does what | ask the operator; write it down | each step has one arm |
| A3 | Fix one start pose and lift height | a dashboard button, for example `Ready Back` | every demo and run can start from it |
| A4 | Define success in stages | for bin: grasp, hand-over, in the bin | a person can judge each stage |
| A5 | Set up the software | [set up](../30-software/setup.md) | `make test` green; sim or robot answers |

### Phase B: record and check the data

| # | Do this | How | Pass when |
|---|---|---|---|
| B1 | Record 2-3 test demos | [dashboard and demos](../30-software/dashboard-and-demos.md) | files appear, three cameras, 16-D state |
| B2 | Look at the images | open the frames | rotation, left/right and colour are right |
| B3 | Vary object places; note demos per place | about 10 per place is advice of the LeRobot docs, not measured here | the reachable area is covered |
| B4 | Record on more than one day | same start pose and lift | each day is in the data |
| B5 | Clean and trim | [the data](data.md#clean-the-raw-episodes) | long pauses cut, report read |
| B6 | Check the target depends on the input | a straight line from object position to grasp pose | it beats the average pose |
| B7 | Set aside held-out episodes of **each** day | 6-8 per day | never used in training |

### Phase C: train

| # | Do this | How | Pass when |
|---|---|---|---|
| C1 | Export to a LeRobot set | [pipeline](pipeline.md#commands-step-by-step) | the verify script passes |
| C2 | Read the ledger `docs/vla_lessons.md` | do not repeat a failed idea | your change is not in it |
| C3 | Smoke test | 20-60 steps plus one scoring | it runs and scores |
| C4 | Train the base recipe first | SmolVLA, state hidden 50%, 8000 steps | loss falls, checkpoint saved |
| C5 | 2-3 seeds | same config, other seeds | the spread is known |
| C6 | Change one thing at a time | [model changes](model-changes.md) | compared with the same held-out set |

One 8000-step SmolVLA run took about 1 h on our 24 GB GPU.

### Phase D: judge offline

| # | Do this | How | Pass when |
|---|---|---|---|
| D1 | Run the baselines | average pose, nearest demo, line on the object | they are in the same table |
| D2 | Measure in cm at the hand | early and near the grasp | gap over about 0.5 cm and over the seed spread |
| D3 | Check what the policy listens to | [swap probe](diagnosis.md#swap-probe-what-does-the-policy-listen-to) | it follows the cameras |
| D4 | Fix the checkpoint step before looking | for example 8000 | no picking of the best step afterwards |
| D5 | With sim: compare sim poses with real ones | `pose_stats.py` | shift and spread within 1 cm |

### Phase E: the real robot

| # | Do this | How | Pass when |
|---|---|---|---|
| E1 | Make the skill know the task | prompt and start pose in `vla_bin.py`, with tests | a wrong prompt or pose is refused |
| E2 | Serve and check | [real robot, step 1](real-robot.md#step-1-serve-the-checkpoint) | `vlaserve check` passes |
| E3 | Check cameras, dry run | [steps 3 and 4](real-robot.md#step-3-check-the-cameras) | `would_stop` empty |
| E4 | Short run, then full run with `log=True` | a person can cut power | every run has `end.txt` |
| E5 | Same object places and settings for all models | write the places down first | models differ only in the model |
| E6 | A person labels each stage | at the robot, the same day | no unlabelled run |
| E7 | Enough trials | about 25-30 per cell or more | the intervals separate |

The trial count in E7 comes from reports of other teams. We did not measure it.

!!! warning "What a new task needs that the code does not have yet"
    `vla_bin` accepts only the two bottle prompts, the three training start poses, and 16-D two-arm actions. Its done rule
    and the phases of `vla_bin_mix` are written for this task. A new task needs those parts changed and tested.

### When something fails

| Symptom | First suspect | Check |
|---|---|---|
| Offline error no better than the average pose | the data does not hold the answer, or wrong frame asked | B6 |
| Good loss, bad grasp | the model copies the state | D3 |
| Good offline, bad on the robot | camera, start pose, lift, lag | E3, the logs |
| Runs differ a lot | seed or checkpoint noise, object places | C5, E5 |
| Training stops early | GPU or RAM guard, time cap | `status.log` |

## 5. Open questions

<!-- no-code: a list of questions without an answer -->

| Question | Where it stands |
|---|---|
| Which model is best on the real robot? | unknown: 2 to 13 labelled runs per model, places not matched |
| Do the labels hold? | assigned by an AI agent, not checked by a person |
| What about the unlabelled real runs? | logs exist, no outcome labels |
| Why does sim not help offline? | sim images are not read like real ones; cause not found |
| Vision LoRA with relative actions | part of the runs on 119 episodes: training now, no result yet |
| Runs on 119 episodes (absolute, relative, combined) | absolute, 1 seed: 2.9 / 4.0 cm, within noise; the rest still running or waiting |
| Step-to-step delta actions; corrections where the policy fails | not tried |
| Why do runs stop on a jump? | not analysed |
| Do the offline gains show on the robot? | not shown |

??? note "Details: limits of everything above"
    - One dataset, one object, one robot, one 24 GB GPU.
    - Offline tests cannot show a really new bottle place: the nearest training bottle is close.
    - The kinematics come from the URDF and were not checked against the real robot.
    - Scripts in `experiments/` were not re-run after the copy.

## Sources and status

<!-- no-code: sources list -->

Files read: `experiments/sg2_1223/train_statedrop.py`, `experiments/sg2_1223/dissect/pose_stats.py`,
`docs/vla_lessons.md`, `<ft>/sg2_1223/results.md`.

- **Not run:** no training, scoring or robot run was made while writing this page.
- **Not measured:** the advice on demos per place (B3) and the trial count (E7).
- **No result yet:** the runs on 119 episodes, except absolute seed 1001.
