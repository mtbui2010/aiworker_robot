---
hide:
  - navigation
verified_at:
  repo: 9602372
---

# aiworker_robot

**Level: Use.** Anyone new to the project: read this, then [Quick start](10-quick-start/quick-start.md).

**In one sentence:** `aiworker_robot` is the robot package of the ROBOTIS AI Worker (FFW-SG2 by default, FFW-BG2 with `ROBOT=ffw_bg2`): pick, lift and place in a factory, on top of `robot_agent`.

![One request: a button, the API, a skill, the sim service, MuJoCo](assets/img/start-home.svg)

In the [robot as a body](https://mtbui2010.github.io/robot_agent/start/body/), this repo is the **Skills** of the AI Worker: a two-arm robot on a lift with a 2-joint head. See [Where it fits](00-start-here/where-it-fits.md).

| Layer | Who | What it does |
|---|---|---|
| People | `robotapp` | the dashboard |
| Brain | `robot_agent` | plans, runs, serves the API |
| Skills | **this repo** | skills, profile, scenes, container files; no planning code |
| Body frame | `robot_body` | robot profile, HTTP door, motion pieces, the shared `mk/robot.mk` |
| World | MuJoCo, Isaac or the real robot | where the joints move |

| I want to | Go to |
|---|---|
| run the simulator | [Quick start](10-quick-start/quick-start.md) |
| know the hardware and its safety rules | [Parts](20-hardware/parts.md), [Controls and safety](20-hardware/safety.md) |
| set up and use the dashboard | [Set up](30-software/setup.md), [Dashboard and demos](30-software/dashboard-and-demos.md) |
| train a policy | [Train a policy](50-train/index.md) |
| call the API | [API for robot_agent](80-reference/api.md) |

!!! danger "`make run` without `SIM` means the real robot"
    `make run`, `status` and `logs` without `SIM` talk to the real FFW-SG2 (`README.md`, `mk/real.mk`). The service starts DISARMED. It is a process of its own: a dead or hung API does **not** stop or disarm it (there is no heartbeat). Read `docs/real_robot.md` and [Controls and safety](20-hardware/safety.md) first. The simulator needs `SIM=mujoco|issac` or `make sim`.

!!! warning "What this site did not run"
    The site was written without running docker, ROS or MuJoCo (2026-12-03, rechecked against the code without running it). Results are quoted from the repo's documents, not re-measured. The [Train a policy](50-train/index.md) pages report their own runs.

## The robot in the framework

=== "Idea"

    **In one line:** a request goes dashboard, API, skill, sim service, MuJoCo.

    ![One request through this repo](assets/img/start-home.svg)

    ### robotapp

    | Fact | Value |
    |---|---|
    | What it is | the dashboard, a separate repo; nothing here calls it |
    | How to connect | add the robot `http://localhost:21021` (`docs/api.md`) |
    | What it shows | the skills, the camera streams, the shortcut buttons |
    | Not checked here | the robotapp side |

    ### The robot_agent API

    `python -m aiworker_robot.serve` builds the `robot_agent` app and serves it. More on [The API page](80-reference/api.md).

    ### The skills

    A skill is one named action. The table is `aiworker_robot/configs/skills_config.py`: 29 names at this commit (`docs/api.md` still says 16).

    | Group | Skills |
    |---|---|
    | look at the scene | `scene_info`, `look` |
    | move the robot | `arm_joints`, `arm_pose`, `movej`, `movel`, `movet`, `grip`, `grip_state`, `lift`, `dlift`, `lift_state`, `moveh`, `head_state`, `init_arm`, `move_to` |
    | find and handle objects | `find`, `pick`, `place`, `grasp_succeed` |
    | real-robot safety and base | `robot_disarm`, `robot_stop`, `robot_safety`, `robot_arm`, `move_base` |
    | trained policy and navigation | `vla_bin`, `vla_bin_mix`, `vla_review`, `navigate_to` |

    ### The scene server

    It steps the physics and answers HTTP on `SCENE_PORT` (22021 mujoco, 22022 issac).

    | Robot | What runs as the scene server |
    |---|---|
    | SG2 (default) | the motion service on the sim link: `python -m aiworker_robot.real --link mujoco`, DISARMED |
    | BG2 | `sim/scripts/scene_server.py` |

    ### The MuJoCo scene

    `load_scene(name)` reads a scene file, compiles the model and applies the "ready" pose. The robot model is downloaded by `fetch_models.sh` into `sim/third_party` (Apache-2.0). See [Scenes](40-simulation/scenes.md).

=== "Real code"

    ```python linenums="141" title="aiworker_robot/serve.py, lines 141-166 (main)"
    --8<-- "aiworker_robot/serve.py:141:166"
    ```

    ```python linenums="9" title="aiworker_robot/configs/skills_config.py, lines 9-39 (SKILL_CONFIGS)"
    --8<-- "aiworker_robot/configs/skills_config.py:9:39"
    ```

    ```python linenums="22" title="aiworker_robot/skills/scene.py, lines 22-33 (scene_info)"
    --8<-- "aiworker_robot/skills/scene.py:22:33"
    ```

    ```bash linenums="101" title="sim/scripts/run_scene.sh, lines 101-104 (SG2 switch)"
    --8<-- "sim/scripts/run_scene.sh:101:104"
    ```

    ```python linenums="105" title="sim/scripts/scene_loader.py, lines 105-116 (load_scene)"
    --8<-- "sim/scripts/scene_loader.py:105:116"
    ```

## What is done and what is not

<!-- no-code: a status table -->

| Done (in the repo) | Not done, or not verified |
|---|---|
| workshop scenes, rendered (`docs/scenes.md`) | the real robot: `docs/real_robot.md` says nothing there was run against it; [Real robot](50-train/real-robot.md) reports later policy runs |
| skills, camera connections, shortcut buttons (`docs/api.md`) | no collision check (`docs/api.md`) |
| `pick` and `place` measured in MuJoCo, not on every item (`docs/pick_place.md`) | `tote` and `load` are wider than the gripper; no force or contact sensing |
| SG2 and BG2 profiles, `sourced` / `assumed` labels | camera poses and several real-robot values are `assumed` |
| container family `aiworker_<distro>` (`docs/containers.md`) | Isaac: `make run SIM=issac` keeps the BG2 (`docs/commands.md`) |
| `vla_bin` skills and a [training path](50-train/index.md) | the [Roadmap](80-reference/roadmap.md) is an older plan |

## Sources and status

<!-- no-code: sources list -->

| Read | For |
|---|---|
| `README.md`, `Makefile`, `mk/mujoco.mk`, `mk/real.mk` | default robot, run modes |
| `docs/api.md`, `docs/real_robot.md`, `docs/pick_place.md`, `docs/scenes.md` | status and limits |
| `aiworker_robot/serve.py`, `configs/skills_config.py`, `skills/scene.py`, `sim/scripts/run_scene.sh`, `scene_loader.py` | the embeds |

**Not run:** docker, ROS, MuJoCo, robotapp, any robot. The newest local commits may not be on GitHub yet.
