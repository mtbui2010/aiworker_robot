# 4. Control loops and rates

**Level: Understand.**

**In one sentence:** a robot moves well only when a program reads, decides and commands again and again, on time.

Read [Computers and ROS 2](software.md) first. It explains who talks to whom. This page explains **how often**.

## A loop, in everyday words

Think of carrying a full cup of coffee across a room. You look at the cup, tilt your wrist a little, and look again.
You do not plan the whole walk once and then close your eyes.

A robot program does the same. It repeats three steps.

![One pass of a control loop](img/learn-b-loop.svg)

*One pass of the loop. The next pass starts from fresh sensor values.*

| Step | In this repository | Example |
|---|---|---|
| Sense | read three cameras and 16 joint values | "the left elbow is at -2.2 rad" |
| Decide | ask a trained policy for targets | "move the elbow to -2.1 rad" |
| Act | send the targets to the arm controllers | one message per arm |

One pass is called a **tick**. The time between two ticks is the **period**.

The **rate** is the number of ticks per second, in hertz (Hz). Period and rate are the same fact written two ways:

`period = 1 / rate`

At 15 Hz the period is `1 / 15 = 0.0667 s`, or about 67 ms.

### Open loop and closed loop

| Kind | What it does | Picture | Problem |
|---|---|---|---|
| Open loop | sends a plan, never looks | walking with closed eyes | a small error stays and grows |
| Closed loop | looks, corrects, looks again | walking with open eyes | needs sensors and a fast enough tick |

A robot that picks up a bottle must be closed loop. The bottle may be 3 cm from where it was yesterday.

## Why the rate matters

The arm moves a little during each tick. The rate and the step together set the speed:

`speed = step per tick x rate`

- `speed` is in radians per second (rad/s). A **radian** is an angle unit; 1 rad is about 57 degrees.
- `step per tick` is how far one command moves the target, in rad.

| Rate | Step allowed for 1.0 rad/s | Meaning |
|---|---|---|
| 1.6 Hz | 0.625 rad (36 degrees) | large jumps, long stops |
| 15 Hz | 0.067 rad (3.8 degrees) | the rate of the training data |
| 45 Hz | 0.022 rad (1.3 degrees) | three small steps per action |

The first row is real history. An early version of the policy skill called the motion service once per tick
and waited for each target. It reached 1.6 commands a second, so the arms barely moved (`docs/vla_bin.md`).

A rate that is too **high** also costs something. Reading cameras and asking a neural network takes time.
If the work takes longer than the period, the loop cannot keep its promise.

## One robot, several loops

Real robots run many loops at once. Each has its own rate. Slow loops give goals to fast loops.

![Loops of different speed, from slow to fast](img/learn-b-rates.svg)

*The slow loop thinks. The fast loop moves the motor.*

| Loop | Rate or time | What it does | Source |
|---|---|---|---|
| Policy request | one chunk of 50 actions, server time about 195 ms (pi0.5) | sees cameras, returns future actions | `docs/vla_bin.md`, measured offline 2026-12-16 |
| Action tick | 15 Hz | takes the next action, checks it, sends it | `CONFIG['fps']` |
| Dense commands | 45 Hz with `rate=50` | splits one action into small steps | `_Run._send` |
| Safety question | every 0.25 s | is the robot still armed and fresh? | `SAFETY_EVERY_S` |
| Servo loop | inside the motor, much faster | drives the motor to the angle | vendor hardware |

The policy trained here learned from data at 15 frames per second. So the skill runs at 15 Hz.
Running slower makes every motion slower than the demonstration showed.

=== "Idea"

    <!-- no-diagram: the constants are the picture -->

    **In one line:** the rate and the limits are plain numbers in one dictionary (`fps` is on `CONFIG`:46).

=== "Real code"

    ```python linenums="43" title="aiworker_robot/skills/vla_bin.py, lines 43-54 (rate and speed limits of a policy run)"
    --8<-- "aiworker_robot/skills/vla_bin.py:43:54"
    ```

## Do not stall while the policy thinks

The policy needs about 200 ms to answer. A tick is 67 ms. If the loop waited, the arm would stop every time.

The fix is **action chunking**: the policy returns many future actions at once. See [Imitation learning](imitation.md).
The loop runs those actions while the next request is already on its way.

![Two threads that share one queue of actions](img/learn-b-chunk.svg)

*The control loop never waits for the network.*

This runner is `ChunkExecutor` in the sibling repository `vlaserve`, file `vlaserve/client.py`. It is not part of
this repository, so it is described here and not copied. What it does:

| Rule | Why |
|---|---|
| a second thread reads the robot and asks the server | the control loop keeps its rate |
| by default it asks again when half of the chunk is left | the answer arrives before the queue is empty |
| actions whose time passed while the server worked are dropped | the arm never replays old orders |
| a new chunk replaces what is left of the old one | newest view of the cameras wins |
| an empty queue counts as a **stall** | you can see in the run report that the server was too slow |

Example with numbers. A chunk of 50 actions lasts `50 / 15 = 3.3 s`. A new one is asked at 25 actions left.
The answer takes 0.2 s, or 3 actions. There is plenty of margin.

## Keeping time: the deadline, not the nap

There are two ways to write "repeat 15 times a second". They look alike and behave differently.

| Way | Code idea | Real period |
|---|---|---|
| Sleep a fixed time after the work | `work(); sleep(period)` | period **plus** the work |
| Sleep until a deadline | `next += period; work(); sleep(next - now)` | the period |

The second way is correct. It is also what `ChunkExecutor` does: it adds one period to `next_tick` each time.

This project met the first mistake. The option `rate=` splits one action into several small commands.
Its first version slept a fixed time between those commands. Measured on the robot on 2026-12-29:

| What | Before `rate` | First `rate` code |
|---|---|---|
| Tick length | 66 ms | 76 to 83 ms |
| Arm speed (95th percentile) | 0.29 to 0.30 rad/s | 0.18 to 0.20 rad/s |

The **95th percentile** is the value that 95 % of the samples stay below. It shows the fast moments without the
single strangest sample. These are small trials, and the numbers are observations.

The fix times every small command from the **start of the tick**. Its effect on the robot is **not measured** yet.

=== "Idea"

    <!-- no-diagram: the table above is the picture -->

    **In one line:** `due` (`_send`:377) is computed from `began`, the start of the tick.

    | Name | Meaning |
    |---|---|
    | `began` | the time the tick started |
    | `points` | commands per action: `round(rate / 15)`, so `rate=50` gives 3 |
    | `index` | which small command, from 1 to `points` |
    | `due` | when command number `index` must leave |

    Reading and sending take time, but `due` does not move. So the tick does not stretch.

=== "Real code"

    ```python linenums="369" title="aiworker_robot/skills/vla_bin.py, lines 369-385 (commands timed from the start of the tick)"
    --8<-- "aiworker_robot/skills/vla_bin.py:369:385"
    ```

## Old data is dangerous

A loop is only closed if what it reads is new. A frozen camera picture looks normal to a neural network.
The robot would keep moving on a view of the past.

So every input has an age limit.

| Input | Too old after | What happens |
|---|---|---|
| Camera frame in a policy run | 1.0 s | the run stops with "no recent frame" |
| Joint state in the motion service | 1.0 s | the service disarms and cancels the goals |
| Leader arm data in pedal follow (`robot_teleop`) | 0.2 s | following stops |

=== "Idea"

    <!-- no-diagram: the table above is the picture -->

    **In one line:** the motion service looks at the age of the joint state and disarms when it is stale
    (`check_watchdog`:127). A program that keeps checking like this is called a **watchdog**.

=== "Real code"

    ```python linenums="127" title="aiworker_robot/real/api.py, lines 127-138 (the watchdog)"
    --8<-- "aiworker_robot/real/api.py:127:138"
    ```

## Common mistakes

| Mistake | What you see | Better |
|---|---|---|
| `sleep(period)` after the work | the loop is slower than planned, the arm too | sleep until a deadline |
| waiting for the network inside the loop | the arm stops and starts at every chunk | ask in a second thread |
| running faster or slower than the training data | motions at the wrong speed | match the data's rate |
| trusting the last value forever | the robot acts on an old picture | give every input an age limit |
| using `time.time()` for periods | a clock change breaks the timing | use `time.monotonic()` |
| judging the loop by its average only | rare long ticks are hidden | log each tick; look at the slow ones |

## Try it

Pure Python. No robot and no simulator. Save this as `loop_timing.py` and run `python3 loop_timing.py`.

```python
"""Two ways to keep a 15 Hz loop: sleep a fixed time, or sleep until a deadline."""
import time

PERIOD = 1.0 / 15  # s, one tick
WORK = 0.010       # s, pretend reading and sending
TICKS = 30


def fixed_sleep():
    for _ in range(TICKS):
        time.sleep(WORK)
        time.sleep(PERIOD)  # the work time is added on top of the period


def deadline_sleep():
    next_tick = time.monotonic()
    for _ in range(TICKS):
        time.sleep(WORK)
        next_tick += PERIOD  # the deadline does not care how long the work took
        time.sleep(max(0.0, next_tick - time.monotonic()))


for loop in (fixed_sleep, deadline_sleep):
    started = time.monotonic()
    loop()
    tick = (time.monotonic() - started) / TICKS
    print('%-15s tick %.1f ms = %.1f Hz' % (loop.__name__, tick * 1000, 1 / tick))
```

Output of one run on the lab PC. Your numbers will differ a little.

```text
fixed_sleep     tick 76.9 ms = 13.0 Hz
deadline_sleep  tick 66.7 ms = 15.0 Hz
```

Now change `WORK` to `0.080`. The work is longer than the period.

- What rate does each loop reach?
- Why can no sleeping trick fix this one?

## Sources and status

| Item | State |
|---|---|
| Read | `skills/vla_bin.py`, `skills/_vla_io.py`, `real/api.py`, `docs/vla_bin.md`, `vlaserve/client.py` |
| Run | the Try it script |
| Measured 2026-12-29 on the robot, not yet in the repository docs | tick length and arm speed of the first `rate` code; small trials |
| Not run | every robot and server command; the effect of the timing fix on the robot |

**Next:** [5. Trajectories, lag, speed](trajectories.md)
