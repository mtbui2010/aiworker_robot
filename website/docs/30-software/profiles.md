# Profiles

**Level: Understand.** For anyone who adds or changes a robot fact. Read [setup, the robot profile](setup.md#7-the-robot-profile) first.

**In one sentence:** a profile (`profile/<name>.yaml`, read through `aiworker_robot/profile.py`) holds the robot facts, each with its origin.

Code never names a robot (`docs/profiles.md`). The core framework must work for any robot, so a missing fact switches a feature off instead of being guessed.

| Part of a fact | Meaning |
|---|---|
| `value` | the number or name; `null` = unknown |
| `source` | `sourced` (taken from a file or URL) or `assumed` (our guess) |
| `ref` | where it came from, or why it is only assumed |

## Every value says where it came from

=== "Idea"

    A value is a fact `{value, source, ref}`:

    - `source: sourced`: the value comes from `ref` (a URL, or a file and line).
    - `source: assumed`: our guess, or unknown; `ref` says why.
    - `value: null`: unknown. A feature that needs it stays off. A bare value with no wrapper is a schema error.

    Count in `profile/ffw_bg2.yaml` (`grep -c`, 2026-12-03): 78 `sourced` lines, 78 `assumed` lines, 18 `value: null` lines. On 2026-12-29 the same `grep -c` gave 78, 73 and 11.

    An example of each is in the Config tab.


    Code: [profile/ffw_bg2.yaml:L8-L26](https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/profile/ffw_bg2.yaml#L8-L26) (the file on GitHub is older than the one described here)

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    A fact is any dict with a `value` key:

    ```python linenums="27" title="aiworker_robot/aiworker_robot/profile.py, lines 27-29 (is_fact)"
    --8<-- "aiworker_robot/profile.py:27:29"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="9" title="aiworker_robot/profile/ffw_bg2.yaml, lines 9-23 (lift_joint: sourced and assumed)"
    --8<-- "profile/ffw_bg2.yaml:9:23"
    ```

## What the motion skills read

=== "Idea"

    These were added with the motion skills (not yet on GitHub):

    | Fact | Used for | Label |
    |---|---|---|
    | `max_velocity` of each joint | the top speed; `speed` in a skill is a fraction of it | `assumed`, a cautious cap, not a motor rating |
    | pose `pick_ready` | where `pick` starts: hands high and clear of the benches | `assumed`, from a search in the sim model |
    | `hardware_facts.tool_frame` | the tool point of each arm | link `sourced`, position `assumed` |
    | `hardware_facts.sim_motion` | when a move counts as arrived | `assumed` |
    | gripper opening and head position names | `grip` and `moveh` | partly `assumed` (see `docs/motion_skills.md`) |

    Object sizes and grasp numbers are a separate data file, `aiworker_robot/configs/grasp.json`. It uses the same `source` and `ref` labels.

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    How the skills get the facts:

    ```python linenums="77" title="aiworker_robot/aiworker_robot/profile.py, lines 77-88 (checked_tree, load)"
    --8<-- "aiworker_robot/profile.py:77:88"
    ```

=== "Config"

    Read, not run.

    ```json linenums="1" title="aiworker_robot/aiworker_robot/configs/grasp.json, lines 1-7 (grasp numbers)"
    --8<-- "aiworker_robot/configs/grasp.json:1:7"
    ```

## The assumed values you should know

=== "Idea"

    | Fact | Value | Why it is only `assumed` |
    |---|---|---|
    | policy action dim | **17** (2 x 7 arm + 2 grippers + 1 lift, no head) | the real policy layout is not confirmed |
    | command dim | **19** (`sourced`) | the MJCF has 19 position actuators, head included |
    | home pose | zero for every joint | the MJCF has no keyframe |
    | camera poses, 60 degree field of view | set in `scene_loader.py` | not the real ZED Mini / D405 calibration |
    | real camera topics, `fps`, resolution | `null` | not in the repo's documents |

    So a policy would see 17 numbers and the sim takes 19. The profile keeps both (`contract.policy_action_dim` 17, `contract.command_dim` 19). Nothing in the repo says how a policy treats the 2 head joints.

    Real output of the loader on 2026-12-03 (`python -c` with `aiworker_robot.profile`):

    ```
    profile.value(p, 'arms.joints_per_arm')  -> 7
    profile.value(p, 'action.dim')           -> 17
    profile.has(p, 'base_motion')            -> False   (base.type is none: no wheels in the model)
    ```

    And the `robot_body` check of the same file: `python -m robot_body.profile check profile/ffw_bg2.yaml` printed `ok aiworker: 19 joints`.

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    The facts every profile must state:

    ```python linenums="15" title="aiworker_robot/aiworker_robot/profile.py, lines 15-19 (REQUIRED)"
    --8<-- "aiworker_robot/profile.py:15:19"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="552" title="aiworker_robot/profile/ffw_bg2.yaml, lines 552-560 (command_dim, policy_action_dim)"
    --8<-- "profile/ffw_bg2.yaml:552:560"
    ```

## More than one version: `extends`

=== "Idea"

    A variant is a new file that starts with `extends: ffw_bg2.yaml` and lists only the facts that differ; a fact replaces the parent's fact whole, groups merge by key (`docs/profiles.md`). robot_body's `load_profile` follows the chain (the note below shows the older in-repo loader, which refused a cycle).

    The key is `extends`, not `base`, because `base` is the robot's mobile base.

    Today there are two profile files, `profile/ffw_bg2.yaml` and `profile/ffw_sg2.yaml` (the default robot); both say `extends: null`. In `sim/models.yaml`, `ffw_bg2` and `ffw_sg2` are `available` and `ffw_sh5` is a skeleton.

    ??? note "Details: the loader at the older commit 692cfbd"
        ```python
        base_name = data.pop('extends', None)  # `extends` = parent profile (`base` is the robot's base)
        if base_name is None:
            return data
        return merge(_resolve(base_name, directory, chain + (name,)), data)
        ```

        Code: [aiworker_robot/profile.py:L38-L56](https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/aiworker_robot/profile.py#L38-L56)

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    Loading goes through robot_body:

    ```python linenums="39" title="aiworker_robot/aiworker_robot/profile.py, lines 39-52 (load_body)"
    --8<-- "aiworker_robot/profile.py:39:52"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="10" title="aiworker_robot/profile/ffw_sg2.yaml, lines 10-11 (name, extends)"
    --8<-- "profile/ffw_sg2.yaml:10:11"
    ```

## Two schemas in one file

=== "Idea"

    `profile/ffw_bg2.yaml` is both `robot_body`'s `RobotProfile` (top keys `name, joints, poses, cameras, contract, ports, capabilities`) and the older fact tree under `hardware_facts:`, which `aiworker_robot/profile.py` reads. Some facts are written twice; `tests/test_profile_body.py` fails when the two drift. The port slot is 1: real API 21020, sim API 21021 (mujoco), 21022 the Isaac sim API, scene 22021 (mujoco) / 22022 (issac).

    <!-- no-diagram: the table and steps are the picture -->

=== "Real code"

    ```python linenums="72" title="aiworker_robot/aiworker_robot/profile.py, lines 72-83 (tree_of, checked_tree)"
    --8<-- "aiworker_robot/profile.py:72:83"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="561" title="aiworker_robot/profile/ffw_bg2.yaml, lines 561-575 (ports, hardware_facts)"
    --8<-- "profile/ffw_bg2.yaml:561:575"
    ```

## Sources and status

<!-- no-code: sources list -->

`aiworker_robot`: `aiworker_robot/profile.py`, `profile/ffw_bg2.yaml`, `profile/ffw_sg2.yaml`, `sim/models.yaml`, `docs/profiles.md`, `aiworker_robot/configs/grasp.json`.
**Not run:** the loader and the `robot_body` check (their quoted output is from 2026-12-03).
