# 7. Teleoperation: leader and follower

**Level: Understand.**

**In one sentence:** a person drives the robot by hand, and the recording of that drive is what a policy later learns from.

Read [Safety](safety.md) first. A teleoperated robot moves as fast as your hand asks it to.

## What teleoperation is

**Teleoperation** means operating from a distance. A toy car with a remote control is the simplest case.

For robot learning it has a second job. While you drive, the computer records what the cameras saw and where the
joints went. Each recording is a **demonstration**. See [Recording and checking demonstrations](data.md).

| Way to drive | What you move | Good at | Weak at |
|---|---|---|---|
| Buttons and skills | named moves | repeatable poses | flowing motions |
| Keyboard | hand position, key by key | cheap tests | slow, one direction at a time |
| 3D mouse (SpaceMouse) | hand speed with a knob | one arm, fine motion | two arms at once |
| **Leader arms** | a copy of the robot's arms | two arms, natural motion | needs the extra hardware |

The demonstrations of this project come from leader arms.

## Leader and follower

Think of two puppets joined by strings. You move one, the other does the same.

- The **leader** is a light pair of arms that you wear or hold. Its motors are off. It only measures angles.
- The **follower** is the robot. It receives those angles as targets.

![From your hand to the robot arms](img/learn-b-pair.svg)

*The leader only measures. A program decides what reaches the follower.*

Because the leader has the same joint layout as the robot, no inverse kinematics is needed. Angle goes to angle.
(Inverse kinematics finds joint angles for a wanted hand pose, see [Frames and kinematics](kinematics.md).)

## Two ways to copy

This is the most important choice. Say your leader elbow is at 1.0 rad and the robot elbow at 0.2 rad.

| | Absolute | Relative |
|---|---|---|
| Rule | robot takes the leader's angle | robot copies the leader's **change** |
| Formula | `target = leader + offset` | `target = robot_start + (leader - leader_start)` |
| At the start | the robot walks to 1.0 rad | the robot stays at 0.2 rad |
| Risk | a big move at the start | a lasting difference between the two |
| Used by | the vendor's own follow | the pedal follow's default |

- `offset` is a fixed correction per joint, for example when the two zeros differ.
- `robot_start` and `leader_start` are the angles at the moment following began.

Both risks showed up here:

| Seen | Detail |
|---|---|
| the relative difference stays | 3.04 rad on two left joints in one audit (2026-12-10) |
| the grippers need an offset | the vendor adds +0.3 rad to the leader gripper |

The grippers are copied absolutely even in relative mode, so that "closed" stays closed.

!!! note "Where this code lives"
    The follow logic is in the sibling repository `robot_teleop` (`robot_teleop/follow_core.py`, class
    `FollowCore`). It is not part of this repository, so it is described here and not copied.

## Gates: the robot moves only while you say so

Your hands are on the leader arms. How do you say "start" and "stop"? Not with a mouse.

The answer here is a **foot pedal**. In `hold` mode the robot follows only while the pedal is pressed. Lift the
foot and it stops. This is a **dead-man switch**: doing nothing is the safe state.

| Way to start | How it stops | Note |
|---|---|---|
| Pedal, `hold` | release the pedal | nothing to remember |
| Pedal, `toggle` | press again | you must press to stop |
| Voice | say "stop" | hearing can fail |
| Vendor: both leader triggers for 2 s | the same again | hard to do while holding the arms |

Behind the pedal is a small state machine. Following is only possible in one of its states.

![States of the follow program](img/learn-b-gate.svg)

*Commands are sent in one state only. Releasing the pedal leads back to the precheck.*

| State | Meaning |
|---|---|
| `off` | nobody asked to follow |
| `precheck` | waiting for fresh data, no E-stop, robot inside its limits |
| `ready` | checks passed, waiting for the pedal |
| `engaged` | following |
| `stopping` | nothing is sent; the robot holds its last target |

## Safety rules of following

| Rule of the pedal follow | Value | Why |
|---|---|---|
| Data older than this stops | 0.2 s | a lost leader must not steer |
| A joint pushed past its limit for | 0.5 s | you are asking for the impossible |
| Speed cap (relative follow) | 0.6 rad/s | a fast hand does not become a fast robot |
| Soft start | 1.5 s | speed grows from zero, no jerk |
| Absolute mode: too far to start | 2.0 rad on the SG2 (1.0 by default) | refused, the joints are named |

In absolute mode the robot first walks to your pose, slower when it is farther away. Nothing checks collisions
on that walk.

!!! danger "The follow goes around the motion service"
    It publishes to the arm controllers directly. Disarm and STOP at our service switch the pedal follow off only
    through the dashboard's bridge. The vendor's own follow is **not** affected at all.

=== "Idea"

    <!-- no-diagram: a short bridge -->

    **In one line:** robot_agent asks `safety_status` (`adapter`:32) and switches a follow off after a Disarm or STOP.

    This was seen working in the simulator. On the real robot it is not verified. See
    [Controls and safety](../20-hardware/safety.md#4-pedal-spacemouse-and-voice-robot_teleop).

=== "Real code"

    ```python linenums="32" title="aiworker_robot/configs/adapter.py, lines 32-40 (what the teleop bridge reads)"
    --8<-- "aiworker_robot/configs/adapter.py:32:40"
    ```

!!! warning "One publisher at a time"
    The leader follow, the pedal follow and a policy run all write on the arm command topics. Two writers make the
    arm jump between two goals. Turn the others off first.

## The same road for a policy

The policy skill of this repository sends to the very topics that teleoperation used while recording.
The robot therefore receives the kind of command it received in the demonstrations.

=== "Idea"

    <!-- no-diagram: two constants -->

    **In one line:** `COMMAND_TOPICS` (`_vla_io`:35) are the leader broadcaster topics, one per arm.

    | Choice | Value | Why |
    |---|---|---|
    | topics | the leader's command topics | the controllers already listen there |
    | point time | 0.1 s (`POINT_TIME_S`); `point=` can shorten it to 0.07 | the same as the recording teleop |

=== "Real code"

    ```python linenums="28" title="aiworker_robot/skills/_vla_io.py, lines 28-35 (point time and command topics)"
    --8<-- "aiworker_robot/skills/_vla_io.py:28:35"
    ```

## Teleoperation quality becomes policy quality

A policy copies what you did, including what you did badly. Watch your own habits.

| Habit while recording | What the policy learns |
|---|---|
| long pauses to think | to stand still in the middle of the task |
| shaky, hesitant moves | to shake |
| going back and forth near the object | to wander |
| the same object place every time | to go to that place without looking |
| an idle arm drooping low | a right hand in the wrong place |
| a different start pose each day | uncertainty at the start |

This repository has a cleaning tool for some of these (`make bin-data-clean`), see [Data](data.md).
Better demonstrations are cheaper than cleaning them.

### Remember the lag

The follower reaches your command late: about 0.75 to 1.15 s in the pedal audit of 2026-12-10
(`robot_teleop` `docs/vendor_behaviour.md`). That changes what is recorded.

| Recorded as | Meaning |
|---|---|
| action | what you commanded (leader side) |
| state | where the robot actually was (follower side) |

At the same moment the two differ. A policy learns "seeing this, command that", lag included.
Teach yourself to move slowly and smoothly, then the difference stays small.

## A demonstration without a person

A policy run can also record itself: `to_train=True`. You then answer one question, keep or drop.
This collects data without driving the leader arms. It is **untested on the real robot** in the repository docs.
Details: [Real robot](../50-train/real-robot.md) and [Data](../50-train/data.md).

Why this project replaced the vendor's way of starting and recording is told in
[Collecting data](../50-train/data-collection.md).

## Common mistakes

| Mistake | Result | Better |
|---|---|---|
| starting absolute follow from a far pose | a large move | align first, check the difference |
| expecting relative follow to line up later | the difference never goes away | align, or use absolute |
| leaving the vendor's follow on | two publishers fight | switch it off before the pedal follow |
| forgetting the leader's joystick | head and lift ignore the dashboard | switch the joystick controller off |
| recording fast, jerky moves | a jerky policy | move as you want the robot to move |
| trusting a camera you did not check | useless episodes | look at the frames first |

## Try it

Pure Python. One joint, two ways of following. Save as `follow.py` and run `python3 follow.py`.

```python
"""Relative and absolute following of one joint, with a speed cap."""
RATE = 100.0      # Hz, how often the follower gets a command
SPEED_CAP = 0.6   # rad/s


def clip(value, low, high):
    return max(low, min(high, value))


def follow(mode, leader_start, follower_start, leader_move, seconds=3.0):
    """The leader moves by `leader_move` rad during the first second; returns the follower's end angle."""
    follower = follower_start
    for tick in range(int(seconds * RATE)):
        t = tick / RATE
        leader = leader_start + leader_move * min(t, 1.0)
        if mode == 'relative':
            wanted = follower_start + (leader - leader_start)  # copy the change
        else:
            wanted = leader                                    # copy the pose
        follower += clip(wanted - follower, -SPEED_CAP / RATE, SPEED_CAP / RATE)
    return follower


for mode in ('relative', 'absolute'):
    end = follow(mode, leader_start=1.0, follower_start=0.2, leader_move=0.3)
    print('%-8s follower ends at %.2f rad, leader at 1.30 rad, offset %.2f' % (mode, end, 1.30 - end))
```

Output:

```text
relative follower ends at 0.50 rad, leader at 1.30 rad, offset 0.80
absolute follower ends at 1.30 rad, leader at 1.30 rad, offset 0.00
```

Now set `seconds=1.0`. How far behind is the absolute follower, and why?

## Sources and status

| Item | State |
|---|---|
| Read | `skills/_vla_io.py`, `configs/adapter.py`, `docs/real_robot.md`; in `robot_teleop`: `follow_core.py`, `docs/design.md`, `docs/vendor_behaviour.md`, `docs/leader_align.md` |
| Run | the Try it script |
| Not run | every teleoperation command |
| Not verified | the pedal follow has not been completed on the real robot; the Disarm bridge there |

**Next:** [8. Imitation learning](imitation.md)
