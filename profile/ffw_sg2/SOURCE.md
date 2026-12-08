# FFW-SG2 model files: where they come from

- `ffw_sg2_follower.urdf`: the robot's own description, ROBOTIS `ai_worker` package `ffw_description`, file
  `urdf/ffw_sg2_rev1_follower/ffw_sg2_follower.urdf` (xacro output), copied unchanged from the robot's install on
  2026-12-08. The `package://` mesh files are NOT copied: only the joint tree, limits and origins are used.
- `ffw_sg2_follower_initial_positions.yaml`: the startup ("home") pose of the follower, all joints 0, from the same
  install (`ffw_bringup` config of the SG2 rev1 follower). Copied unchanged.
- License: Apache-2.0, ROBOTIS-GIT/ai_worker (https://github.com/ROBOTIS-GIT/ai_worker).
- Used by `aiworker_robot/urdf_kinematics.py` (forward kinematics and a kinematics-only MJCF for robot_body's `Chain`)
  and checked against `profile/ffw_sg2.yaml` by `tests/test_sg2_profile.py`.
