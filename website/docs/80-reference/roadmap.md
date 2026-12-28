# Roadmap

!!! warning "This page is a plan, not a result"
    No policy was trained or run for the AI Worker. This repo has no episodes, no training config and no checkpoint, and no VLA skill. The plan below was given by the project owner; it is not written in a repo document, so it is **not checked** against any file.

## The plan: from a scripted expert to a trained policy

1. **A scripted expert.** A hand-written script drives the simulated robot through a scene task (for example `workbench_pick_place`) and succeeds most of the time.
2. **LeRobot data.** The expert's runs are recorded as episodes in the LeRobot dataset format (camera images, robot state, action).
3. **A policy.** Train a policy on those episodes: ACT, SmolVLA or pi0.5 are the candidates named in the plan. Then run it in the simulator and compare it with the expert.

## Where step 1 stands

The building blocks exist: motion skills, `pick` and `place` in MuJoCo (not yet on GitHub). They are not yet an expert for a whole task, and they record no data.

| Gap | Source |
|---|---|
| `pick` and `place` do not work on every item (the block slides out; `tote` and `load` are too wide) | `docs/pick_place.md` |
| no whole-task script and no episode recording in this repo | not found in the repo |
| a vision `find` is measured with a fake detector only; without a detector card `find`, `pick` and `place` answer "not configured" | `docs/motion_skills.md`, `docs/pick_place.md` |
| no collision check, no force or contact sensing | `docs/pick_place.md` |
| the policy layout is unconfirmed: action dim 17 (assumed) against 19 actuators | `docs/profiles.md` |
| camera poses are assumptions | `docs/scenes.md` |

## What exists for training, in the framework

- This repo's one-line purpose already says "simulation and VLA training" (`README.md:3`). The training part is not started.
- `robot_agent` documents two robot-agnostic training images: one for openpi (pi0 / pi0.5) and one for LeRobot policies, built with `make build-openpi-train` and `make build-lerobot-train` (`robot_agent`, `docs/training_images.md`). They hold no robot name and no data. They were not run for this robot.

How a practised skill is learned across the framework: [Learning by hand](https://mtbui2010.github.io/robot_agent/start/body/#learning) and [VLA skill](https://mtbui2010.github.io/robot_agent/start/body/#vla).
