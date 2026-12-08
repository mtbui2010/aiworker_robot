# The real robot motion service (`aiworker_robot/real/`)

The skills reach a robot only through `skills/_motion_client.py` (HTTP, `AIWORKER_SCENE_URL`). This package is a second
server for that same protocol, backed by ROS 2 and the robot's own `joint_trajectory_controller`s, with a safety layer in
front. The skills run unchanged. Scope: arms (`movej`, `movel`, `movet`), lift, head, grippers. Not the swerve base, not
`find`/`pick`/`place` (no cameras here).

**Status: written and tested against a `FakeLink` only.** No test, and nothing in this package, has ever sent a command to
a real robot. `Ros2Link` is not exercised by any test (rclpy is not installed in the test python); only its goal builder
is. Treat the first run on the robot as an untested bring-up (read-only first).

## Run

```
python -m aiworker_robot.real --host 127.0.0.1 --port 9010 [--profile ffw_sg2] [--link ros2|fake]
```

- `--link ros2` (default) opens rclpy: `/joint_states` and one `FollowJointTrajectory` action client per controller
  (`/<controller>/follow_joint_trajectory`). The ROS environment (RMW, domain id, Zenoh router) is the process
  environment's: nothing is set here.
- `--link fake` serves a robot in memory (every goal arrives at once): for the skills and the dashboard with no robot.
- Loopback only: a non-loopback `--host` stops the start. A page of another web site is refused (Host and Origin).
- Limits come from `profile/<name>.yaml` (robot_body's profile loader: `lower`, `upper`, `max_velocity`); the gripper map
  from its `hardware_facts` (the numbers the skills use); controllers from `aiworker_robot/real/controllers.yaml`
  (sourced from the robot's controller yaml). A joint with no limits, or a missing profile, stops the start.
- `--kinematics module:factory` (optional) gives a robot_body `ArmKinematics` built from the `RealProfile`. Without it
  `GET /tool_pose` answers 501 and `joints/move_linear` is `unsupported`, so `movel`/`movet` fail with that said.
- Safety numbers (defaults, all changeable): `--step-limit-rad 0.1`, `--step-limit-m 0.02`, `--max-speed-rad-s 0.3`,
  `--max-speed-m-s 0.03` (assumed), `--stale-s 1.0`. `--latch-dir` holds the saved e-stop latch (default `sim/out`).

## The safety layer

| Rule | Behaviour |
|---|---|
| Starts disarmed | every move is refused (`rejected`, "disarmed") until `robot_arm` / `POST /arm` |
| Arm | refused while e-stopped, link down or the joint state stale |
| Step clip | per command, from the MEASURED position: 0.1 rad per joint, 0.02 m lift. The whole joint vector is scaled so its direction is kept. The clipped step is sent and the result is `aborted` / `software` with "step limited ..." (never a false success): repeat the command to go on. The gripper has no step clip (full travel 1.1 rad), only the speed limit |
| Speed | duration = largest `|delta| / (max speed x speed_scale)`, at least 0.5 s; the lift has its own m/s cap; the profile's `max_velocity` wins when slower |
| Limits | profile limits; a target past one is `rejected` / `unreachable`, nothing sent |
| Watchdog | a thread and every running move: joint state older than `stale_s`, a non-finite reading, or the controllers' action servers gone -> disarm + cancel. Nothing re-arms by itself |
| Stop | `POST /stop`, `POST /cancel`, `robot_stop`: cancel the running goals; the controllers hold. Works armed or not; stays armed |
| Disarm | cancels the running goals and refuses moves |
| E-stop | `POST /estop` (software; never a replacement for the hard button): disarm, cancel, latch, saved in a file so a restart is still stopped. Only `POST /estop/clear` releases it, and it does not arm |
| Busy | a second command for a controller that still moves answers `busy` |
| Timeout | a move that outlives 2 x its planned time + 5 s is cancelled (`timeout`) |

A result is judged on the MEASURED joints (within 0.02 rad / 0.005 m after a settle wait), not on the controller's word:
the `joint_trajectory_controller` of this robot has no goal tolerance set, so "succeeded" only means the time ran out.
A gripper close that stops short after moving at least 1 mm is `succeeded` with `blocked` true (the sim's rule; there is
no force sensor, check what is held with `grasp_succeed`).

## Routes

Same as the sim's scene server: `GET /state`, `/health`, `/capabilities`, `/tool_pose?arm=`, `POST /command`, `/cancel`,
`/estop`, `/estop/clear`. `GET /state` answers 503 while the joint state is stale. Added:

| Route | Answer |
|---|---|
| `GET /safety` | `{armed, estopped, stale, link: ok|down, step_limit_rad, step_limit_m, max_speed_rad_s, max_speed_m_s, stale_after_s, state_age_s, message}` |
| `POST /arm`, `/disarm`, `/stop` | `{success, message}`; `/arm` needs `Content-Type: application/json` |

Skills (`skills/robot_safety.py`, always return `{isdone, msg}`): `robot_arm`, `robot_disarm`, `robot_stop`,
`robot_safety` (read only). On the sim's scene server those routes do not exist and the skills fail with a 404 note.

**They are listed only in real mode: `AIWORKER_REAL=1`** (set by the run wiring of the real robot). Without it the
sim's skill table and manifest are exactly what they were (tests pin their exact set). The table is
`configs/skills_config.py` (`REAL_SKILL_CONFIGS` in `configs/real_pack.py` is added when the switch is on), the
declaration is `configs/manifest_real.yaml`, merged into `manifest.yaml` by the adapter. `robot_agent`'s
`check_manifest` reads the literal `SKILL_CONFIGS` and `manifest.yaml` only, so it does not see the real part; the real
part is tested by `tests/test_real_skills.py`.

## What is not verified

- Anything on a robot: the action names, the joint names in `/joint_states`, QoS, how the controller reacts to a cancel
  (the hold after a cancel is the controller's own behaviour, assumed), the speed of a real move.
- `Ros2Link` against rclpy (only its goal builder is tested).
- The SG2 kinematic model (another stream): the tests use a toy model.
- The remote E-STOP is broken at the time of writing and the robot has torque off: do not command it.
