# Roadmap

!!! warning "This page is a plan, not a result"
    Nothing on this page was built or measured. There are no scores, no episode counts and no training runs for the AI Worker in this repo. The plan below was given by the project owner; it is not written in a repo document, so it is **not checked** against any file. The only repo facts are listed in the last section.

## The plan: from a scripted expert to a trained policy

1. **A scripted expert.** A hand-written script drives the simulated robot through a scene task (for example `workbench_pick_place`) and succeeds most of the time. It needs the pieces that are missing today: joint and gripper control, and a tuned grasp.
2. **LeRobot data.** The expert's runs are recorded as episodes in the LeRobot dataset format (camera images, robot state, action).
3. **A policy.** Train a policy on those episodes: ACT, SmolVLA or pi0.5 are the candidates named in the plan. Then run it in the simulator and compare it with the expert.

## What blocks step 1 today

Each point is a gap stated in the repo:

| Gap | Source |
|---|---|
| no joint states and no commands over any bridge | `docs/scenes.md:68-69` |
| no grasp attempted, friction and contact not tuned | `docs/scenes.md:74` |
| the policy layout is unconfirmed: action dim 17 (assumed) against 19 actuators | `docs/profiles.md:49-50` |
| the two skills only read the scene; none moves the robot | `aiworker_robot/configs/skills_config.py:3-6` |
| camera poses are assumptions | `docs/scenes.md:27` |

## What exists for training, in the framework

- This repo's one-line purpose already says "simulation and VLA training" (`README.md:3`).
- `robot_agent` documents two robot-agnostic training images: one for openpi (pi0 / pi0.5) and one for LeRobot policies, built with `make build-openpi-train` and `make build-lerobot-train` (`robot_agent/docs/training_images.md:1-10`). They hold no robot name and no data. They were not run for this robot.
- This repo has no dataset, no training config and no checkpoint.

Next page to update when step 1 starts: [The API for robot_agent](api.md), the "What is not there yet" list.
