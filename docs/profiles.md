# Robot profiles

A profile is the only place robot facts live: `profile/<name>.yaml`, read by
`aiworker_robot/profile.py`. Code never names a robot.

## Facts

Every value is a fact `{value, source, ref}`:

- `source: sourced` means the value comes from `ref` (a URL or document).
- `source: assumed` means our guess or unknown; `ref` says why.
- `value: null` means unknown. Features that need it stay off. Never invent a value.

Groups (`arms`, `cameras`, ...) are plain mappings of facts. A bare value (no wrapper) is a schema error.
Required facts are listed in `REQUIRED` in `profile.py`; `base.type` is `none` or `swerve`.

## Use

```python
from aiworker_robot import profile
p = profile.load('ffw_bg2')            # merged and checked; raises ProfileError with every problem
profile.value(p, 'arms.joints_per_arm')  # 7; None when missing or null
profile.has(p, 'base_motion')          # False: a skill needing a missing capability is off
```

Capabilities: `arms_bimanual, lift, gripper_parallel, head_camera, wrist_cameras, base_motion`.
`base_motion` with `base.type: none` is rejected.

## Add a variant

1. Create `profile/<new_name>.yaml` with `extends: ffw_bg2` (or another profile) on the first line.
2. Write only the facts that differ (a fact replaces the parent's fact whole; groups merge by key).
   Example: a variant with a swerve base sets `base.type`, `variant`, and a `capabilities` list that adds `base_motion`.
3. Set `sim.model` to a name in `sim/models.yaml`.
4. Run `make test`. Fill `null` values only from a real source, then change `source` to `sourced`.

Note: the inheritance key is `extends`, not `base`, because `base` is the robot's mobile base.

## robot_body schema in the same file

`profile/ffw_bg2.yaml` also follows robot_body's `RobotProfile` (the shared base repo; docs/profile.md there). Check it:
`PYTHONPATH=<robot_body checkout> python -m robot_body.profile check profile/ffw_bg2.yaml` (19 joints).

- Top-level keys `name, joints, poses, cameras, contract, ports, capabilities` are robot_body's. The older fact tree sits under
  `hardware_facts:`; `aiworker_robot/profile.py` reads only that key, so `profile.load('ffw_bg2')` and its tests are unchanged.
- 19 joints in MJCF actuator order: lift (m, -0.5..0), 2 head, 2 x (7 arm + 1 gripper, rad, gripper 0..1.1). Limits and gains are
  `sourced` with file:line in the MJCF; `tests/test_profile_body.py` re-reads the MJCF and fails when they differ.
- Home is `assumed` zero: the MJCF has no keyframe. The `ready` pose is the one `scene_loader.py` applies at load (READY_POSE).
- `action.dim` (old tree) stays 17 and `assumed`: the policy layout (2 x 7 + 2 grippers + 1 lift, no head) is unconfirmed.
  The sim command has one target per joint, so `contract.command_dim` is 19 (`sourced`); `contract.policy_action_dim` keeps the 17.
- Two sections, one file, some facts twice (policy dim 17, lift range, joint counts): `tests/test_profile_body.py` `TwoSectionsAgree` fails when they drift.
  Why one file: `profile/ffw_bg2.yaml` must be the robot_body profile (its checker, the ports check) and `profile.load('ffw_bg2')` reads the old tree.
  To unify later: give robot_body's profile the fields it lacks (payload, gripper model, camera model), then read the old keys from it and drop `hardware_facts`.
- Ports: `ports.slot: 1` gives real API 8210, sim API 8211 (mujoco) / 8212 (issac) for both distros, scene 9011/9012, ROS domain 51/52, proof 8111/8112 and 61/62 (robot_body registry);
  the test compares them with `sim/docker/ros/*.env` and `reserved.txt`. The HTTP door of the scene server: docs/http_door.md.

## robot.yaml
What the robot service may command (joints, limits, tool frames, grippers, cameras, tolerances, timeouts) is `robot.yaml`
with `variants/<name>.yaml` (robot_body docs/contract.md). `tests/test_declaration.py` fails when it drifts from the profile.


## ffw_sg2: the real robot (ROS 2) as data
`profile/ffw_sg2.yaml` is the FFW-SG2, same two-part layout as ffw_bg2 (robot_body schema + `hardware_facts`), 19 joints in the
ffw_bg2 order. It is standalone (no `extends`): inheriting BG2 facts would inherit BG2 guesses.

- Limits are `sourced` from the robot's own URDF, copied to `profile/ffw_sg2/` (`SOURCE.md` there: ROBOTIS ai_worker, Apache-2.0;
  the ref of each limit is `file:line`). Wrist joint7 differs from BG2 (left -1.5804..1.8201, right -1.8201..1.5804).
- `home` is 0 (the robot's startup pose, `sourced`). `max_velocity` (0.3 rad/s, lift 0.05 m/s) and `max_step` (0.1 rad, lift 0.02 m)
  are `assumed` caps, far below the URDF speed (4.8 rad/s); the real service takes its default speed and step clip from them.
- NOT known, therefore not invented: the gripper open/close angles (`grippers.joint_at_open_rad` / `_closed_rad` are null) and a
  `pick_ready` pose (absent). `poses.ready` is all zero and `assumed` (`hardware_facts.poses`). A skill that needs a missing fact refuses.
- `contract.controllers` lists the four joint_trajectory_controllers and their joints; commands go to
  `/<controller>/follow_joint_trajectory`, the state is `/joint_states` (100 Hz). The swerve base is not in the 19 joints.
- `variants/ffw_sg2.yaml` carries the SG2 joints, the tool point (URDF `end_effector_*` frame) and no cameras. It stays a `skeleton`:
  the sim refuses it. A variant file may only hold `extends`, `status`, `capabilities`, so the family `poses` (`ready`, `pick_ready`)
  stay ffw_bg2's in the declaration: do not use the declared poses on the SG2, use the profile's.

### Choose the profile
`skills/_robot_data.py` reads `AIWORKER_PROFILE` (a file stem of `profile/`); unset or empty means `ffw_bg2`, so the sim is unchanged.
`AIWORKER_PROFILE=ffw_sg2` gives the SG2 limits and poses; an unknown name makes the skill answer with a `SkillError`, never a crash.

### Kinematics (tool_pose, movel, movet)
robot_body's `Chain` needs a MuJoCo model; the SG2 has none in the repo, so `aiworker_robot/urdf_kinematics.py` builds a
kinematics-only one from the URDF (bodies and joints, no meshes) and has its own forward kinematics (standard library):

```python
from aiworker_robot.urdf_kinematics import UrdfModel
urdf = UrdfModel.from_file('profile/ffw_sg2/ffw_sg2_follower.urdf')
urdf.forward('end_effector_l_link', {'lift_joint': -0.1})          # (position, quaternion x y z w) in base_link
chain = urdf.chain('end_effector_l_link', ['arm_l_joint%d' % i for i in range(1, 8)])  # robot_body Chain (needs mujoco)
```
Poses are in `base_link` (the lift moves the arms, so pass `lift_joint` in the joint values). The tool frame is the URDF
`end_effector_*` link; `variants/ffw_sg2.yaml` declares the same point on `arm_*_link7` (0, 0, -0.215). Collisions are not checked.
`tests/test_urdf_kinematics.py` compares the forward kinematics with hand-added URDF origins, and with `Chain` when mujoco and
robot_body are importable (python of env `sim`). Not verified: the pose against the real robot's TF.
