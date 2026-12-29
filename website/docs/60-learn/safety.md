# 6. Safety: E-stop, limits, jump stop

**Level: Understand.**

**In one sentence:** never trust one protection; put several independent checks between a program and the motors.

This page teaches the ideas. The buttons, commands and checklists of this robot are in
[Controls and safety](../20-hardware/safety.md). Read that page before you touch hardware.

## Why robots need this

A wrong line in a web page shows a wrong picture. A wrong line in a robot program moves several kilograms of metal.

A kitchen has a fuse, a smoke alarm and a fire blanket. They are not the same thing, and none of them replaces
being careful. A robot needs the same layers.

| What can go wrong | Example |
|---|---|
| a bug | radians read as degrees |
| a trained model guesses badly | it sees a view it never saw in training |
| old data | a camera stopped and the last picture stays |
| a lost link | the network cable is loose |
| a person | pressing the wrong button |

!!! danger "No collision check"
    No part of this software checks for collisions on the real robot. An allowed angle can still hit a table.

## Layers

| Layer | Stops | Needs working software? |
|---|---|---|
| Power switch, hardware E-stop | everything | no |
| Software E-stop latch | every command through the motion service | yes |
| Disarm, STOP | moves through the motion service | yes |
| Limits and watchdog | too far, too fast, old data | yes |
| Checks inside a skill | wrong start, wild targets | yes |

The order matters. The layer that needs the least software is the strongest.

A **policy run** passes its own chain of checks before anything reaches the arm.

![Checks on the way from the policy to the arm](img/learn-b-checks.svg)

*Each tick passes all checks. The orange one ends the whole run.*

## E-stop: two different things

**E-stop** means emergency stop. The same word is used for two devices. Do not mix them up.

| | Hardware E-stop | Software E-stop |
|---|---|---|
| What it is | a physical button | a message to our motion service |
| Works if the PC hangs | yes | no |
| Works if the network breaks | depends on the device | no |
| Effect here | see [Controls and safety](../20-hardware/safety.md) | disarm, cancel goals, latch |

A **latch** stays set until someone releases it. Ours is saved in a file, so a restart is still stopped.
Releasing it does **not** arm the robot. Arming is a second, deliberate action.

!!! warning
    What each hardware stop does electrically (cut power, hold, or go limp) is not verified on this robot.
    Arms can fall under gravity when power is off.

## Armed and disarmed

The motion service starts **disarmed**: it refuses every move. A person must arm it.

![States of the motion service](img/learn-b-states.svg)

*Disarm returns to the left. Clearing the latch returns to Disarmed, never to Armed.*

| From | Action | To |
|---|---|---|
| Disarmed | Arm | Armed |
| Armed | Disarm, or watchdog | Disarmed |
| any | software E-stop | E-stop latched |
| E-stop latched | clear | Disarmed |
| Armed | STOP | Armed, goals cancelled |

=== "Idea"

    <!-- no-diagram: the state diagram above -->

    **In one line:** `arm` (`api`:155) says no while latched, unlinked or stale; every command asks `_refusal` (`api`:440).

=== "Real code"

    ```python linenums="155" title="aiworker_robot/real/api.py, lines 155-168 (arm can be refused)"
    --8<-- "aiworker_robot/real/api.py:155:168"
    ```

    ```python linenums="440" title="aiworker_robot/real/api.py, lines 440-450 (why a command is refused)"
    --8<-- "aiworker_robot/real/api.py:440:450"
    ```

Arming is also hidden from the planner, the program that picks actions from your words.

=== "Idea"

    <!-- no-diagram: one short function -->

    **In one line:** `robot_arm` (`robot_safety`:24) refuses a call without the operator word.

    This protects against a planner's mistake. It is **not** access control: anyone who can reach the service can arm.

=== "Real code"

    ```python linenums="23" title="aiworker_robot/skills/robot_safety.py, lines 23-31 (only the operator arms)"
    --8<-- "aiworker_robot/skills/robot_safety.py:23:31"
    ```

## STOP is not E-stop

| Button | Cancels the running move | Refuses new moves |
|---|---|---|
| STOP | yes | no |
| Disarm | yes | yes, until Arm |
| Software E-stop | yes | yes, until clear **and** Arm |

=== "Idea"

    <!-- no-diagram: the table above -->

    **In one line:** `stop` (`api`:176) counts each press and cancels goals; the controllers then hold the pose.

    The count matters. A skill that moves in several steps reads it between steps, so a press in that gap is not lost.

=== "Real code"

    ```python linenums="176" title="aiworker_robot/real/api.py, lines 176-186 (STOP)"
    --8<-- "aiworker_robot/real/api.py:176:186"
    ```

## Limits: position, step, speed

A **limit** cuts or refuses a command that is out of bounds.

| Limit | Question | Motion service | Policy run |
|---|---|---|---|
| Position | is the angle inside the joint's range? | refused | cut to the range |
| Step | how much may one command change? | cut | one tick of the speed limit |
| Speed | how fast? | 0.5 rad/s with `make run` | 1.0 rad/s arms |
| Not a number | is every value real? | refused | the run stops |

Cutting a step keeps the **direction**. All joints are scaled by the same factor:

`factor = 1 / max( |change| / step )`, only when that maximum is above 1.

- `change` is how far a joint is asked to move.
- `step` is how far it may move in one command.

Cutting each joint alone would change the path of the hand. In the `hold_right` option that mistake made the
hand dip 10 cm on the way up.

=== "Idea"

    <!-- no-diagram: the formula above -->

    **In one line:** `step_scale` (`safety`:59) finds the factor, `duration_s` (`safety`:67) the time.

=== "Real code"

    ```python linenums="59" title="aiworker_robot/real/safety.py, lines 59-70 (step factor and move time)"
    --8<-- "aiworker_robot/real/safety.py:59:70"
    ```

### A trap: not a number

`NaN` means "not a number". Every comparison with it is false. So `min(max(nan, low), high)` does not protect you.

The policy path therefore checks for it first and sends nothing.

=== "Idea"

    <!-- no-diagram: a short check -->

    **In one line:** `send` (`_vla_io`:332) refuses the whole command if one value is broken.

=== "Real code"

    ```python linenums="332" title="aiworker_robot/skills/_vla_io.py, lines 332-342 (checks before a command leaves)"
    --8<-- "aiworker_robot/skills/_vla_io.py:332:342"
    ```

## Jump stop

A speed limit alone turns a wild target into a slow, steady trip to the wrong place. A **jump stop** does not
follow such a target at all. It ends the run.

| Target is away from the measured arm joint by | What happens |
|---|---|
| less than one step | sent as it is |
| more than a step, up to 0.6 rad | cut to the speed limit |
| more than 0.6 rad | **the run ends**, nothing of this command is sent |

The grippers are not part of the jump stop.

With `lag_ok=True` (off by default) a joint may pass 0.6 rad while the target moves smoothly and the arm is still
moving towards it, up to 1.2 rad. See [On the real robot](on-robot.md#stops-mid-way).

A jump stop has two usual causes:

| Cause | What it means |
|---|---|
| the policy really asks for a far pose | wrong start pose, or a view it does not know |
| the arm is too slow for its commands | the target ran away from a lagging arm, see [Trajectories](trajectories.md) |

=== "Idea"

    <!-- no-diagram: the table above -->

    **In one line:** the check is the first thing `limit_action` does (`vla_bin`:130).

=== "Real code"

    ```python linenums="130" title="aiworker_robot/skills/vla_bin.py, lines 130-134 (the jump stop)"
    --8<-- "aiworker_robot/skills/vla_bin.py:130:134"
    ```

## Start pose check

A learned policy only knows the situations in its training data. Every demonstration here began near a few poses.

So a real run is refused when an arm joint is more than 0.15 rad outside those start ranges.
`any_start=True` overrides it, and the run log says so.

=== "Idea"

    <!-- no-diagram: one function -->

    **In one line:** `start_pose_problems` (`vla_bin`:100) returns the joints that are outside; empty means fine.

=== "Real code"

    ```python linenums="100" title="aiworker_robot/skills/vla_bin.py, lines 100-120 (near a training start?)"
    --8<-- "aiworker_robot/skills/vla_bin.py:100:120"
    ```

## Watchdog, and every end holds

Two more habits:

- A **watchdog** looks by itself. It does not wait for a command to notice old data.
- **Every end holds.** Done, Stop, jump or crash: the arms are told to stay where they are now.

The motion service watches the joint state every 0.25 s and disarms when it is older than 1 s.
A policy run asks the service at most every 0.25 s whether it is still armed and not stopped.

=== "Idea"

    <!-- no-diagram: two short functions -->

    **In one line:** `check_service` (`_vla_io`:319) raises when the robot must not move; `hold` (`_vla_io`:344) freezes the arms.

=== "Real code"

    ```python linenums="319" title="aiworker_robot/skills/_vla_io.py, lines 319-330 (ask the service)"
    --8<-- "aiworker_robot/skills/_vla_io.py:319:330"
    ```

    ```python linenums="344" title="aiworker_robot/skills/_vla_io.py, lines 344-352 (command the arms to stay)"
    --8<-- "aiworker_robot/skills/_vla_io.py:344:352"
    ```

## What is not protected

Knowing the gaps is part of safety.

| Gap | Consequence |
|---|---|
| no collision check | an arm can hit things, or the other arm |
| policy runs publish to the controllers themselves | the service's speed cap and step limit do not apply to them |
| other tools publish to the same controllers | Disarm and STOP do not act on the vendor's leader follow |
| no lock between controllers | "one controller at a time" is a rule for people |
| a dead robot API | it does not stop or disarm the motion service |
| software safety has not been proven on the hardware | it is tested against a robot in memory and a simulator |

The full list of paths around the service is in
[Controls and safety](../20-hardware/safety.md#8-what-goes-around-the-motion-service).

## A routine for trying something new

| Step | Why |
|---|---|
| run it in the simulator | mistakes cost nothing |
| dry run: `execute=False` | reads and asks the policy, sends nothing |
| check the area and the way to cut power | software may fail |
| one person watches the robot, hand on the stop | screens react late |
| short first run, for example `seconds=20` | less can go wrong |
| read the log before the next run | do not repeat an unexplained stop |

## Common mistakes

| Mistake | Better |
|---|---|
| "the software stop is enough" | test the hardware stop before each session |
| raising a limit because a run stopped | find out why it stopped |
| thinking STOP disarms | use Disarm |
| thinking Disarm stops every program | know which paths go around |
| checking `min(max(x, lo), hi)` only | refuse `NaN` first |
| looking at the screen while the arm moves | look at the arm |

## Try it

This uses the repository's own pure safety rules. Nothing is connected. Save as `step_clip.py` and run it from
the repository root: `PYTHONPATH=. python3 step_clip.py`.

```python
"""Use the repo's own pure safety rules. Run from the repository root."""
from aiworker_robot.real.safety import SafetyConfig, SafetyConfigError, duration_s, step_scale

config = SafetyConfig()  # the code defaults: 0.1 rad per command, 0.3 rad/s

deltas = {'joint1': 0.30, 'joint2': -0.15, 'joint3': 0.05}  # the move asked for, rad
factor = step_scale(deltas, {name: config.step_rad for name in deltas})
sent = {name: round(value * factor, 3) for name, value in deltas.items()}
print('factor', round(factor, 3))
print('sent  ', sent)
print('time  ', round(duration_s(sent, {name: config.max_speed_rad_s for name in sent}, config), 2), 's')

try:
    SafetyConfig(step_rad=float('nan'))
except SafetyConfigError as error:
    print('refused:', error)
```

Output:

```text
factor 0.333
sent   {'joint1': 0.1, 'joint2': -0.05, 'joint3': 0.017}
time   0.5 s
refused: step_rad must be a finite number above 0, got nan
```

Note that these are the code defaults. `make run` starts the service with much larger steps (3.2 rad) and 0.5 rad/s.

Questions: why is the time 0.5 s and not 0.33 s? What happens to the path if you cut each joint to 0.1 alone?

## Sources and status

| Item | State |
|---|---|
| Read | `real/api.py`, `real/safety.py`, `skills/robot_safety.py`, `skills/_vla_io.py`, `skills/vla_bin.py`, `skills/_vla_hold.py`, `docs/real_robot.md` |
| Run | the Try it script |
| Not run | Arm, Disarm, STOP, E-stop and every run on the robot |
| Not verified | what the hardware stops do electrically |

**Next:** [7. Teleoperation](teleop.md)
