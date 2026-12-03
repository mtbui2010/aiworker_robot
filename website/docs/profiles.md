# Profiles

A profile is the only place where facts about the robot live: `profile/<name>.yaml`, read by `aiworker_robot/profile.py`. Code never names a robot (`docs/profiles.md:1-2`). Why: the core framework must work for any robot, so a missing fact switches a feature off instead of being guessed.

## Every value says where it came from

A value is a fact `{value, source, ref}` (`docs/profiles.md:8-13`):

- `source: sourced`: the value comes from `ref` (a URL, or a file and line).
- `source: assumed`: our guess, or unknown; `ref` says why.
- `value: null`: unknown. A feature that needs it stays off. A bare value with no wrapper is a schema error.

Real count in `profile/ffw_bg2.yaml` (`grep -c`, 2026-12-03): 77 `sourced` lines, 43 `assumed` lines, 18 `value: null` lines.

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

Code: [profile/ffw_bg2.yaml:L8-L26](https://github.com/mtbui2010/aiworker_robot/blob/main/profile/ffw_bg2.yaml#L8-L26)

## The assumed values you should know

| Fact | Value | Why it is only `assumed` | Where |
|---|---|---|---|
| policy action dim | **17** (2 x 7 arm + 2 grippers + 1 lift, no head) | the real policy layout is not confirmed | `profile/ffw_bg2.yaml:543-547` |
| command dim | **19** (`sourced`) | the MJCF has 19 position actuators, head included | `profile/ffw_bg2.yaml:418-421` |
| home pose | zero for every joint | the MJCF has no keyframe | `docs/profiles.md:48` |
| camera poses, 60 degree field of view | set in `scene_loader.py` | not the real ZED Mini / D405 calibration | `docs/scenes.md:27` |
| camera ROS topics, `fps`, resolution | `null` | not in the repo's documents | `profile/ffw_bg2.yaml:502-515`, `:582-585` |

So the policy sees 17 numbers and the sim takes 19. The profile keeps both (`contract.policy_action_dim` 17, `contract.command_dim` 19) and says which one is `assumed` (`docs/profiles.md:49-50`). Contradiction, not decided here: nothing in the repo says how the 2 head joints are treated by a policy.

Real output of the loader on 2026-12-03 (`python -c` with `aiworker_robot.profile`):

```
profile.value(p, 'arms.joints_per_arm')  -> 7
profile.value(p, 'action.dim')           -> 17
profile.has(p, 'base_motion')            -> False   (base.type is none: no wheels in the model)
```

And the `robot_body` check of the same file: `python -m robot_body.profile check profile/ffw_bg2.yaml` printed `ok aiworker: 19 joints`.

## More than one version: `extends`

A variant is a new file that starts with `extends: ffw_bg2` and lists only the facts that differ; a fact replaces the parent's fact whole, groups merge by key (`docs/profiles.md:31-34`). The loader follows the chain and refuses a cycle:

```python
base_name = data.pop('extends', None)  # `extends` = parent profile (`base` is the robot's base)
if base_name is None:
    return data
return merge(_resolve(base_name, directory, chain + (name,)), data)
```

Code: [aiworker_robot/profile.py:L38-L56](https://github.com/mtbui2010/aiworker_robot/blob/main/aiworker_robot/profile.py#L38-L56)

The key is `extends`, not `base`, because `base` is the robot's mobile base (`docs/profiles.md:36`). Today there is **one** profile file, `profile/ffw_bg2.yaml`. `sim/models.yaml` has skeleton entries for `ffw_sg2` and `ffw_sh5` only: the model exists, no scene or profile was built for them (`sim/models.yaml:16-22`).

## Two schemas in one file

`profile/ffw_bg2.yaml` is both `robot_body`'s `RobotProfile` (top keys `name, joints, poses, cameras, contract, ports, capabilities`) and the older fact tree under `hardware_facts:`, which `aiworker_robot/profile.py` reads (`docs/profiles.md:44-47`). Some facts are written twice; `tests/test_profile_body.py` fails when the two drift (`docs/profiles.md:51`). The port slot is 1 (`profile/ffw_bg2.yaml:427-431`): real API 8210, sim API 8211 / 8212, scene 9011 / 9012.
