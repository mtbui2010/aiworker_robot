# Learn VLA from scratch

**Level: Understand.** For anyone who knows some Python and nothing about robots.

**In one sentence:** fourteen lessons from "what is a joint" to "why does my policy shake on the real robot".

A **VLA** (vision-language-action model) reads camera images and a sentence, and outputs the next movements of a robot.
The examples come from one task on the ROBOTIS AI Worker: pick up a bottle, pass it to the other hand, drop it in a bin.

## The road

| # | Lesson | You can then |
|---|---|---|
| **A. The robot** | | |
| 1 | [Joints, arms, grippers, cameras](robot-parts.md) | name every number the robot gives and takes |
| 2 | [Frames and kinematics](kinematics.md) | turn joint angles into a hand position, and back |
| 3 | [Computers and ROS 2](software.md) | follow a command from your code to a motor |
| **B. Robot control** | | |
| 4 | [Control loops and rates](control-loop.md) | say why timing changes how a robot moves |
| 5 | [Trajectories, lag and speed](trajectories.md) | explain shaking and slowness |
| 6 | [Safety](safety.md) | stop the robot, and know what stops it for you |
| 7 | [Teleoperation](teleop.md) | know where the training data comes from |
| **C. VLA** | | |
| 8 | [Imitation learning](imitation.md) | describe what a policy learns and how it fails |
| 9 | [Data](data.md) | record and check demonstrations |
| 10 | [Classic models](classic-models.md) | place ACT, Diffusion Policy, RT, Octo and OpenVLA |
| 11 | [The newest models](recent-models.md) | choose a model for a new task |
| 12 | [Inside SmolVLA](smolvla.md) | follow one prediction through the network |
| 13 | [Training and fine-tuning](training.md) | train a policy and read the result |
| 14 | [On the real robot](on-robot.md) | find the cause when it behaves badly |

## How to use it

- Read in order. Each lesson builds on the one before and ends with one exercise.
- Exercises use plain Python or the [MuJoCo simulation](../40-simulation/mujoco.md). No real robot is needed.
- For the full record of experiments, see [Train a policy](../50-train/index.md).
- Text marked **Not run** was written from the code and has not been executed.
