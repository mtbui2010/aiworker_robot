# Imitation learning: copying a demonstrator

**Level: Understand.**

**In one sentence:** a robot policy is a network that learns, from recorded demonstrations, to guess what a person would do next.

Read [Teleoperation](teleop.md) first. It explains how a person moves this robot while it records.

## The idea, with a cooking picture

Imagine you learn to make an omelette by watching a cook. You never get a recipe.
You watch many omelettes and remember: "when the pan looks like this, the hand does that".

Later you cook alone. Each moment you look at the pan and copy what the cook did when the pan looked similar.

This is **imitation learning**. Its simplest form is called **behaviour cloning**: copy the behaviour, do not ask why.

![Behaviour cloning: a person drives, pairs are recorded, a network is trained, the policy drives](img/learn-c-clone.svg)

| Word | Meaning |
|---|---|
| demonstration (demo, episode) | one recorded try of the task by a person |
| observation | what the robot knows at one moment: camera images, joint angles, a task sentence |
| action | what was commanded at that moment |
| policy | the function (here a neural network) from observation to action |
| training | changing the network's numbers until its guesses match the demos |

No reward, no physics model and no hand-written plan are needed. You only need demos.

## The maths, in one line

Behaviour cloning is ordinary supervised learning. You have pairs `(o, a)`: observation and action.

```text
find the weights w that make   average over demos of  || policy_w(o) - a ||^2   small
```

| Symbol | Meaning |
|---|---|
| `o` | one observation |
| `a` | the action the person took then |
| `w` | the numbers inside the network |
| `\|\| x \|\|^2` | squared length: square each error and add them |

This "squared error" loss is the simplest choice. It has one flaw.

| Situation in the demos | What plain squared error learns |
|---|---|
| half of the demos pass an obstacle on the left | |
| the other half pass it on the right | the average: straight into the obstacle |

Modern policies avoid this by predicting a **spread** of possible actions, not one average.
SmolVLA uses flow matching for this. See [Inside SmolVLA](smolvla.md#flow-matching-from-noise-to-motion).

## What goes in and what comes out on this robot

The task of this project is "bin the green bottle": the left arm grasps it, gives it to the right arm, and the right arm drops it in a box.

| Part | Content | Size |
|---|---|---|
| images | head camera and two wrist cameras | 3 pictures |
| state | measured joint angles: 7 per arm and 1 gripper per arm | 16 numbers |
| task text | `bin the green bottle` | 1 sentence |
| action | commanded joint angles, same layout | 16 numbers |
| rate | actions per second in the training data | 15 |

Each action is an **absolute** joint target: "go to this angle". A **relative** action says "move this much from where you are".
Both were tried here. See [Model changes](../50-train/model-changes.md).

## Why small errors pile up

A normal classifier sees test examples drawn from the same world as its training examples. A robot policy does not.
Its own actions decide what it sees next.

![A small error leads to an unfamiliar view, a worse guess and failure](img/learn-c-drift.svg)

Think of a car on a road, copied from a perfect driver. The perfect driver never leaves the lane.
So the demos never show how to come back. One small drift, and the policy sees a view it has never learned.

This is called **compounding error**, or distribution shift. In the worst case, the number of mistakes of a cloned
policy grows with the **square** of the task length (`T^2 * e`, with `e` the error rate per step).
See the DAgger paper by [Ross, Gordon and Bagnell](https://arxiv.org/abs/1011.0686).

| Task length | Worst-case mistakes grow like |
|---|---|
| 10 steps | 100 `e` |
| 100 steps | 10,000 `e` |

That bound is a worst case, not a prediction for your robot. The point is the shape: long tasks are much harder.

Our task is long. A demo lasts tens of seconds, at 15 actions per second.

| Fix | How it helps | Used here? |
|---|---|---|
| demos that start off-course and correct | the policy learns how to come back | not tried (in the experiment ledger) |
| DAgger: record while the policy drives, a person corrects | data from the policy's own mistakes | not done as such |
| keep good policy runs as new demos | more views near the policy's own path | recording exists (`to_train=True`), see [Data](data.md) |
| predict many steps at once (action chunks) | fewer decisions, so fewer chances to drift | yes |
| safety checks outside the policy | stop before damage | yes, [Safety](safety.md) |

## Action chunks: decide a phrase, not a letter

A pianist does not think about each finger 15 times a second. They plan a short phrase and play it.

A policy can do the same. Instead of one next action, it predicts the next `H` actions at once.
This list is an **action chunk**. The ACT paper made this popular ([Zhao et al., 2023](https://arxiv.org/abs/2304.13705)).

![Look once, predict 50 actions, run them, ask again when half is used](img/learn-c-chunk.svg)

| Point | Value here |
|---|---|
| chunk length | 50 actions |
| time covered | 50 / 15 = 3.3 s |
| when the next chunk is asked | when half of the old one is left |

| Why chunks help | Why chunks can hurt |
|---|---|
| fewer separate decisions | the robot reacts later to a moved object |
| motion inside a chunk is consistent | two chunks may disagree: a jump at the border |
| there is time to run a slow model | the last actions of a long chunk are least accurate |

The client of this repo can filter a chunk before running it. It fits a small parabola over 7 neighbouring actions.
This removes jitter without delaying the motion. It is off by default.

```python linenums="16" title="aiworker_robot/skills/_vla_chunk.py, lines 16-30 (smooth_chunk)"
--8<-- "aiworker_robot/skills/_vla_chunk.py:16:30"
```

`HALF_WINDOW` is 3 and `ORDER` is 2. The `skip` columns are the two grippers: they must close exactly when asked.

## A trap: copying "where my arm is now"

At 15 actions per second, the next joint target is very close to the current joint angle.
So a lazy rule scores well: "action = state, plus a little". The cameras are then not needed.

It is like a student who answers every weather question with "same as yesterday". Often right, never useful.

| Sign | Meaning |
|---|---|
| training loss looks fine | the lazy rule has a small error |
| the hand goes to the usual place when the bottle moves | the policy did not use the camera |

This project measured it and found one fix that clearly worked for SmolVLA.
In half of the training samples, the joint state is replaced by its average. Then the policy must look.

```python linenums="19" title="experiments/sg2_1223/train_statedrop.py, lines 19-27 (hide the state)"
--8<-- "experiments/sg2_1223/train_statedrop.py:19:27"
```

| Runs (8 held-out demos, grasp error in rad, lower is better) | Result |
|---|---|
| state hidden 50 % of the time, 4 seeds | 0.057 to 0.062 |
| state always shown, 3 seeds | 0.087 to 0.095 |

A **seed** is the random start of a training run. These are offline numbers, not robot success.
The same trick did not help pi0.5, another model (1 seed). See [Lessons](../50-train/lessons.md).

## What a policy does not learn

| It learns | It does not learn |
|---|---|
| what a person did in views like these | why the person did it |
| the motions that were shown | motions that were never shown |
| the camera view it was trained on | a moved camera or a new table |
| one task sentence, if only one was used | new instructions |

So the quality of the data sets the ceiling. That is the subject of the [next page](data.md).

## Common mistakes

| Mistake | What happens | Do instead |
|---|---|---|
| trusting a low training loss | a policy that copies its pose passes it | test on episodes not trained on, and on the robot |
| every demo starts exactly the same way | the policy fails from a slightly different start | vary the start a little, or refuse other starts |
| long pauses in demos | the policy learns to wait | cut pauses, see [Data](data.md) |
| mixing two styles of doing the task | plain squared error averages them | one style, or a model that keeps both |
| comparing two policies with 3 trials each | chance decides the winner | many more trials, same object places |

## Try it: watch errors pile up

Pure Python, no robot. A "teacher" steers back to a line. We copy it with a straight-line fit, once from
demos that never leave the line, once from demos that start off-course. Save as `drift.py` and run `python3 drift.py`.

```python
"""Behaviour cloning on a line: why small errors pile up, and why demos that start off-course help."""
import random

random.seed(0)


def demos(starts, hand_noise, steps=30):
    """Record (position, action) pairs while the teacher steers back towards x = 0."""
    data = []
    for x in starts:
        for _ in range(steps):
            a = -0.3 * x + random.gauss(0, hand_noise)
            data.append((x, a))
            x += a
    return data


def fit(data):
    """Least squares line a = k*x + b: our whole "policy"."""
    n = len(data)
    mx, ma = sum(x for x, _ in data) / n, sum(a for _, a in data) / n
    var = sum((x - mx) ** 2 for x, _ in data)
    k = sum((x - mx) * (a - ma) for x, a in data) / var if var > 1e-9 else 0.0
    return k, ma - k * mx


def drive(k, b, steps):
    """Run the policy alone, with a constant error of 0.01 per step (the robot is not perfect)."""
    x = 0.0
    for _ in range(steps):
        x += k * x + b + 0.01
    return abs(x)


perfect = fit(demos([0.0] * 20, hand_noise=0.0))  # the teacher never leaves the line
varied = fit(demos([random.uniform(-1, 1) for _ in range(20)], hand_noise=0.01))
for name, (k, b) in (('on the line only', perfect), ('off-course too', varied)):
    print('%-17s k=%+.2f ' % (name, k), ' '.join('T=%d: %.2f' % (t, drive(k, b, t)) for t in (10, 100, 400)))
```

Output of this exact script:

```text
on the line only  k=+0.00  T=10: 0.10 T=100: 1.00 T=400: 4.00
off-course too    k=-0.30  T=10: 0.03 T=100: 0.03 T=400: 0.03
```

The first policy never learned to come back (`k = 0`), so its error grows with time. The second stays near the line.

Then try: change the error `0.01` to `0.05`, or draw the starts from `-0.1` to `0.1`.

## Next

[Recording and checking demonstrations](data.md)
