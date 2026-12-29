# 5. Sending joint trajectories: lag, smoothness, speed

**Level: Understand.**

**In one sentence:** you send where the joints should be and when; the arm gets there late, and most motion problems start there.

Read [Control loops and rates](control-loop.md) first. Joints and angles are in [Joints, arms, cameras](robot-parts.md).

## What a trajectory is

Ask a friend to move a chair. "Over there" is a target. "Over there, in two seconds" is a target with a time.

A **trajectory** is a list of such orders. Each order is a **point**: an angle for every joint, and a time to be there.

| Word | Meaning |
|---|---|
| Point | one set of joint angles |
| `time_from_start` | how long the arm has to reach the point |
| Controller | the program on the robot that turns points into motor orders |
| Servo | a motor with its own sensor and its own small control loop |

![From your program to the motors](img/learn-b-point.svg)

*Your code only names the goal. Two layers below do the moving.*

## One point, one message

In ROS 2 the message is `trajectory_msgs/JointTrajectory`. This repository builds it in one place.

=== "Idea"

    <!-- no-diagram: the diagram above shows the path -->

    **In one line:** `fill_trajectory` (`trajectory`:11) puts joint names and one point into a message.

    | Field | Content |
    |---|---|
    | `joint_names` | which joints, in order |
    | `positions` | one angle per name, in rad |
    | `time_from_start` | seconds plus nanoseconds |
    | header | left empty: the controller starts when the point arrives |

=== "Real code"

    ```python linenums="11" title="aiworker_robot/trajectory.py, lines 11-18 (build a one-point trajectory)"
    --8<-- "aiworker_robot/trajectory.py:11:18"
    ```

There are two ways in this repository to send points.

| | Motion service (buttons, skills) | Policy run (`vla_bin`) |
|---|---|---|
| How often | one goal per move | one point per arm, 15 times a second or more |
| `time_from_start` | computed from distance and speed cap | 0.1 s; 0.07 to 0.1 with `point=` |
| Waits for the arm? | yes, and judges the result | no |
| Speed cap of the service | applies | **does not apply** |

For a single move, the service computes the time like this:

`duration = max( largest |change| / speed , 0.5 s )`

- `change` is target minus measured angle, per joint, in rad.
- `speed` is the cap, in rad/s. `make run` uses 0.5 rad/s.
- `0.5 s` is the shortest time, so a tiny move is not a jerk.

So a 1 rad move takes 2 s. All joints of the move share this time and arrive together.

A policy does not have "a move". It has a new opinion 15 times a second. Waiting for each one is too slow,
so the skill streams points straight to the controller topics.

=== "Idea"

    <!-- no-diagram: the table above is the picture -->

    **In one line:** `send` (`_vla_io`:332) sends one point per arm and does not wait.

=== "Real code"

    ```python linenums="332" title="aiworker_robot/skills/_vla_io.py, lines 332-342 (one tick: one point per arm)"
    --8<-- "aiworker_robot/skills/_vla_io.py:332:342"
    ```

## Lag: the arm is always late

Turn the hot water tap. The water gets warm a little later. If you keep turning because it is still cold, you
burn yourself. A robot arm has the same delay, called **lag**: command now, motion later.

| Where the delay comes from | Example |
|---|---|
| the message travels | network and ROS |
| the controller fills the way | `time_from_start` 0.1 s |
| the servo smooths its own motion | a motion profile inside the motor |
| the arm has mass | it cannot start or stop at once |

Numbers from this robot family, measured in different ways:

| Measured | Lag | Where |
|---|---|---|
| target against measured state in policy logs | 0.33 or 0.40 s | [Real robot](../50-train/real-robot.md) |
| follower reaching a command, pedal audit of 2026-12-10 | about 0.75 to 1.15 s | `robot_teleop` `docs/vendor_behaviour.md` |

Lag depends on the controller settings and on the kind of motion. Do not copy one number to another setup.

### A simple model of lag

A useful first model: each moment, the joint closes a fixed share of the gap to its command.

`angle_change = (command - angle) x dt / T`

- `command` is what you asked for; `angle` is where the joint is.
- `dt` is a small time step, in seconds.
- `T` is the **time constant**, in seconds. A larger `T` means a lazier joint.

The model gives one very useful rule. If the command stays a distance `gap` ahead, the joint moves at about:

`speed = gap / T`

Keep that rule in mind for the next section.

## The speed limit that made the arm slow

A policy run cuts every action to a speed limit: 1.0 rad/s for arm joints. At 15 Hz one step is 0.067 rad.

The question is: one step from **where**?

![Stepping from the measured joint or from the last command](img/learn-b-lead.svg)

*Same speed limit, very different speed.*

| Step from | Command is ahead of the arm by | Speed the arm reaches |
|---|---|---|
| the measured angle | at most 0.067 rad | about `0.067 / T` |
| the last command, at most `lead` ahead | up to `lead`, for example 0.15 rad | up to the speed limit |

This happened on 2026-12-29 (observation, not a controlled study):

- With steps from the measured joint the arm moved about 0.2 rad/s, although the limit was 1.0.
- The policy's target ran ahead of the arm.
- The gap passed the **jump stop** of 0.6 rad, and the run ended.
- Stepping from the last command, at most `lead = 0.15` rad ahead, fixed it.

=== "Idea"

    <!-- no-diagram: the diagram above shows both cases -->

    **In one line:** `limit_action` (`vla_bin`:123) does the jump stop, then the step, then the optional `lead`.

    | Part | What it does |
    |---|---|
    | `gap` | target minus measured angle |
    | jump stop | an arm joint farther than 0.6 rad ends the run |
    | `step` | speed limit divided by 15 |
    | `out` | measured angle plus the clipped gap (the old way) |
    | `ahead` | last command plus one step, held within `lead` of the arm |

    `lead` is off by default (0). The allowed range is 0 to 0.4 rad, below the jump stop.

=== "Real code"

    ```python linenums="123" title="aiworker_robot/skills/vla_bin.py, lines 123-142 (speed limit, jump stop, lead)"
    --8<-- "aiworker_robot/skills/vla_bin.py:123:142"
    ```

!!! warning "Faster also means pushing harder"
    With `lead`, a blocked arm is pushed with an error of up to `lead` rad. Without it, only one step.
    Someone must hold the emergency stop.

## Smoothness

A smooth motion changes speed gently. A shaking arm changes speed many times a second.

Two different things can cause shaking:

| Cause | Looks like | Cure to try |
|---|---|---|
| the **numbers** jump: the policy's target moves back and forth | noisy target columns in the log | filter the targets |
| the **delivery** is in stairs: one new point every 67 ms | the arm moves, pauses, moves | send smaller steps more often |

### Filtering the targets

| Option of `vla_bin` | What it does | Cost |
|---|---|---|
| `smooth=A` (default 0.5) | mixes each arm target with the one sent before | more lag as `A` grows |
| `chunk_smooth=True` | fits a small curve over 7 actions of a chunk | no lag; needs the whole chunk |
| `seam_blend=S` | fades from the old chunk into the new one over `S` seconds | follows the new view a bit later |
| `rtc=True` | the server guides a new chunk towards the old one | reacts later to what cameras see |

The moving average is one line of maths:

`sent = (1 - A) x new + A x previous_sent`

`A` is the weight of the past, from 0 (off) to just below 1. On recorded targets the jitter fell from 0.085
without it to 0.035 at 0.5 and 0.019 at 0.7; the demonstrations had 0.010 (`docs/vla_bin.md`). Grippers are not filtered.

=== "Idea"

    <!-- no-diagram: the formula above is the picture -->

    **In one line:** `_smoothed` (`vla_bin`:353) keeps the last sent target and mixes it with the new one.

=== "Real code"

    ```python linenums="353" title="aiworker_robot/skills/vla_bin.py, lines 353-366 (moving average of the arm targets)"
    --8<-- "aiworker_robot/skills/vla_bin.py:353:366"
    ```

The chunk filter is a **Savitzky-Golay** filter. It fits a parabola to each action and its neighbours.
Because it looks both ways, the curve does not shift in time.

=== "Idea"

    <!-- no-diagram: a short function -->

    **In one line:** `smooth_chunk` (`_vla_chunk`:16) replaces each row by the middle value of the fitted curve.

=== "Real code"

    ```python linenums="16" title="aiworker_robot/skills/_vla_chunk.py, lines 16-30 (no-lag filter over a chunk)"
    --8<-- "aiworker_robot/skills/_vla_chunk.py:16:30"
    ```

### Denser commands

With `rate=50` the skill cuts each action into small equal steps. The count per action is a whole number,
`round(50 / 15) = 3`, so the arm gets 45 commands a second.

| Setting | Commands per second | Time between commands |
|---|---|---|
| off (default) | 15 | 67 ms |
| `rate=30` | 30 | 33 ms |
| `rate=50` | 45 | 22 ms |

What the trials showed (2026-12-29, **small**: 4 episodes per setting, judged by observation):

- Filtering (`smooth`, `chunk_smooth`) and `rtc` did **not** remove the shaking.
- Sending evenly spaced commands with `rate=50` **did**.

This is not proof. It points to delivery, not to noisy numbers, as the main cause in those runs.
The code of this loop is on [the previous page](control-loop.md#keeping-time-the-deadline-not-the-nap).

!!! note "The older text in `docs/vla_bin.md`"
    It calls `rate` and `lead` "untested on the robot". The observations above are newer and not yet written there.

## Speed: what really limits it

The speed you see is the smallest of several limits.

| Limit | Value in a policy run | Value in a button move |
|---|---|---|
| speed limit | 1.0 rad/s arms, 3.0 rad/s grippers | 0.5 rad/s with `make run` |
| how far the command leads the arm | one step, or `lead` | the whole move is one goal |
| the policy itself | it copies the speed of the demonstrations | none |
| the loop's rate | 15 Hz must be kept | none |

The 99th percentile of the demonstrations' arm speed was 0.55 rad/s. So the 1.0 limit is about twice the data.
If the arm is slower than the demonstrations, the speed limit is probably not the reason. Look at `lead` and the tick time.

## Common mistakes

| Mistake | Result | Better |
|---|---|---|
| reading "command sent" as "arm arrived" | the next step starts from a wrong place | read the measured joints |
| stepping from the measured joint only | a slow arm, then a jump stop | a bounded `lead` |
| raising the speed limit to fix slowness | nothing changes, or a violent move | measure the gap and the tick first |
| adding filters until it looks smooth | more lag, late corrections | change one option, compare logs |
| two programs publishing on one command topic | the arm jumps between two goals | one publisher at a time |
| a very short `time_from_start` for a long way | the controller tries to jump | short times only for tiny steps |

## Try it

Pure Python, a toy joint with lag. Save as `speed_limit.py` and run `python3 speed_limit.py`.

```python
"""A toy joint with lag: compare stepping from the measured angle and from the last command."""
FPS = 15.0          # commands per second
SPEED_LIMIT = 1.0   # rad/s
LAG = 0.33          # s, time constant of the toy joint
MAX_JUMP = 0.6      # rad, the jump stop


def clip(value, low, high):
    return max(low, min(high, value))


def run(lead, seconds=3.0):
    """The policy moves its target at 0.5 rad/s; returns (angles of the joint, when it stopped)."""
    step = SPEED_LIMIT / FPS
    measured, command, history = 0.0, 0.0, []
    for tick in range(int(seconds * FPS)):
        target = 0.5 * tick / FPS
        if abs(target - measured) > MAX_JUMP:
            return history, tick / FPS
        if lead:  # step from the last command, at most `lead` ahead of the joint
            command = clip(command + clip(target - command, -step, step), measured - lead, measured + lead)
        else:     # step from the measured joint
            command = measured + clip(target - measured, -step, step)
        measured += (command - measured) * (1 / FPS) / LAG  # the joint chases its command
        history.append(measured)
    return history, None


for lead in (0.0, 0.15, 0.25):
    history, stopped = run(lead)
    last_second = history[-int(FPS):]
    speed = (last_second[-1] - last_second[0]) / ((len(last_second) - 1) / FPS)
    note = 'jump stop at %.1f s' % stopped if stopped else 'no jump stop'
    print('lead %.2f: joint speed %.2f rad/s, %s' % (lead, speed, note))
```

Output:

```text
lead 0.00: joint speed 0.20 rad/s, jump stop at 2.0 s
lead 0.15: joint speed 0.45 rad/s, no jump stop
lead 0.25: joint speed 0.50 rad/s, no jump stop
```

The 0.20 rad/s looks like the robot. It is a toy: `LAG = 0.33` was chosen from the logs above.

Then try `LAG = 0.15` and `LAG = 0.6`. Which setting needs the larger `lead`?

## Sources and status

| Item | State |
|---|---|
| Read | `trajectory.py`, `skills/vla_bin.py`, `skills/_vla_io.py`, `skills/_vla_chunk.py`, `real/safety.py`, `docs/vla_bin.md`, `docs/real_robot.md` |
| Run | the Try it script (a toy model, not the robot) |
| Observed 2026-12-29, not yet in the repository docs | slow arm and jump stop; shaking with and without `rate` |
| Not run | every robot command |

**Next:** [6. Safety](safety.md)
