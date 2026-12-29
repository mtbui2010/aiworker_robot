# Frames and kinematics

**Level: Understand.** Read [Joints, arms, grippers, cameras](robot-parts.md) first.

**In one sentence:** kinematics turns joint angles into the position of the hand (forward), and a wanted hand position back into joint angles (inverse).

![Forward kinematics goes from joint angles to hand pose; inverse kinematics goes back](img/learn-a-fkik.svg)

## The everyday picture

"The cup is 30 cm to the left." Left of what? Of you, of the table, of the door?
A position means nothing until you say **from where** and **along which directions** you measure.

That "from where, along which directions" is a **frame**.

| Word | Meaning |
|---|---|
| **frame** | a point (the origin) plus three arrows at right angles: x, y, z |
| **position** | 3 numbers in a frame, metres |
| **orientation** | how one frame is turned compared with another |
| **pose** | position plus orientation |
| **transform** | the pose of one frame seen from another |

## The frames of this robot

The main frame is `base_link`, fixed to the body. All poses in this repository are given in it.

| Arrow | Direction |
|---|---|
| x | forward |
| y | to the robot's left |
| z | up |

Each link carries its own frame. So the robot is a tree of frames, and each joint connects a parent to a child.

![Frames from the body to the hand: base_link, arm_base_link, wrist link 7, tool frame](img/learn-a-frames.svg)

The **tool frame** (`end_effector_l_link`, `end_effector_r_link`) sits between the fingers, 21.5 cm beyond the last wrist link.
When we say "the hand is at (x, y, z)", we mean this point.

The full list of robot frames, including the cameras, is in
[Cameras, joints, grippers](../20-hardware/cameras-and-joints.md).

## Orientation: angles and quaternions

Orientation also needs three numbers in principle. Two ways of writing it appear in this code.

| Form | Numbers | Good for | Weak point |
|---|---|---|---|
| **Euler angles** rx, ry, rz | 3 | people: "tilt 75 degrees" | order matters; breaks down at ry = 90 degrees |
| **Quaternion** x, y, z, w | 4 | code: combining and comparing turns | hard to read by eye |

A quaternion is a turn by an angle `a` about an axis `n` (an arrow of length 1):
`x, y, z = n * sin(a/2)` and `w = cos(a/2)`. No turn is `(0, 0, 0, 1)`.

The skills accept degrees and convert. The order is: first about x, then y, then z of the base frame.

```python linenums="24" title="aiworker_robot/skills/_rotation.py, lines 24-30 (Euler angles to quaternion)"
--8<-- "aiworker_robot/skills/_rotation.py:24:30"
```

## Forward kinematics: angles to hand pose

**Question:** all joint angles are known. Where is the hand?

**Idea:** walk the chain from the body to the hand. At each joint, do two steps.

1. Go to where the joint is mounted (the URDF `origin`).
2. Turn about the joint's axis by the joint angle (or slide, for the lift).

Each step is a transform: a rotation `R` (a 3 x 3 table of numbers) and a shift `p` (3 numbers).
Doing transform A then transform B gives one transform again:

| Result | Formula | In words |
|---|---|---|
| rotation | `R = Ra Rb` | turn by A, then by B |
| position | `p = pa + Ra pb` | B's shift, turned by A, added to A's shift |

The second line is the heart of it. B's shift is measured in A's frame, so A's rotation must turn it first.

```python linenums="62" title="aiworker_robot/urdf_kinematics.py, lines 62-67 (A followed by B)"
--8<-- "aiworker_robot/urdf_kinematics.py:62:67"
```

The turn about an axis uses a standard formula (Rodrigues' formula):

```python linenums="78" title="aiworker_robot/urdf_kinematics.py, lines 78-86 (rotation about an axis)"
--8<-- "aiworker_robot/urdf_kinematics.py:78:86"
```

And the whole forward kinematics is a loop of those two steps:

```python linenums="170" title="aiworker_robot/urdf_kinematics.py, lines 170-174 (walk the chain)"
--8<-- "aiworker_robot/urdf_kinematics.py:170:174"
```

| Property | Forward kinematics |
|---|---|
| number of answers | exactly one |
| cost | a few small multiplications per joint |
| can it fail? | only on a bad input (unknown joint, not a number) |

### A worked number

With every joint at 0, the left tool is at `(-0.02, 0.227, 0.575)` m. The arm hangs straight down, to the left of the body.

Now bend only the elbow (`arm_l_joint4`) to -90 degrees. The tool moves to `(0.578, 0.227, 1.091)` m.
The forearm now points forward, so x grew. It also rose, so z grew. y did not change: the elbow turns about y.

Lower the lift by 0.2 m on top of that, and z drops to 0.891 m. Nothing else changes.

## Inverse kinematics: hand pose to angles

**Question:** the hand should be at this pose. Which joint angles do that?

This is the harder direction.

| Case | Why | Example |
|---|---|---|
| no answer | the point is too far, or a limit is in the way | a cup 2 m away |
| many answers | 7 joints, 6 wishes | elbow high or elbow low |
| fragile answer | near a **singularity** | arm fully stretched |

A **singularity** is a pose where some hand direction cannot be produced by any small joint motion.
Stretch your arm straight: your hand can no longer move farther away, whatever you do.

There is no simple formula for a general 7-joint arm. So we **search**.

1. Start at the current angles.
2. Compute the pose with forward kinematics.
3. Compare with the target. The difference is the **error** `e`.
4. Ask how the hand moves when each joint moves a little. That table is the **Jacobian** `J`.
5. Find the small joint change `dq` that reduces `e`. Apply it. Repeat.

![The inverse kinematics loop: forward kinematics, error, Jacobian, joint step, repeat](img/learn-a-ik.svg)

In symbols:

| Symbol | Size for one arm | Meaning |
|---|---|---|
| `q` | 7 | joint angles |
| `e` | 6 | position error (3) and orientation error (3) |
| `J` | 6 x 7 | row i, column k: how much error direction i changes per radian of joint k |
| `dq` | 7 | the change we apply |
| `λ` | 1 | damping: how careful we are |

The plain wish is `J dq = e`. Near a singularity this asks for enormous `dq`.
**Damped least squares** adds caution:

`dq = Jᵀ (J Jᵀ + λI)⁻¹ e`

`Jᵀ` is `J` with rows and columns swapped. `I` is the identity table. A larger `λ` gives smaller, safer steps.

The solver used here lives in the sibling library `robot_body` (`robot_body/kinematics/solver.py`, not copied here).
It also keeps each joint inside its limits, and caps one step at 0.3 rad.

## Straight lines

If you only send the final angles, every joint moves evenly. The hand then travels on a **curve**, not a line.
To push straight into a gap, the line must be cut into many close points, each solved with inverse kinematics.

| Move | You give | Hand path | Skill |
|---|---|---|---|
| joint move | 7 angles | a curve | `movej` |
| line in the body frame | pose in `base_link` | straight | `movel` |
| line along the hand | offsets along the hand's own axes | straight | `movet` |

```python linenums="60" title="aiworker_robot/real/sg2_kinematics.py, lines 60-71 (waypoints of a line)"
--8<-- "aiworker_robot/real/sg2_kinematics.py:60:71"
```

`LINE_STEP_M` is 0.005, so there is one waypoint every 5 mm. If any point has no solution, the line is refused.

`movet` must turn "2 cm along my fingers" into a body-frame offset. That is one rotation of a vector:

```python linenums="125" title="aiworker_robot/skills/arm.py, lines 125-133 (hand-frame step)"
--8<-- "aiworker_robot/skills/arm.py:125:133"
```

One trap is handled a few lines above. On this robot the tool frame's z points **back** toward the wrist.
The skill flips `dz` and `rz`, so that `+dz` means "out along the fingers".

## Where VLA policies stand

Many public datasets give actions as hand motions, so their policies need inverse kinematics on the robot.
The policy trained here outputs **joint angles** directly.

| Action space | The policy outputs | Needs IK at run time | Moves to another robot |
|---|---|---|---|
| joint space | joint targets | no | poorly |
| hand (end-effector) space | hand pose changes | yes | more easily |

You will meet both again in [Classic models](classic-models.md).

## Common mistakes

| Mistake | What you see | Fix |
|---|---|---|
| a pose without its frame | the hand goes to the wrong place | always write "in `base_link`" |
| `(w, x, y, z)` mixed with `(x, y, z, w)` | a wildly turned hand, no error | this repo uses `(x, y, z, w)`; MuJoCo files use `(w, x, y, z)` |
| forgetting the lift | heights off by up to 0.5 m | include `lift_joint` in forward kinematics |
| expecting `movej` to go straight | the hand sweeps through an obstacle | use `movel`, and keep space clear |
| asking IK for an unreachable point | the move is refused | move the target closer, or change the hand's orientation |
| comparing two quaternions number by number | `q` and `-q` look different | they are the same turn |

## Try it

Forward kinematics on the real robot description, then a tiny inverse kinematics with two joints.
Save as `try_kinematics.py` in the repository root and run `PYTHONPATH=. python3 try_kinematics.py`.

```python
import math
from aiworker_robot.urdf_kinematics import UrdfModel

model = UrdfModel.from_file('profile/ffw_sg2/ffw_sg2_follower.urdf')
TOOL = 'end_effector_l_link'
# forward kinematics: straight arm, bent elbow, bent elbow with the lift lowered
for q in ({}, {'arm_l_joint4': -math.pi / 2}, {'arm_l_joint4': -math.pi / 2, 'lift_joint': -0.2}):
    position, _ = model.forward(TOOL, q)
    print([round(v, 3) for v in position])


def tool_xz(q):
    """x and z of the tool for two joints: shoulder pitch and elbow."""
    position, _ = model.forward(TOOL, {'arm_l_joint1': q[0], 'arm_l_joint4': q[1]})
    return position[0], position[2]


# inverse kinematics: change the two angles until the tool is at the target
target, q, h = (0.45, 0.95), [0.0, -1.0], 1e-5
for step in range(50):
    now = tool_xz(q)
    ex, ez = target[0] - now[0], target[1] - now[1]
    if math.hypot(ex, ez) < 0.001:  # closer than 1 mm
        break
    # Jacobian: how x and z change when one angle changes a little
    plus1, plus2 = tool_xz([q[0] + h, q[1]]), tool_xz([q[0], q[1] + h])
    a, b = (plus1[0] - now[0]) / h, (plus2[0] - now[0]) / h  # dx/dq1, dx/dq2
    c, d = (plus1[1] - now[1]) / h, (plus2[1] - now[1]) / h  # dz/dq1, dz/dq2
    det = a * d - b * c
    # solve J * delta = error, then take half of it to stay safe
    q = [q[0] + 0.5 * (d * ex - b * ez) / det, q[1] + 0.5 * (a * ez - c * ex) / det]
print(step, [round(math.degrees(v), 1) for v in q], [round(v, 3) for v in tool_xz(q)])
```

Output (run for this page):

```text
[-0.02, 0.227, 0.575]
[0.578, 0.227, 1.091]
[0.578, 0.227, 0.891]
7 [18.6, -93.4] [0.45, 0.949]
```

The search needed 7 steps. Now set `target = (1.5, 0.95)`, which is out of reach. Watch what the numbers do without damping.

## Sources and status

Read: `aiworker_robot/urdf_kinematics.py`, `skills/arm.py`, `skills/_rotation.py`, `real/sg2_kinematics.py`,
and `robot_body`'s solver. The script was run. Straight lines (they need MuJoCo) were **Not run** for this page.

**Next:** [Computers and ROS 2](software.md)
