# Profiles

A profile is where facts about the robot live: `profile/<name>.yaml`, read by `aiworker_robot/profile.py`. Code never names a robot (`docs/profiles.md`). Why: the core framework must work for any robot, so a missing fact switches a feature off instead of being guessed.

## Every value says where it came from

A value is a fact `{value, source, ref}`:

- `source: sourced`: the value comes from `ref` (a URL, or a file and line).
- `source: assumed`: our guess, or unknown; `ref` says why.
- `value: null`: unknown. A feature that needs it stays off. A bare value with no wrapper is a schema error.

Real count in `profile/ffw_bg2.yaml` (`grep -c`, 2026-12-03): 78 `sourced` lines, 78 `assumed` lines, 18 `value: null` lines.

Example of each, from the file:

```yaml
- name: lift_joint
  lower:
    value: -0.5
    source: sourced
    ref: sim/third_party/robotis_mujoco_menagerie/robotis_ffw/ffw_bg2.xml:41
  home:
    value: 0.0
    source: assumed
    ref: no keyframe in the MJCF; zero is inside every limit, our neutral guess
```

Code: [profile/ffw_bg2.yaml:L8-L26](https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/profile/ffw_bg2.yaml#L8-L26) (the file on GitHub is older than the one described here)

## What the motion skills read

These were added with the motion skills (not yet on GitHub):

| Fact | Used for | Label |
|---|---|---|
| `max_velocity` of each joint | the top speed; `speed` in a skill is a fraction of it | `assumed`, a cautious cap, not a motor rating |
| pose `pick_ready` | where `pick` starts: hands high and clear of the benches | `assumed`, from a search in the sim model |
| `hardware_facts.tool_frame` | the tool point of each arm | link `sourced`, position `assumed` |
| `hardware_facts.sim_motion` | when a move counts as arrived | `assumed` |
| gripper opening and head position names | `grip` and `moveh` | partly `assumed` (see `docs/motion_skills.md`) |

Object sizes and grasp numbers are a separate data file, `aiworker_robot/configs/grasp.json`. It uses the same `source` and `ref` labels.

## The assumed values you should know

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

## More than one version: `extends`

A variant is a new file that starts with `extends: ffw_bg2` and lists only the facts that differ; a fact replaces the parent's fact whole, groups merge by key (`docs/profiles.md`). The loader follows the chain and refuses a cycle:

```python
base_name = data.pop('extends', None)  # `extends` = parent profile (`base` is the robot's base)
if base_name is None:
    return data
return merge(_resolve(base_name, directory, chain + (name,)), data)
```

Code: [aiworker_robot/profile.py:L38-L56](https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/aiworker_robot/profile.py#L38-L56)

The key is `extends`, not `base`, because `base` is the robot's mobile base. Today there is **one** profile file, `profile/ffw_bg2.yaml`. `sim/models.yaml` has skeleton entries for `ffw_sg2` and `ffw_sh5` only: the model exists, no scene or profile was built for them.

## Two schemas in one file

`profile/ffw_bg2.yaml` is both `robot_body`'s `RobotProfile` (top keys `name, joints, poses, cameras, contract, ports, capabilities`) and the older fact tree under `hardware_facts:`, which `aiworker_robot/profile.py` reads. Some facts are written twice; `tests/test_profile_body.py` fails when the two drift. The port slot is 1: real API 8210, sim API 8211 (mujoco), 8212 reserved for issac, scene 9011 / 9012.
