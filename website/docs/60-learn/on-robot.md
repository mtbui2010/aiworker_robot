# Running a policy on the real robot: shaking, slowness, stops mid-way

**Level: Understand.**

**In one sentence:** a good policy can still move badly, because the path from its numbers to the motors adds delay, steps and safety limits.

!!! danger "A real robot can hurt people"
    This page explains; it is not a run guide. Before any real run read [Safety](safety.md) and
    [Real robot](../50-train/real-robot.md). A person holds the E-stop the whole time. Nothing here is a collision check.

## The everyday picture

You give directions to a driver by phone. The driver is good, but:

| Trouble | On the robot |
|---|---|
| the line is slow | the policy needs time to think |
| you say "turn here" in bursts | commands arrive as separate steps |
| the car cannot turn instantly | the arm trails its command |
| the car refuses dangerous orders | safety limits cut or stop |

Problems on the robot often come from this chain, not from the policy.

## The path of one command

![Action chunk, optional smoothing, safety limits, spreading out, arm controller](img/learn-c-command.svg)

| Stage | What it does | On by default? |
|---|---|---|
| chunk | 50 targets from the model | yes |
| smoothing | averages targets (`smooth`), or filters a chunk (`chunk_smooth`) | `smooth=0.5`; `chunk_smooth` off |
| safety limits | speed limit, jump stop, joint limits | always |
| spreading out (`rate`) | several small commands between two actions | off |
| arm controller | drives the motors towards the command | robot side |

One **tick** is one action period: 1/15 s, about 66 ms. See [Control loops](control-loop.md).

## The safety limits

```python linenums="117" title="aiworker_robot/skills/vla_bin.py, lines 117-136 (limit_action)"
--8<-- "aiworker_robot/skills/vla_bin.py:117:136"
```

| Limit | Value | Effect |
|---|---|---|
| arm speed | 1.0 rad/s | one tick moves at most about 0.067 rad |
| gripper speed | 3.0 rad/s | the same for grippers |
| jump stop | target more than 0.6 rad from an arm joint | the run stops |
| joint limits | the robot's ranges | values are cut |

The start pose is also checked: the arms must be close to a pose the training data started from.

```python linenums="94" title="aiworker_robot/skills/vla_bin.py, lines 94-114 (start_pose_problems)"
--8<-- "aiworker_robot/skills/vla_bin.py:94:114"
```

## Slowness

**Symptom:** the arm moves much slower than in the demos.

The speed limit was at first counted from the **measured** joint: "send at most 0.067 rad ahead of where the arm is".
But the arm only covers part of that distance in one tick. So the command never gets far ahead.

| Measured on this robot (2026-12-29) | Value |
|---|---|
| speed limit | 1.0 rad/s |
| actual arm speed | about 0.2 rad/s |
| what happened next | the policy's target ran further ahead until the 0.6 rad jump stop ended the run |

Think of a dog on a leash of fixed length, measured from where the walker is, and a walker who barely moves.

**Fix:** `lead`. Each command steps from the **previous command**, but at most `lead` radians ahead of the arm.
With `lead=0.15` this fixed the run in those trials. The speed limit and jump stop stay.

| Without `lead` | With `lead` |
|---|---|
| step from the measured joint | step from the last command |
| the arm crawls | the arm can reach the wanted speed |
| a blocked arm is pushed by 0.067 rad at most | a blocked arm is pushed harder, up to `lead` |

The cost is real: more force against an obstacle. `lead` is off by default (`docs/vla_bin.md`).

## Shaking

**Symptom:** the arms tremble or move in small jerks.

At 15 actions per second, the controller gets a new target every 66 ms. It may rush to it and wait.
Like walking by jumping from tile to tile.

| Idea tried | What it does | Effect on shaking in trials |
|---|---|---|
| `smooth` | mixes each target with the previous one | did not remove it |
| `chunk_smooth` | filters each chunk | did not remove it |
| `rtc` | makes a new chunk continue the old one | did not remove it |
| `rate=50` | sends evenly spaced commands between two actions | removed it |

These are **small trials: 4 episodes per setting, judged by eye**. Treat them as an observation, not a proof.
`docs/vla_bin.md` still describes the cause as suspected, not measured: joint state is only recorded at 15 Hz.

With `rate=50` the whole number of points per tick is 3, so about 45 commands per second.

```python linenums="369" title="aiworker_robot/skills/vla_bin.py, lines 369-385 (_send)"
--8<-- "aiworker_robot/skills/vla_bin.py:369:385"
```

### A bug worth knowing

The first version slept a **fixed** time between the small commands. Sending also takes time.

| | Fixed sleeps | Timed from the start of the tick |
|---|---|---|
| tick length | 76 to 83 ms instead of 66 | planned: 66 ms |
| arm speed (95th percentile) | fell from 0.29-0.30 to 0.18-0.20 rad/s | **not measured yet** |

The fix is the line `due = began + ...` above: each point has a deadline, so delays do not add up.

A "95th percentile" speed is the speed the arm stays below 95 % of the time.

## Jumps between chunks

A new chunk is computed from a newer view. It may disagree with the old one, so the motion jumps at the border.

| Option | Idea | Trade-off |
|---|---|---|
| `steps=N` | use only the first `N` actions, look again sooner | more borders, more model calls |
| `seam_blend=S` | cross-fade from the old chunk to the new one over `S` seconds | follows the new view a bit later |
| `chunk_smooth` | filter inside each chunk (no lag) | does not fix a disagreement at the border |
| `rtc=True` | the model is guided to continue the old chunk | reacts later to the cameras |

Offline, `rtc` shrank the gap at the switch from 0.14-0.20 to about 0.01 rad, but the first 10 actions were
farther from the demo. See [Trajectories](trajectories.md).

Smoothing as a moving average, one line of maths:

```text
sent = (1 - A) * new_target + A * previous_sent
```

| Symbol | Meaning |
|---|---|
| `A` | the `smooth` value, 0 to below 1; larger is smoother and later |

Grippers are never smoothed: a late close would change the grasp.

## Stops mid-way

A run can end for many reasons. The message and `end.txt` (with `log=`) say which one.

| Message | Cause | First thing to check |
|---|---|---|
| `jump too big` | a target too far from the arm | arm speed (`lead`), start pose, object place |
| `not armed`, emergency stop | the robot refuses commands | why the E-stop was pressed |
| joint state is stale | the link lagged | cable, network, bring-up |
| no recent frame from a camera | a camera silent over 1 s | the camera node |
| time limit reached | not done within 70 s | look at the images |
| missed grasp | only with `miss=True` | the check can be wrong |
| done: released the bottle | a rule, not a success check | did the bottle really land in the box? |

The robot stops into a **hold**: both arms are commanded to their measured positions.

```python linenums="344" title="aiworker_robot/skills/_vla_io.py, lines 344-352 (hold)"
--8<-- "aiworker_robot/skills/_vla_io.py:344:352"
```

In 335 logged real-run folders (2026-12-16 to 12-28), 28 ended in a jump stop and 25 because the robot was not taking commands.
Most other endings were a release, or a person stopping the run. This is not a success rate.
See [how all logged runs ended](../50-train/real-robot.md#how-all-logged-runs-ended).

## A policy that does not move, or moves wrongly

| Symptom | Possible cause |
|---|---|
| stays almost still at the start | demos began with long still parts, so "stay" was learned (reported in a preprint) |
| goes to the usual place, not the object | it copies its joint state instead of looking |
| reaches short or too high | the model is inexact at new places |
| fine yesterday, bad today | light, camera position or table changed |
| behaves unlike the offline test | the server loaded something else: wrong checkpoint, dropped adapter, other images |

## How to debug, in order

| Step | Question | Tool |
|---|---|---|
| 1 | is the right model served? | the model name in `end.txt` |
| 2 | do the images look like the training images? | the logged frames |
| 3 | what would it do, without moving? | `execute=False` (dry run) |
| 4 | is it the policy or the path to the motors? | compare the logged target, command and state |
| 5 | change **one** option and repeat at the same places | your notes |

An option that helps in one run may be luck. Run several at the same object places before believing it.

## Common mistakes

| Mistake | What happens | Do instead |
|---|---|---|
| turning on many options at once | you cannot tell which one acted | one at a time |
| raising the jump stop because it fires | the safety check is gone | find why the target ran away |
| smoothing harder and harder | the arm lags and misses | look for the cause |
| calling `done` a success | the rule only reads gripper commands | check the result yourself |
| no log | nothing to analyse afterwards | give `log=` a writable folder |

## Try it: a slow arm and the speed limit

Pure Python. One joint closes only 20 % of the gap to its command per tick. The policy asks for 0.4 rad/s.
Run `python3 lead.py`.

```python
"""One joint that trails its command: stepping from the arm, or from the last command."""

FPS, SPEED = 15, 1.0  # ticks per second, speed limit in rad/s
STEP = SPEED / FPS


def clip(value, low, high):
    return max(low, min(high, value))


def run(lead, seconds=4.0):
    """The policy asks for 0.4 rad/s; the arm closes only 20% of the gap to its command in each tick."""
    arm = command = target = 0.0
    past = []
    for _ in range(int(seconds * FPS)):
        target += 0.4 / FPS
        if lead:  # step from the command sent before, at most `lead` ahead of the arm
            command = clip(command + clip(target - command, -STEP, STEP), arm - lead, arm + lead)
        else:     # step from the measured joint
            command = arm + clip(target - arm, -STEP, STEP)
        arm += 0.2 * (command - arm)
        past.append(arm)
    return arm - past[-FPS - 1], target - arm  # speed over the last second, gap at the end


for lead in (0.0, 0.15, 0.25):
    speed, gap = run(lead)
    print('lead %.2f: arm speed %.2f rad/s, gap to the target %.2f rad%s'
          % (lead, speed, gap, '  -> over the 0.6 jump stop' if gap > 0.6 else ''))
```

Output of this exact script:

```text
lead 0.00: arm speed 0.20 rad/s, gap to the target 0.81 rad  -> over the 0.6 jump stop
lead 0.15: arm speed 0.40 rad/s, gap to the target 0.11 rad
lead 0.25: arm speed 0.40 rad/s, gap to the target 0.11 rad
```

The 20 % is an invented number chosen to give the 0.2 rad/s seen on the robot. It is a model, not the arm.

## Next

Back to the [course overview](index.md). For the full run procedure: [Real robot](../50-train/real-robot.md).
