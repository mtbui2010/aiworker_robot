# The data

**Level: Use.** For whoever builds a training set; first do sections 1 to 3 of [the pipeline](pipeline.md#1-the-training-pc).

**In one sentence:** this page takes you from recordings to the two datasets that [the pipeline](pipeline.md) trains and scores on.

| Word | Meaning |
|---|---|
| the task | the left arm grasps the bottle, hands it to the right arm, the right arm drops it in a box |
| episode | one recorded try: three cameras (head, two wrists), state and action |
| state | 16 numbers: measured joint angles |
| action | 16 numbers: commanded joint angles |
| fps | frames per second; training uses 15 |

## The way from a demo to a training set

![Raw episodes, cleaned copy, manifest, exported dataset, training and held-out sets](img/exp-data-raw.svg)

| Folder | What it is | May you change it? |
|---|---|---|
| `raw/<day>/ep_NNNN/` | what the recorder wrote | **never** |
| `edits/` | trims, labels, excluded episodes (from the Data tab) | yes |
| `exports/<name>.json` | the **manifest**: which episodes, how to cut and turn them | yes |
| `lerobot/<name>/` | the exported **LeRobot dataset**, the format the trainer reads | rebuild, do not edit |

Before you start, do sections 1 to 3 of [the pipeline](pipeline.md#1-the-training-pc) (PC, folders, Python environment).
Each terminal needs:

```bash
export PY="$FT_ROOT/lerobot05/bin/python"
export DATA="$WORK_ROOT/aiworker_data/vla_train/<dataset>"     # for example bin_green_bottle_261223
```

![The head camera on the three recording days, people blurred](img/exp-photo-days.jpg)

*The same task on three days (people are blurred): the start pose of the arms and the light differ.*

<!-- no-code: folders and shell setup; the code is in the steps below -->

## 1. Record the demonstrations

**In one line:** the policy copies what a person showed it.

How to start the recorder and record with the leader arms:
[Dashboard control and recording](../30-software/dashboard-and-demos.md#7-record-demonstrations).

| Keep the same for one set | Because |
|---|---|
| start pose of the arms and lift height | the skill refuses a run from an unseen start |
| one prompt text | the policy learns that exact sentence |
| camera positions, table, light | the policy only knows what it saw |
| the labels success / failure | only `success` is exported |

How many: the project trained on 51 + 27 = 78 episodes. With 27 episodes of one day only, the error was 7.1 cm, against
4.7 cm with two days (`docs/vla_lessons.md`, sections 2 and 6). Episodes took 25 to 40 s (median).

**What you should see**, one folder per episode:

```text
<dataset>/raw/<day>/ep_0001/   meta.json  streams.npz  head/  wrist_l/  wrist_r/  DONE
```

**Check** that the recordings are complete (`DONE` is written last):

```bash
ls -d "$DATA"/raw/*/ep_* | wc -l
ls "$DATA"/raw/*/ep_*/DONE | wc -l
```

Expected: the same number twice.

| Symptom | Cause | Fix |
|---|---|---|
| leader arms move, the robot does not follow | 2026-12-09: a loose USB cable | check the cable first |
| fewer `DONE` files than folders | recording interrupted, or a policy episode not yet reviewed | leave them; they are not listed |
| no frames for one camera | the camera node was down | record again |

<!-- no-code: the recorder is used from the dashboard; no code of this step is shown -->

## 2. Look at them in the Data tab

**In one line:** one bad demo teaches a bad habit. Open the dashboard's **Data** tab.

| Do | When |
|---|---|
| play each episode | always |
| trim the start and end | long waits, moving back to the start |
| set the label to failure, or exclude | dropped bottle, a person in the way, restart in the middle |

The Data tab writes only `edits/`. `raw/` stays as recorded. Trimming cuts only the start and end; pauses in the middle are
handled in [step 7](#7-build-the-training-and-held-out-sets).

<!-- no-code: work in the dashboard -->

<a id="clean-the-raw-episodes"></a>

## 3. Clean the raw episodes (optional)

=== "Idea"

    **In one line:** long pauses and dithering teach the policy to wait. The clean step writes a **copy**; the source is only read.

    ![Clean: read accepted episodes, cut or drop, write a copy](img/exp-data-clean.svg)

    ```bash
    cd "$WORK_ROOT/aiworker_robot"
    make bin-data-clean DATA="$DATA" REPORT=1    # report only, writes nothing
    make bin-data-clean DATA="$DATA"             # writes <dataset>_clean next to it
    ```

    Expected, from the tool: `source ...`, `output ...`, then
    `N episodes, M dropped [...]; kept X of Y s; cut ...; K cuts refused`, and a line with the camera rates before and after.

    **Check:** the dropped episodes are the ones you would drop. Play two of the copies in the Data tab.

    | Rule (default) | Effect |
    |---|---|
    | pause of 1 s or more | shortened to 0.5 s |
    | left arm dithers before the grasp | the loop is cut |
    | left hand dips over 5 cm while holding | cut if it is a loop, else the episode is dropped |
    | right hand 5 cm below the grasp height before the grasp | episode dropped |
    | command jitter | smoothed; the hand moves at most 1 cm |
    | cameras | 15 fps copy |

    | Set, measured 2026-12-28 | Episodes | Dropped: right hand low | Dropped: dip | Pause cut |
    |---|---|---|---|---|
    | policy 12-28 | 13 | 3 | 1 | none |
    | `261223` | 33 | 5 | 0 | 136 of 997 s |
    | `261218` | 60 | 0 | 2 | about 350 of 1888 s |
    | `261216` | 60 | **35** | 0 | about 180 s |
    | `261215` | 40 | 0 | 1 | about 240 s |

    | Symptom | Cause | Fix |
    |---|---|---|
    | the output folder is refused | it already exists | give another `OUT=` |
    | many episodes dropped as "right hand low" | that set really moves the right arm low first | `RIGHT_LOW_CM=0` keeps them |
    | 0 episodes read | no `DONE` files | accept the episodes first |

    The training sets of this page's recipe did **not** use this step.

=== "Real code"

    ```python linenums="22" title="aiworker_robot/data_clean.py, lines 22-35 (Rules)"
    --8<-- "aiworker_robot/data_clean.py:22:35"
    ```

## 4. Check the command lead

**In one line:** the command runs ahead of the measured joints. This time gap is the **command lead**. If two sources have different
leads, they teach two different timings.

![Command lead: demos, raw policy episodes, shifted policy episodes](img/exp-data-lead.svg)

| Raw set (checked 2026-12-29) | Episodes | Median lead |
|---|---|---|
| demos 12-18 | 60 | 0.59 s |
| demos 12-23 | 33 | 0.63 s |
| policy 12-28, before the shift | 43 | 0.31 s |
| policy 12-28, shifted 0.25 s | 41 | **0.56 s** |

??? note "Details: how the lead was measured"
    Method: the time shift that makes command and measured joints (7 per arm) agree best. **The script of this check is not in
    the repository.** You need it only when you mix policy episodes with demos ([step 8](#8-add-episodes-from-policy-runs)).

??? note "Details: older lead values and two numbers that differ"
    On the first demos the command led the state by 0.73-0.87 s (12-14) and 0.6-0.67 s (12-15, faster motor profile)
    (`docs/real_data_pi05.md`, section 16). The project quotes 0.56 s for the demos; this check gives 0.56 s for the
    **shifted** policy set and 0.59-0.63 s for the demos.

<!-- no-code: the script of this check is not in the repository -->

## 5. Make the manifest

=== "Idea"

    **In one line:** the manifest is the recipe of the export. The same manifest gives the same dataset.

    **Way A, the Data tab (use this for new data).** Choose **Export**, set the action to **leader arms** with the filtered
    stream, **fps 15**, labels success. It writes `<dataset>/exports/<name>.json` and shows the export command.
    Then open the file and set:

    | Key | Value for the SG2 | Why |
    |---|---|---|
    | `rotate` | `{"wrist_l": 90, "wrist_r": 90}` | the recorded hint 270 is wrong |
    | `cameras.head.size` | `[848, 480]` | the size used in training |
    | `cameras.wrist_l.size`, `wrist_r` | `[640, 480]` | same |
    | each `prompt` | `bin the green bottle` | one exact sentence |

    **Way B, the project's script** (`sg2_1223/make_manifest.py`). It copies the manifest of the previous day and lists the
    `success` episodes. It needs an older manifest at `$FT_ROOT/data_v5/exports/`, so it does not work on an empty machine.

    ??? note "Details: what a manifest looks like (shortened, real)"
        ```json
        {
         "version": 1,
         "fps": 15,
         "action": {"source": "leader", "leader": "filtered", "horizon_s": 0.0},
         "names": ["arm_l_joint1", "...", "gripper_r_joint1"],
         "robot_type": "ffw_sg2",
         "cameras": {"head": {"size": [848, 480]}, "wrist_l": {"size": [640, 480]}, "wrist_r": {"size": [640, 480]}},
         "rotate": {"wrist_l": 90, "wrist_r": 90},
         "labels": ["success"],
         "name": "sg2_bin_1223_green",
         "episodes": [
          {"id": "2026-12-23/ep_0001", "prompt": "bin the green bottle", "label": "success", "robot_mode": null,
           "trim_start_s": 1.31, "trim_end_s": null}
         ]
        }
        ```

    **Check:** the file lists as many episodes as you accepted.

    | Symptom | Cause | Fix |
    |---|---|---|
    | `no episode matches` | labels or excludes | label them success in the Data tab |
    | `episodes differ in robot type, joint names or cameras` | mixed recordings | export them separately |

    <!-- no-diagram: the table of manifest keys is the whole step -->

=== "Real code"

    ```python linenums="27" title="experiments/sg2_1223/make_manifest.py, lines 27-36 (one day, success only)"
    --8<-- "experiments/sg2_1223/make_manifest.py:27:36"
    ```

## 6. Export to a LeRobot dataset

**In one line:** this turns the streams into frames on one 15 fps time grid, with video files and statistics.

Recordings of different days go into different datasets. Give each its own folder under `$FT_ROOT`:

```bash
export SET=sg2_bin_1223_green                       # the manifest name
export OUT="$FT_ROOT/data_1223"
mkdir -p "$OUT/exports"
cp "$DATA/exports/$SET.json" "$OUT/exports/"
ln -s "$DATA/raw" "$OUT/raw"
cd "$WORK_ROOT/robot_teleop"
"$PY" tools/export_lerobot.py --data "$OUT" --manifest "$OUT/exports/$SET.json" --dry-run
"$PY" tools/export_lerobot.py --data "$OUT" --manifest "$OUT/exports/$SET.json"
"$PY" tools/check_dataset.py "$OUT/lerobot/$SET" --fps 15
```

**What you should see** (real last line, 33 episodes, about 6 minutes, 424 MB):

```text
33 episodes, 12644 frames, 0 skipped -> <ft>/data_1223/exports/sg2_bin_1223_green.report.json
```

Video encoder messages starting with `Svt[info]` are normal.

**Check:** `check_dataset.py` exits with 0 and reports `q01` / `q99` for state and action (pi0.5 needs them).
In the report, look at `stale_image_fraction` and `future_image_fraction` per episode: large values mean a camera problem.

| Symptom | Cause | Fix |
|---|---|---|
| the dataset folder exists | the exporter never overwrites | move it away, or use a new name |
| `No module named cv2` or `lerobot` | wrong Python | use `$PY` |
| missing `q01` / `q99` | old statistics | run LeRobot's `recompute_stats` on the dataset |
| wrist images sideways | `rotate` not set | fix the manifest, export again |

The exporter's own help says "LeRobot 0.4.x". The datasets here were written with 0.6.1.

<!-- no-code: the export tools are in robot_teleop, another repository -->

## 7. Build the training and held-out sets

=== "Idea"

    **In one line:** the training set gets the still frames cut. The **held-out set** is never trained on, so it can score the policy.

    ![Trim: find still frames, shorten long pauses, protect gripper events](img/exp-data-trim.svg)

    | Where | Rule |
    |---|---|
    | still | no arm joint moves over 0.015 rad, no gripper over 0.05, in a window of 5 frames |
    | start and end | keep 8 frames (0.5 s) of the still run |
    | pause over 23 frames (1.5 s) | keep 15 frames (1 s) |
    | 15 frames around a gripper event | never cut |

    `build_1223.py` joins **two** exported sets and holds some episodes out. Its choices are written in the file. For your own
    data, edit these lines in your copy under `$FT_ROOT/sg2_1223/`:

    | File | Line | Set it to |
    |---|---|---|
    | `build_1223.py` | `SOURCES`, `EXPORTS` | your two exported datasets and their manifests (keep the keys `v5` and `new`) |
    | `build_1223.py` | `TASK` | your prompt |
    | `build_1223.py` | `HELD_OLD` | dataset indices to hold out of the first set |
    | `build_1223.py` | `HELD_NEW_FOLDERS`, the text `2026-12-23/ep_%04d` | episode numbers and day of the second set |
    | `eval_1223.py` | `groups = {...}` | `range(n_old)` and `range(n_old, n_old + n_new)` |
    | `verify_1223.py` | `SOURCES`, `picks` | the same sources; indices that exist in your sets |

    Hold out about one episode in six, spread over the recording order. Do not change the held-out set afterwards, or old and
    new results cannot be compared.

    ```bash
    cd "$FT_ROOT"
    "$PY" sg2_1223/build_1223.py
    "$PY" sg2_1223/verify_1223.py
    ```

    **What you should see** (real summary of the build):

    ```text
    sg2_1223_train v5: 51 episodes, 19349 -> 19275 frames (0.4 % cut)
    sg2_1223_train new: 27 episodes, 10484 -> 10471 frames (0.1 % cut)
    sg2_1223_heldout v5: 8 episodes, 3090 -> 3072 frames (0.6 % cut)
    sg2_1223_heldout new: 6 episodes, 2160 -> 2156 frames (0.2 % cut)
    ```

    Expected from `verify_1223.py`: `state/action max difference to source` near zero for both sets, then `wrote .../frames.jpg`
    and `joints.png` in `data_1223/check/`.

    **Check:** open both pictures. The three cameras show the right views, and the red (cut) ranges hold no grasp.

    | Symptom | Cause | Fix |
    |---|---|---|
    | `export skipped episodes` | the dataset has fewer episodes than the manifest | read the export report, remove them from the manifest |
    | `features differ` | camera sizes differ between the two sets | export both with the same manifest settings |
    | `... is not in list` | a held-out folder number does not exist | fix `HELD_NEW_FOLDERS` |
    | the output folder exists | an earlier try | move it away |

    Next: [train on these sets](pipeline.md#6-write-the-training-configs).

=== "Real code"

    ```python linenums="94" title="experiments/sg2_1223/trim_plan.py, lines 94-106 (plan)"
    --8<-- "experiments/sg2_1223/trim_plan.py:94:106"
    ```

    ```python linenums="24" title="experiments/sg2_1223/build_1223.py, lines 24-29 (sources and held-out episodes)"
    --8<-- "experiments/sg2_1223/build_1223.py:24:29"
    ```

## 8. Add episodes from policy runs

=== "Idea"

    **In one line:** a run of the policy can become training data, in the states the policy really reaches.

    ![Review: run the policy, save, ask Yes or No, keep or delete](img/exp-data-review.svg)

    On the robot (see [Run on the robot](pipeline.md#14-run-on-the-robot) first):

        vla_bin::inputs="bin the green bottle", to_train=True

    | Answer | What happens |
    |---|---|
    | **Yes** | writes the `DONE` file, `review=good`, `label=success` |
    | **No** | **deletes** the episode; it cannot be undone |
    | typed `use="correction"` | accepted, marked as a correction |
    | no answer | stays `pending`; the Data tab does not list it |

    Then align their timing with the demos ([step 4](#4-check-the-command-lead)). Always on a **copy**.

    ![Fix: copy the cleaned episodes, shift the commands, export, append to the demos](img/exp-data-fix.svg)

    | Step | Command or file |
    |---|---|
    | copy the cleaned episodes | `cp -r <policy set>_clean <policy set>_lagfix` |
    | shift the commands (a second run is refused) | `"$PY" sg2_1223/plan/shift_commands.py <policy set>_lagfix 0.25` |
    | export and append after the demos | `"$PY" sg2_1223/build_p119.py` |

    Expected from the shift: `[shift] N episodes, commands 0.25 s earlier`. `build_p119.py` expects the folder named in its
    `COPY` line; edit it for your data. It prints `[p119] 119 episodes (78 demos, 41 policy), ... frames` for this project.

    Whether this helps the policy is **not known**. On 2026-12-29 one seed scored 2.9 / 4.0 cm, within noise, and the queue was still running
    ([runs on 119 episodes](model-changes.md#runs-on-119-episodes)).

    ??? note "Details: docs and data disagree"
        `docs/vla_bin.md` still says `to_train` is "untested on the robot". The raw folders of 12-28 hold accepted policy
        episodes with `review=good`, so it has been used.

=== "Real code"

    ```python linenums="301" title="aiworker_robot/skills/_vla_episode.py, lines 301-312 (_apply)"
    --8<-- "aiworker_robot/skills/_vla_episode.py:301:312"
    ```

    ```python linenums="22" title="experiments/sg2_1223/plan/shift_commands.py, lines 22-32"
    --8<-- "experiments/sg2_1223/plan/shift_commands.py:22:32"
    ```

    ```python linenums="62" title="experiments/sg2_1223/build_p119.py, lines 62-74 (main)"
    --8<-- "experiments/sg2_1223/build_p119.py:62:74"
    ```

## The project's datasets by day

![Days of recording and the sets built from them](img/exp-data-days.svg)

| Recorded | Raw folder | Episodes | What is different | Used in |
|---|---|---|---|---|
| 12-14, 12-15 | `bin_bottle_261215` | 40 (8 + 32) | prompt `bin the bottle`; median demo 39.0 s | `v3` (40) |
| 12-17 | `bin_bottle_261216` | 60 | the arm moves more slowly | `v4` (59, plus 39 of `v3`) |
| 12-18 | `bin_bottle_261218` | 60 | one start pose, green bottle, faster | `v5` (59); 51 train + 8 held out |
| 12-22 | `bin_green_bottle_261221` | 1 | single episode | not checked |
| 12-23 | `bin_green_bottle_261223` | 33 | start pose `ready_back` | 27 train + 6 held out |
| 12-28 | `..._261228_policy_*` | 41 usable | recorded from policy runs | `p119` |

**A folder name is not the recording day**: `261216` holds 12-17 and `261221` holds 12-22.

| Set | Median length | Gripper closes on the bottle at | Still frames |
|---|---|---|---|
| `v4` (98 episodes) | 33.5 s | 13.2 s | 19.1 % |
| `v5` (59 episodes) | 25.0 s | 8.1 s | 12.7 % |

| Training set | Holds | Prompt |
|---|---|---|
| `sg2_bin_all` | 149: 98 of `v4`, 51 of `v5` | `bin the bottle` |
| `sg2_1223_train` | 78: 51 of 12-18, 27 of 12-23 | `bin the green bottle` |
| `sg2_1223_heldout` | 14: 8 of 12-18, 6 of 12-23 | `bin the green bottle` |
| `sg2_p119_train` | 119: the 78 demos, then 41 policy episodes | `bin the green bottle` |

??? note "Details: does more data of another style help?"
    Merging `v4` and `v5` (149 episodes) was about the same as `v5` alone: 3.9 / 3.8 cm against 4.0-4.1 cm, 49 frames before
    the grasp, 2 seeds. Training on the newest day only (27 demos) was much worse: 7.1 cm on the newest day, against 4.7 cm
    with both days (real only). Source: `docs/vla_lessons.md`, sections 2 and 6.

<!-- no-code: a record of datasets -->

## Sources and status

!!! note "How far this page was checked"
    **The commands on this page were not run while writing it.** Outputs quoted as real come from logs of the training
    machine. The scripts in `experiments/` were **not re-run after they were copied**.

| Item | State |
|---|---|
| Code shown from | `aiworker_robot/data_clean.py`, `aiworker_robot/skills/_vla_episode.py`, `experiments/sg2_1223/` |
| Cited | `docs/vla_lessons.md`, `docs/real_data_pi05.md`, `docs/vla_bin.md` |
| Not run | every command on this page |
| Not in the repository | the command-lead check |
| Not known | whether policy episodes help the policy |

<!-- no-code: sources list -->
