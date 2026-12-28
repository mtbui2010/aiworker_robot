# Roadmap

**Level: Understand.** For the history of the training plan; for results read [Train a policy](../50-train/index.md).

**In one sentence:** the early plan, from a scripted expert in the simulator to a trained policy.

!!! warning "This page is an older plan, not the current state"
    When it was written, no policy had been trained for the AI Worker. Since then the repo gained `vla_bin` skills, training scripts in `experiments/` and [Train a policy](../50-train/index.md), which reports rounds on real demonstrations. The plan below was given by the project owner; it is not written in a repo document, so it is **not checked** against any file.

## The plan: from a scripted expert to a trained policy

| Step | What |
|---|---|
| 1. A scripted expert | a hand-written script drives the simulated robot through a scene task (for example `workbench_pick_place`) and succeeds most of the time |
| 2. LeRobot data | the expert's runs are recorded as episodes in the LeRobot dataset format (camera images, robot state, action) |
| 3. A policy | train on those episodes: ACT, SmolVLA or pi0.5 are the candidates named in the plan; then run it in the simulator and compare it with the expert |

## Where step 1 stands

The building blocks exist: motion skills, `pick` and `place` in MuJoCo. As written then, they are not yet an expert for a whole task, and they record no data.

| Gap | Source |
|---|---|
| `pick` and `place` do not work on every item (the block slides out; `tote` and `load` are too wide) | `docs/pick_place.md` |
| no whole-task script and no episode recording in this repo | not found in the repo |
| a vision `find` is measured with a fake detector only; without a detector card `find`, `pick` and `place` answer "not configured" | `docs/motion_skills.md`, `docs/pick_place.md` |
| no collision check, no force or contact sensing | `docs/pick_place.md` |
| the policy layout is unconfirmed: action dim 17 (assumed) against 19 actuators | `docs/profiles.md` |
| camera poses are assumptions | `docs/scenes.md` |

## What exists for training, in the framework

| What | Detail |
|---|---|
| This repo's purpose | "simulation and VLA training" (`README.md:3`) |
| `robot_agent` | two robot-agnostic training images, openpi (pi0 / pi0.5) and LeRobot, built with `make build-openpi-train` and `make build-lerobot-train` (`robot_agent`, `docs/training_images.md`); they hold no robot name and no data; not run for this page |

How a practised skill is learned across the framework: [Learning by hand](https://mtbui2010.github.io/robot_agent/start/body/#learning) and [VLA skill](https://mtbui2010.github.io/robot_agent/start/body/#vla).

## Sources and status

<!-- no-code: sources list -->

| Read | Not checked |
|---|---|
| `docs/pick_place.md`, `docs/motion_skills.md`, `docs/profiles.md`, `docs/scenes.md`, `README.md` | the plan itself: given by the project owner, not written in a repo document |
