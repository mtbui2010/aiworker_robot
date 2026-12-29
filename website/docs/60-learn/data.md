# Recording and checking demonstrations

**Level: Understand.**

**In one sentence:** a policy can only be as good as its demos, so record them carefully and check them before training.

This page gives the ideas. The exact commands are in [The data](../50-train/data.md) and
[Dashboard and demos](../30-software/dashboard-and-demos.md). Read [Imitation learning](imitation.md) first.

## The everyday picture

A demo set is a textbook. The policy is a student who believes every page.

| If the textbook has | The student learns |
|---|---|
| a page where the author waits and scratches their head | to wait and do nothing |
| two authors who disagree | something in between |
| only examples from one desk | that there is only one desk |
| a wrong answer | the wrong answer |

So the work is not "record as much as possible". It is "record what you want copied".

## What one episode holds

One **episode** is one try of the task, from start to end.

![Recording, raw episode, review and cleaning, manifest, training dataset](img/learn-c-episode.svg)

| Stream | What it is | Why it is needed |
|---|---|---|
| head camera | the scene from above | where the bottle and box are |
| two wrist cameras | close view from each hand | the last centimetres |
| state | 16 measured joint angles | where the arms are |
| action | 16 commanded joint angles | what the policy must learn to say |
| time stamps | when each value happened | to line all streams up |

The recorder writes each stream with its own clock times. Cameras, joints and commands do not arrive at the same moment.
The **export** step later puts them on one grid of 15 frames per second.

| Folder | Content | Rule |
|---|---|---|
| `raw/` | what the recorder wrote | never change it |
| `edits/` | trims, labels, excluded episodes | yours to change |
| `lerobot/` | the exported dataset the trainer reads | rebuild it, do not edit it |

**LeRobot** is an open-source library for robot learning. It defines the dataset format used here.

## Who produces the demos

Usually a person drives two small **leader** arms and the robot's **follower** arms copy them.
See [Teleoperation](teleop.md).

A second source is the policy itself. With `to_train=True` a policy run is recorded in the same raw format.
The episode counts only after a person answers "Yes" to "Use this run as training data?".

The recorder samples cameras and joints on its own thread while the policy runs:

```python linenums="178" title="aiworker_robot/skills/_vla_episode.py, lines 178-187 (sample_once)"
--8<-- "aiworker_robot/skills/_vla_episode.py:178:187"
```

It stores each received camera frame once, and the joints at every sample.
The commands sent to the arms are kept with their times and written as the action stream.

!!! note "Not yet tried as far as the repo docs say"
    `docs/vla_bin.md` marks `to_train` as untested on the robot at the time it was written.

## What to keep the same, what to vary

A policy knows only what it saw. Decide on purpose what stays fixed.

| Keep fixed within one set | Why |
|---|---|
| camera positions | a moved camera changes every image |
| start pose of arms and lift | the run skill refuses a start the data does not contain |
| the task sentence | the policy learns that exact sentence |
| the way of grasping | two styles get mixed |

| Vary on purpose | Why |
|---|---|
| where the object stands | otherwise the policy just replays one path |
| small differences of light and clutter | so they do not matter later |
| recording days | each day differs a little; a model trained on one day is weak on another |

In this project the bottle places in the training images form a band, with about 1 to 2 demos per position.
The finding "more episodes help" held: 13 episodes were worse than guessing the average, 51 episodes were clearly better.

## How many demos?

There is no magic number. It depends on the task, the variation and the model.

| Measured here (offline) | Result |
|---|---|
| 13 episodes | grasp error 0.13 rad (average pose gives 0.101) |
| 51 episodes | grasp error about 0.060 rad |
| 78 episodes, two days | the set used for the later rounds |
| only the 27 newest episodes | 7.1 cm on the newest day, against 4.7 cm with both days |

A **radian** (rad) is an angle unit; 0.1 rad is about 6 degrees.
The numbers come from `docs/vla_lessons.md`, sections 2 and 6.

| Start like this | Then |
|---|---|
| record a small set, about 20 to 30 good episodes | check the data, train, look where it fails |
| add demos at the places where it fails | train again and compare on the same held-out episodes |

The "20 to 30" is a rule of thumb for getting a first look, not a measured result of this project.

## Looking at every episode

Play each episode. One bad demo teaches a bad habit.

| You see | Do |
|---|---|
| long wait at the start or end | trim it |
| dropped object, restart in the middle | label it failure, or exclude it |
| a person or a tool in the way | exclude it |
| the grasp done in a new style | exclude it, or record more in that style |

Only episodes labelled success are exported. Photos of your lab may show people: never publish them unblurred.

## Automatic checks and cleaning

Looking by eye does not find everything. The repo has rules that read the joint numbers.

| Rule | Default | Effect |
|---|---|---|
| a pause of 1 s or more | `idle_s = 1.0` | shortened to 0.5 s |
| the arm dithers before the grasp | `loop_s = 1.0` | the loop is cut |
| the hand dips while holding | `dip_cm = 5.0` | cut if possible, else drop the episode |
| the right hand goes far too low | `right_low_cm = 5.0` | drop the episode |
| jittery commands | `smooth_cm = 1.0` | smoothed, hand moves at most 1 cm |

```python linenums="22" title="aiworker_robot/data_clean.py, lines 22-35 (Rules)"
--8<-- "aiworker_robot/data_clean.py:22:35"
```

A **cut** removes a time slice from all streams and cameras together. Images and joints stay in step.
A cut is refused if the arm would jump across it:

```python linenums="191" title="aiworker_robot/data_clean.py, lines 191-203 (join_problem)"
--8<-- "aiworker_robot/data_clean.py:191:203"
```

Cleaning always writes a **copy**; the source is only read. How to run it: [clean the raw episodes](../50-train/data.md#clean-the-raw-episodes).

!!! warning "A rule can be wrong for your data"
    On one set the "right hand low" rule dropped 35 of 60 episodes, because that set really moves the right arm low first.
    Always read the report before using the cleaned copy.

## Timing: the command runs ahead

The command says where to go. The joint gets there a little later.
The time gap between them is called the **command lead**.

| Set (measured 2026-12-29) | Median lead |
|---|---|
| demos | about 0.6 s |
| policy recordings, as recorded | 0.31 s |
| policy recordings, shifted | 0.56 s |

If you mix two sources with different leads, you teach two timings for the same view.
See [check the command lead](../50-train/data.md#4-check-the-command-lead).

## Make the images match the robot

At run time the robot must prepare each image exactly as the training export did.
This repo does the same resize and turn in the run skill:

```python linenums="54" title="aiworker_robot/skills/_vla_io.py, lines 54-64 (prepare_head, prepare_wrist)"
--8<-- "aiworker_robot/skills/_vla_io.py:54:64"
```

The head frame is first made small and then large again. That looks odd, but the recorder stored it small.
A sharper image at run time would be a different world for the policy.

## Keep some episodes back

Never train on all your episodes. Put some aside: the **held-out** set.

| Set | Use |
|---|---|
| training | changes the network |
| held-out | only for measuring |

Hold out whole episodes, not single frames. Neighbouring frames are nearly equal, so a frame split would cheat.
Here 14 episodes were held out in the later rounds, from both recording days.

## A checklist before training

| Check | How |
|---|---|
| every episode folder has its `DONE` file | count folders and `DONE` files |
| images are from the right cameras and the right way up | open a few frames of each camera |
| the task sentence is the same everywhere | read the manifest |
| joint ranges are sensible | plot state and action of several episodes |
| the data contains the rule you hope for | can the object position predict the grasp pose? |

The last check matters. Here a straight line from bottle position to grasp pose explained 77 % of it.
If the demos do not contain the rule, no model can learn it.

## Common mistakes

| Mistake | What happens | Do instead |
|---|---|---|
| editing `raw/` | the original is lost | write copies only |
| recording all objects at one spot | the policy replays one path | move the object between episodes |
| moving a camera between days without noting it | the two days conflict | fix the mounts, record a note |
| keeping unsure episodes "for more data" | bad habits | when in doubt, leave it out |
| judging data by episode count only | hidden problems | play them, and plot the joints |

## Try it: find the pause in a demo

No robot, only numpy. Run from the repository root with `PYTHONPATH=. python3 pause.py`.

```python
"""Find the pause in a fake demonstration with the repo's own cleaning rule."""
import numpy as np

from aiworker_robot.data_clean import Episode, Rules, idle_cuts

t = np.arange(0, 10, 1 / 15)                    # 10 s at 15 Hz
angle = np.interp(t, [0, 3, 6, 10], [0, 1, 1, 2])  # move, wait 3 s, move
state = np.zeros((len(t), 16))
state[:, 0] = angle                             # only the first joint of the left arm moves
ep = Episode(t, state, state.copy(), np.zeros(len(t)), np.zeros((len(t), 3)), np.zeros((len(t), 3)))

for cut in idle_cuts(ep, Rules()):
    print('cut %s from %.2f s to %.2f s' % (cut.rule, cut.start, cut.end))
```

Output of this exact script:

```text
cut idle from 3.25 s to 5.82 s
```

The pause ran from 3 s to 6 s. About half a second stays. Then try `Rules(idle_s=5.0)`: nothing is cut.

## Next

[Classic policies and VLAs](classic-models.md)
