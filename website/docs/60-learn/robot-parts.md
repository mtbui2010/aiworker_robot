# Joints, arms, grippers, cameras

**Level: Understand.** For anyone who knows some Python. No robot knowledge is needed.

**In one sentence:** to a program, a robot is a list of numbers it can read, a list of numbers it can set, and a few cameras.

![The robot as a program sees it: readings and camera images go in, joint targets go out](img/learn-a-state.svg)

## The everyday picture

Stand up and reach for a cup. Your shoulder turns, your elbow bends, your wrist twists, your fingers close.
Each of these is one simple motion. Your brain picks all of them at once, while your eyes watch.

A robot does the same with motors. The words are:

| Your body | Robot word | What it is |
|---|---|---|
| elbow, knuckle | **joint** | one place that moves, in one way, driven by a motor |
| upper arm, forearm | **link** | a rigid piece between two joints |
| hand and fingers | **gripper** | the tool at the end of the arm |
| feeling where your arm is | **joint sensor** (encoder) | reads the angle of a joint |
| eyes | **camera** | a grid of pixels, many times a second |
| "reach for it" | **policy** or **skill** | the program that picks the next joint targets |

The robot of this course is the ROBOTIS AI Worker, model FFW-SG2. Its full parts list is in
[Parts of the robot](../20-hardware/parts.md). This page explains the ideas behind that list.

## Joints: one number each

A joint moves in **one** way only. That is why one number describes it completely.

| Kind | Motion | Unit | Example on this robot |
|---|---|---|---|
| **revolute** | turns about an axis, between two limits | radian (rad) | every arm joint |
| **prismatic** | slides along a line | metre (m) | the lift |
| **continuous** | turns without limits | radian | drive wheels |
| **fixed** | never moves | none | the camera mounts |

A **radian** is the usual angle unit in robot code. A full turn is 2 x 3.1416 = 6.2832 rad.
So 1 rad is about 57.3 degrees, and a right angle is about 1.571 rad. In Python: `math.radians(90)`.

Each joint also has a **lower limit** and an **upper limit**. Past them the arm would hit itself or break a cable.

Here is one joint as this repository declares it. Note that every value says where it comes from.
`sourced` means read from a file of the robot's maker. `assumed` means we chose it.

```yaml linenums="82" title="profile/ffw_sg2.yaml, lines 82-104 (one joint of the left arm)"
--8<-- "profile/ffw_sg2.yaml:82:104"
```

| Field | Meaning |
|---|---|
| `lower`, `upper` | the position limits, rad |
| `home` | the position at startup |
| `max_velocity` | the fastest we allow, rad per second |
| `max_step` | the largest change one command may ask for, rad |

## Arms: a chain of joints

An arm is links and joints in a row, like a chain. Moving a joint moves **everything after it**.
Move your shoulder, and your hand moves too. Move your wrist, and your shoulder does not.

![The left arm chain: lift, shoulder joints 1 to 3, elbow joint 4, wrist joints 5 to 7, gripper](img/learn-a-chain.svg)

Each of the two arms has **7 joints**, named `arm_l_joint1` to `arm_l_joint7` (right arm: `arm_r_...`).

A **degree of freedom** (DoF) is one independent motion. Placing a hand in space needs 6:
three for position (x, y, z) and three for orientation (how the hand is turned).

The arm has 7, one more than needed. The extra one lets the elbow move while the hand stays still.
Try it: hold the edge of a table and swing your elbow out and in.

| Part | Joints | Numbers |
|---|---|---|
| lift (moves both shoulders up and down) | `lift_joint` | 1 |
| head (aims the head camera) | `head_joint1`, `head_joint2` | 2 |
| left arm and gripper | `arm_l_joint1..7`, `gripper_l_joint1` | 8 |
| right arm and gripper | `arm_r_joint1..7`, `gripper_r_joint1` | 8 |
| **total** | | **19** |

The mobile base also has motors. It is driven by a speed ("go forward at 0.1 m/s"), not joint by joint,
so it is not among the 19.

### The two arms are mirror images

The same number on the left and on the right arm does not give the same shape. Some joints must flip sign.

```python linenums="10" title="aiworker_robot/joints_mirror.py, lines 10-10"
--8<-- "aiworker_robot/joints_mirror.py:10:10"
```

```python linenums="21" title="aiworker_robot/joints_mirror.py, lines 21-23 (mirror)"
--8<-- "aiworker_robot/joints_mirror.py:21:23"
```

The limits mirror too. The left arm's joint 2 goes from 0 to 3.14 rad, the right one from -3.14 to 0.

## Grippers: one number for two fingers

The gripper (model RH-P12-RN) looks complex, but it has **one** commanded joint.
The other finger joints follow it mechanically. A URDF file calls such a follower a **mimic** joint.

| Finger joint, rad | Opening, mm | Meaning |
|---|---|---|
| 0.0 | 107.6 | fully open |
| 0.72 | about 37 | where it stops on the test bottle |
| 1.1 | 0 | fully closed |

The angles 0 and 1.1 come from the robot description. The width in millimetres is **computed** on a straight line, not measured.

```python linenums="59" title="aiworker_robot/skills/grip.py, lines 59-64 (finger angle to opening)"
--8<-- "aiworker_robot/skills/grip.py:59:64"
```

This is a line through two known points: (closed angle, closed width) and (open angle, open width).

One useful trick falls out. If you command "close" and the joint stops early, something is between the fingers.
The skill reports this as `blocked: true`.

## State and action: the two vectors

A **vector** here is just a list of numbers in a fixed order. A learned policy uses two of them.

| Vector | Question it answers | For one arm | For two arms |
|---|---|---|---|
| **state** | where am I now? | 7 angles + 1 gripper angle | 16 |
| **action** | where should I go next? | 7 target angles + 1 gripper target | 16 |

The order matters more than anything. If training used "left arm first" and your code sends "right arm first",
nothing crashes. The robot just does something wrong.

The order and limits used to drive the arms from a policy are written down once:

```python linenums="30" title="aiworker_robot/skills/_vla_io.py, lines 30-43 (joint order and limits)"
--8<-- "aiworker_robot/skills/_vla_io.py:30:43"
```

| Name | Meaning |
|---|---|
| `SIDE_JOINTS` | for each side, the 8 names in the order of the vector |
| `COMMAND_TOPICS` | where the targets of each arm are sent (see [Computers and ROS 2](software.md)) |
| `JOINT_LIMITS` | every target is cut to this range before it is sent |

## Cameras: the eyes

A camera gives an **image**: a grid of pixels. Each pixel has three values, red, green and blue, from 0 to 255.
In Python it is a NumPy array of shape `(height, width, 3)`.

| Camera | Where | What it sees best | Moves with |
|---|---|---|---|
| head | on top | the whole table, where things are | head and lift |
| left wrist | at the left hand | the last few centimetres before a grasp | the left arm |
| right wrist | at the right hand | the same for the right hand | the right arm |

The wrist cameras also give a **depth** image: for each pixel, the distance in millimetres.
The head camera of this robot has no depth topic.

A policy is trained on images of one exact size and direction. At run time the live images must be made
the same way. This repository turns each wrist frame by 90 degrees and resizes it, as the training export did:

```python linenums="61" title="aiworker_robot/skills/_vla_io.py, lines 61-64 (wrist frame like training)"
--8<-- "aiworker_robot/skills/_vla_io.py:61:64"
```

Topic names, resolutions and camera positions are listed in
[Cameras, joints, grippers](../20-hardware/cameras-and-joints.md). They are not repeated here.

## From text file to Python

Where do the names and limits live? In a **URDF** (Unified Robot Description Format): an XML file
that lists every link and joint of a robot. This repository keeps the robot's own copy in `profile/ffw_sg2/`.

It reads that file with a few lines of standard Python:

```python linenums="40" title="aiworker_robot/urdf_kinematics.py, lines 40-54 (read one joint)"
--8<-- "aiworker_robot/urdf_kinematics.py:40:54"
```

| URDF field | Meaning | Used for |
|---|---|---|
| `parent`, `child` | the links before and after the joint | building the chain |
| `origin` | where the joint sits on the parent | kinematics (next page) |
| `axis` | the line it turns about or slides along | kinematics |
| `limit` | lowest, highest, fastest | safety checks |
| `mimic` | follows another joint | gripper fingers |

## Common mistakes

| Mistake | What you see | Fix |
|---|---|---|
| degrees sent where radians are expected | a huge or refused move (`90` rad is 14 turns) | convert with `math.radians`; name variables `_rad`, `_deg` |
| the joint order of the vector is wrong | the robot moves the wrong joints, no error | match by **name**, never by position alone |
| copying left-arm angles to the right arm | a strange pose or a limit error | apply the mirror signs |
| reading `gripper = 1` as "open" | the gripper closes | here 0 is open and 1.1 is closed |
| live images differ from training images | the policy misses the object | same size, same rotation, same camera topic |

Units are not the same everywhere in this repository. The motion layer uses radians.
The arm **skills** that people call take and return degrees:

```python linenums="36" title="aiworker_robot/skills/arm.py, lines 36-38 (radians in, degrees out)"
--8<-- "aiworker_robot/skills/arm.py:36:38"
```

## Try it

Read the real robot description and print the joints of the left arm. No robot and no extra packages are needed.
Save this as `try_parts.py` in the repository root, then run `PYTHONPATH=. python3 try_parts.py`.

```python
from aiworker_robot.joints_mirror import mirror
from aiworker_robot.urdf_kinematics import UrdfModel

model = UrdfModel.from_file('profile/ffw_sg2/ffw_sg2_follower.urdf')
# the joints between the floor frame and the left tool: the lift, then 7 arm joints
for name in model.movable_joints('end_effector_l_link'):
    joint = model.joint(name)
    print(f'{name:13s} {joint.kind:9s} {joint.lower:7.3f} .. {joint.upper:6.3f}')

pose = [17.9, 2.7, 10.1, -94.0, 11.3, -17.0, -20.0]  # left arm, degrees
print([round(v, 1) for v in mirror(pose)])  # the same pose on the right arm
```

Output (run for this page):

```text
lift_joint    prismatic  -0.500 ..  0.000
arm_l_joint1  revolute   -3.140 ..  3.140
arm_l_joint2  revolute    0.000 ..  3.140
arm_l_joint3  revolute   -3.140 ..  3.140
arm_l_joint4  revolute   -2.936 ..  1.079
arm_l_joint5  revolute   -3.140 ..  3.140
arm_l_joint6  revolute   -1.570 ..  1.570
arm_l_joint7  revolute   -1.580 ..  1.820
[17.9, -2.7, -10.1, -94.0, -11.3, -17.0, 20.0]
```

Then answer: which joint has the narrowest range? Which signs did the mirror flip?

## Sources and status

Read: `profile/ffw_sg2.yaml`, `aiworker_robot/urdf_kinematics.py`, `joints_mirror.py`, `skills/grip.py`,
`skills/arm.py`, `skills/_vla_io.py`. The script above was run. Nothing was run on the robot.

**Next:** [Frames and kinematics](kinematics.md)
