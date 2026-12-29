---
hide:
  - navigation
verified_at:
  repo: 9602372
---

# Where it fits

**Level: Understand.** Readers who know the [Home page](../index.md) and want this repo's place in the whole system.

**In one sentence:** this repo is the **Skills** of one robot, the ROBOTIS AI Worker (FFW-SG2 by default, FFW-BG2 with `ROBOT=ffw_bg2`), plus its practice room.

A skill is one named action, such as `look`, `movej` or `pick`, that the brain or a person can call. The practice room is a set of MuJoCo workshop scenes. The highlighted block is this repo. The table under the figure links to each part.

![The robot as a body: senses, brain, nerves, skills, body frame, understanding, VLA skill and eyes](../assets/img/start-body.svg)

| Part (link: its page) | What it is |
|---|---|
| [Senses, voice](https://mtbui2010.github.io/robot_agent/start/body/#senses) | talks to people |
| [Brain](https://mtbui2010.github.io/robot_agent/start/body/#brain) | plans commands |
| [Nerves](https://mtbui2010.github.io/robot_agent/start/body/#nerves) | bus and connections |
| [Skills](https://mtbui2010.github.io/robot_agent/start/body/#skills) | `kcare_robot`, `aiworker_robot` |
| [Body frame](https://mtbui2010.github.io/robot_agent/start/body/#body) | limits and reflexes |
| [Understanding](https://mtbui2010.github.io/robot_agent/start/body/#understanding) | vision, language and speech servers |
| [VLA skill](https://mtbui2010.github.io/robot_agent/start/body/#vla) | practised motion |
| [Eyes](https://mtbui2010.github.io/robot_agent/start/body/#eyes) | cameras and sensors |

## What this repo gives the body

=== "Idea"

    **In one line:** skills, eyes, a practice room and a profile for one robot.

    <!-- no-diagram: the body figure above shows the parts -->

    | Part of the body | What is here | What to know |
    |---|---|---|
    | [Skills](https://mtbui2010.github.io/robot_agent/start/body/#skills) | read the scene, move arms, grippers, lift and head, find, pick, place | see [The API](../80-reference/api.md#the-skills) |
    | [Eyes](https://mtbui2010.github.io/robot_agent/start/body/#eyes) | head, two wrist and one overview camera in sim | camera poses are assumptions; `find` does not use them |
    | [Practice room](https://mtbui2010.github.io/robot_agent/start/body/#practice) | MuJoCo [scenes](../40-simulation/scenes.md); an Isaac sim | Isaac keeps the BG2 |
    | [Body frame](https://mtbui2010.github.io/robot_agent/start/body/#body) | a [profile](../30-software/profiles.md) with joint limits and speed caps | see below |

    | Question | Answer |
    |---|---|
    | What goes through `robot_body`? | skills use only `robot_body.skill` (standard library), then HTTP to the sim service |
    | And the sim side? | HTTP door, inverse kinematics, motion, e-stop latch |
    | Stop and safety | `POST /estop` and `POST /cancel`; **no collision check** (`docs/api.md`) |
    | A trained policy? | `vla_bin` skills exist; see [Train a policy](../50-train/index.md) |
    | A real robot? | `make run` without `SIM` is the real FFW-SG2, starts DISARMED (`docs/real_robot.md`) |

    Whether `robot_body`'s watchdog acts on the simulated moves was not checked.

=== "Real code"

    ```python linenums="9" title="aiworker_robot/configs/skills_config.py, lines 9-39 (SKILL_CONFIGS)"
    --8<-- "aiworker_robot/configs/skills_config.py:9:39"
    ```

    ```python linenums="80" title="sim/scripts/scene_server.py, lines 80-96 (build_door)"
    --8<-- "sim/scripts/scene_server.py:80:96"
    ```

## The two ways to command it

<!-- no-code: the two modes are features of robot_agent and the dashboard -->

| Way | What happens | On this robot |
|---|---|---|
| [Step by step](https://mtbui2010.github.io/robot_agent/start/body/#mode-step) | a person picks one skill, the robot runs only that one | the dashboard's [shortcut buttons](../80-reference/api.md#shortcut-buttons) are made for this |
| [Autonomous](https://mtbui2010.github.io/robot_agent/start/body/#mode-auto) | the brain reasons, acts, observes and corrects | `aiworker_robot/configs/manifest.yaml` says what each skill needs and changes; an autonomous run was **not checked** |

The [central page](https://mtbui2010.github.io/robot_agent/start/body/#modes) explains both.

## Sources and status

<!-- no-code: sources list -->

| Read | For |
|---|---|
| `README.md`, `docs/api.md`, `docs/real_robot.md` | default robot, stop routes, real robot |
| `aiworker_robot/configs/skills_config.py`, `sim/scripts/scene_server.py` | the embeds |

**Not run:** anything.
