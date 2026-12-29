# Robot profiles

A profile is the only place robot facts live: ONE file per robot, `profile/<name>.yaml`, in robot_body's `RobotProfile` format
(docs/profile.md there). It is read by ONE reader, robot_body's `load_profile`, for the sim and for the real service;
`aiworker_robot/profile.py` only gives its `hardware_facts` as a plain tree and reads facts by dotted path. Code never names a robot.

## Facts

Every value is a fact `{value, source, ref}`:

- `source: sourced` means the value comes from `ref` (a URL or document).
- `source: assumed` means our guess or unknown; `ref` says why.
- `value: null` means unknown. Features that need it stay off. Never invent a value.

Groups (`arms`, `cameras`, ...) are plain mappings of facts. A bare value (no wrapper) is a schema error (robot_body's rule).
The facts the skills need are listed in `REQUIRED` in `profile.py`; `base.type` is `none` or `swerve`.

## Use

```python
from aiworker_robot import profile
p = profile.load('ffw_bg2')            # the hardware_facts tree; raises ProfileError with every problem
profile.value(p, 'arms.joints_per_arm')  # 7; None when missing or null
profile.has(p, 'base_motion')          # False: a skill needing a missing capability is off
body = profile.load_body('ffw_sg2')    # the whole robot_body RobotProfile: joints, poses, tool, hardware_facts
body.tool['tool_link'].value           # {'left': 'end_effector_l_link', 'right': ...}
```

Capabilities: `arms_bimanual, lift, gripper_parallel, head_camera, wrist_cameras, base_motion`.
`base_motion` with `base.type: none` is rejected.

## Add a variant

1. Create `profile/<new_name>.yaml` with `extends: ffw_bg2.yaml` (a path next to the file; robot_body's rule) on the first line.
2. Write only what differs (a fact replaces the parent's fact whole; groups merge by key; `joints` merge by name). The facts the
   skills read go under `hardware_facts:`. Example: a variant with a swerve base sets `hardware_facts.base.type`, `variant`, and a
   `capabilities` list that adds `base_motion`.
3. Set `sim.model` to a name in `sim/models.yaml`.
4. Run `make test`. Fill `null` values only from a real source, then change `source` to `sourced`.

Note: the inheritance key is `extends`, not `base`, because `base` is the robot's mobile base.

## One format: robot_body's RobotProfile

`profile/ffw_bg2.yaml` and `profile/ffw_sg2.yaml` are robot_body `RobotProfile` files (the shared base repo; docs/profile.md there). Check one:
`PYTHONPATH=<robot_body checkout> python -m robot_body.profile check profile/ffw_bg2.yaml` (19 joints).

- Top-level keys `name, joints, poses, cameras, contract, ports, capabilities, tool, hardware_facts` are all robot_body's (the last two
  are its optional fields: `tool` = `{base_frame, tool_link, ...}` facts, `hardware_facts` = a tree of facts). There is no second dialect
  and no second reader: `aiworker_robot/profile.py`, `real/profile.py` (`load_real_profile`), `skills/_robot_data.py` and
  `real/sg2_kinematics.py` all go through `profile.load_body`, which calls robot_body's `load_profile` once.
  `tests/test_one_profile.py` pins this.
- The BG2 has no `tool` block: no model of it names a tool link (its tool points are declared in `variants/ffw_bg2.yaml`).
- 19 joints in MJCF actuator order: lift (m, -0.5..0), 2 head, 2 x (7 arm + 1 gripper, rad, gripper 0..1.1). Limits and gains are
  `sourced` with file:line in the MJCF; `tests/test_profile_body.py` re-reads the MJCF and fails when they differ.
- Home is `assumed` zero: the MJCF has no keyframe. The `ready` pose is the one `scene_loader.py` applies at load (READY_POSE).
- `action.dim` (old tree) stays 17 and `assumed`: the policy layout (2 x 7 + 2 grippers + 1 lift, no head) is unconfirmed.
  The sim command has one target per joint, so `contract.command_dim` is 19 (`sourced`); `contract.policy_action_dim` keeps the 17.
- Some facts stand twice inside the file (policy dim 17, lift range, joint counts): `tests/test_profile_body.py` `TwoSectionsAgree` fails when they drift.
  To unify later: give the schema the fields it lacks (payload, gripper model, camera model), then read the old keys from it and drop them from `hardware_facts`.
- Ports: `ports.slot: 1` gives real API 21020, sim API 21021 (mujoco) / 21022 (issac) for both distros, scene 22021/22022, ROS domain 51/52, proof 24020/24021 and 61/62 (robot_body registry);
  the test compares them with `sim/docker/ros/*.env` and `reserved.txt`. The HTTP door of the scene server: docs/http_door.md.

## robot.yaml
What the robot service may command (tool frames, grippers, cameras, tolerances, timeouts) is `robot.yaml` with
`variants/<name>.yaml` (robot_body docs/contract.md). The JOINTS are not repeated there: `capabilities.joints.profile: profile/ffw_bg2.yaml`
makes robot_body fill them (limits, home, max_velocity, 19 joints with the two finger joints) from the profile; a variant names its own
(`profile: ../profile/ffw_sg2.yaml`, relative to the variant file) and stays an overlay (extends, status, capabilities). Only the named
`poses` of `robot.yaml` still stand twice (robot_body fills only joints from a profile, and the MuJoCo driver reads `declaration.poses`);
`tests/test_declaration.py` fails when they drift from the profile. `default_variant` is still `ffw_bg2`.


## ffw_sg2: the real robot (ROS 2) as data
`profile/ffw_sg2.yaml` is the FFW-SG2, the same one format as ffw_bg2 (robot_body schema with `tool` and `hardware_facts`), 19 joints in the
ffw_bg2 order. It is standalone (no `extends`): inheriting BG2 facts would inherit BG2 guesses.

- Limits are `sourced` from the robot's own URDF, copied to `profile/ffw_sg2/` (`SOURCE.md` there: ROBOTIS ai_worker, Apache-2.0;
  the ref of each limit is `file:line`). Wrist joint7 differs from BG2 (left -1.5804..1.8201, right -1.8201..1.5804).
- `home` is 0 (the robot's startup pose, `sourced`). `max_velocity` (0.3 rad/s, lift 0.05 m/s) and `max_step` (0.1 rad, lift 0.02 m)
  are `assumed` caps, far below the URDF speed (4.8 rad/s); the real service takes its default speed and step clip from them.
- Finger angles (`hardware_facts.grippers.joint_at_open_rad` 0.0, `joint_at_closed_rad` 1.1) are the URDF limits of `gripper_*_joint1`,
  `assumed`, ref "URDF limit; not measured on the robot" (which end is open is the BG2's convention).
- Poses (`assumed`, ref "found by kinematics on the URDF; not measured on the robot"): `ready` is all zero (the startup pose);
  `pick_ready` and `work_ready` were found by a least-squares search on `urdf_kinematics.UrdfModel.forward`, both arms elbow bent
  (joint4 about -2.1 / -1.8 rad), both tool points in front of the base at table height with the lift at home, the right arm the mirror of
  the left, 0.3 rad or more from every joint limit, Jacobian (6x7) smallest singular value 0.178 (`pick_ready`) and 0.150
  (`work_ready`), condition number 11.1 and 12.9. A skill that needs a missing fact refuses. `allow_assumed_limits` stays false.
  `tests/test_one_profile.py` recomputes the tool points and the singular values from the URDF; `docs/explain/tools/find_sg2_poses.py`
  repeats the search (fixed seed, same numbers).
- `contract.controllers` lists the four joint_trajectory_controllers and their joints; commands go to
  `/<controller>/follow_joint_trajectory`, the state is `/joint_states` (100 Hz). The swerve base is not in the 19 joints.
- `variants/ffw_sg2.yaml` points at this profile for the joints, carries the tool point (URDF `end_effector_*` frame) and no cameras. It stays a `skeleton`:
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
