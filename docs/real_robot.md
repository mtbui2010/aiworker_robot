# The real robot (ROBOTIS AI Worker FFW-SG2)

`make run|status|logs` WITHOUT `SIM` start, show and read the logs of the software that talks to the real robot from this PC:
the robot_agent API with the real motion service (`aiworker_robot/real/`, ROS 2, with a safety layer) inside it
(`AIWORKER_MOTION=http`: the service as a server of its own, as before).
Status of this page: written from the ROBOTIS documentation, from the commands saved for the lab robot and from tests on a
`FakeLink` (a robot in memory); **nothing here has been run against the robot** (see "What is NOT verified").

!!! danger "Safety first"
    - Starting `make run` never moves the robot: the motion service starts **DISARMED** and refuses every move until a person
      presses **Arm** (`robot_arm::`). Bringing the robot up with `run_robot` (on the robot) is another matter: ROBOTIS says
      "Starting robot bringup will cause the robot to move" (Bringup Guide).
    - The robot's physical remote E-STOP was reported broken and its torque was OFF when this was written. Do not arm until a working
      way to cut power is within reach.
    - **One controller at a time**: Physical AI Manager (the ROBOTIS recorder UI) and this repo's dashboard must never both drive the
      robot. There is no code that arbitrates it: it is a rule for the people. The dashboard shows it in the name of the `Ready` group (the Safety buttons are its first four).

## What runs where

```
PC 192.168.6.10/24 ---- LAN cable ---- robot 192.168.6.2 (ai_worker container, Zenoh router tcp/192.168.6.2:7447)
 container aiworker_jazzy (host network)
   python -m aiworker_robot.serve 8210             robot_agent API, AIWORKER_PROFILE=ffw_sg2, AIWORKER_REAL_ROBOT=1,
                                                   AIWORKER_MOTION=inproc: the motion service and its safety layer
                                                   (ROS 2 to the robot, DISARMED at start) run IN this process, no port 9010
```

### `AIWORKER_MOTION=inproc|http`

- **inproc** (default on the real robot): the skills call `aiworker_robot/real/` directly (robot_body's `InProcessClient`): same routes,
  same answers, same safety layer, no HTTP hop. `run_real.sh` passes the service's command line in `AIWORKER_MOTION_ARGS`.
  The e-stop latch is the same file as in http mode. On SIGTERM the API disarms first (goals cancelled), then stops.
  `make status` reads `GET /motion/safety` of the API; there is one log (`real_api_8210.log`).
- **http**: two servers as before: `python -m aiworker_robot.real` on 127.0.0.1:9010 and the API with `AIWORKER_SCENE_URL=http://127.0.0.1:9010`
  (`make run AIWORKER_MOTION=http`, or `AIWORKER_MOTION=http` in `env.local.mk` to keep it). The default in the sim and everywhere without `AIWORKER_REAL_ROBOT=1`.
- One python must import both the API's and the service's modules (with `mujoco` when the service's python has it, for straight lines).
  If none does, `make run` says so and uses http; with `AIWORKER_MOTION=inproc` given it stops instead.
- inproc refuses to start while something listens on 9010: two motion services could both be armed.
- **What needs http:** a SEPARATE process cannot reach an in-process service: `tools/run_vla_bin.py`, `curl` to 9010, the Nav2 bridge
  (not started on the real robot).

The skills reach the robot through `node.agents['safe_motion']` (robot_body's `MotionAgent`; `skills/_motion_client.motion(node)`;
without a node a client of the process). `find` and `look` inside `pick`/`place` use a client of the process: the same service.
The real service speaks the same protocol as the sim's scene server, backed by the robot's own `joint_trajectory_controller`s.
Scope: read state; arms (`movej`, `movel`, `movet`), lift, head. Not the swerve base, not `find`/`pick`/`place` (no cameras here).
The grippers are driven with the profile's finger angles, which are the URDF limits and `assumed` (not measured on the robot, see "Profile").

## The one environment switch: `AIWORKER_REAL_ROBOT=1`

`sim/scripts/run_real.sh` sets it for the API. With it (`1`, `true` or `yes`):

- the safety skills `robot_disarm`, `robot_stop`, `robot_safety` are listed (`configs/skills_config.py`, `REAL_SKILL_CONFIGS` in
  `configs/real_pack.py`) and declared (`configs/manifest_real.yaml`, merged into `manifest.yaml` by the adapter); `robot_arm` is only
  listed in the registry table (`OPERATOR_SKILL_CONFIGS`) for the Arm button, and is in NO manifest (see "Arm, Disarm, Stop");
- the dashboard reads `configs/common/buttons.json` / `button_groups.json` ([api.md](api.md) "The config folder").

Without it the sim's skill table, manifest and buttons are exactly what they were (five existing test modules pin the skill set).
`AIWORKER_PROFILE=ffw_sg2` (selects the robot's facts in `skills/_robot_data.py`; since job D1 `ffw_sg2` is also the default when it is not set, and the BG2 sim gets `AIWORKER_PROFILE=ffw_bg2` from `run_scene.sh`) is a separate variable and never means "real robot".
The SG2 is the default robot of the repo (`ROBOT=ffw_bg2` selects the BG2); ports, domains and how to start each robot: `docs/commands.md` "The two robots".
`robot_agent`'s `check_manifest` reads `manifest.yaml` only, so it does not see the real part; `tests/test_real_skills.py` does.

## Profile, limits and kinematics

The service reads everything about the robot from `profile/ffw_sg2.yaml` (limits are `sourced` from the robot's URDF copy in
`profile/ffw_sg2/`, see `docs/profiles.md`) and the controllers from `aiworker_robot/real/controllers.yaml` (sourced from the robot's controller yaml):

- **Limits**: `lower`/`upper` of each joint (for example `arm_l_joint7` [-1.5804, 1.8201], `arm_r_joint7` [-1.8201, 1.5804],
  `arm_r_joint2` [-3.14, 0], `lift_joint` [-0.5, 0]). A joint with no limits, or a missing profile, stops the start; so does a profile of another robot (`REAL_PROFILE=ffw_bg2`):
  `controllers.yaml` is the `ffw_sg2` controllers and the profile's `name` must be `ffw_sg2`.
- **Steps and speed**: the per-command step is the smaller of the command line (`--step-limit-rad`, `--step-limit-m`) and the profile's
  `max_step`; the speed is the smaller of `--max-speed-*` and the profile's `max_velocity`. The SG2's caps are `assumed` (ours, not a motor rating).
- **Gripper**: `profile/ffw_sg2.yaml` states the finger angles in `hardware_facts.grippers`: open 0.0 and closed 1.1 rad, the lower and
  upper limit of `gripper_*_joint1` in the URDF, `assumed` with the ref "URDF limit; not measured on the robot" (which end is open is the
  BG2's convention, not read from the SG2). So the service drives the grippers with the full gripper map and the same step clip as the arm
  joints. A profile whose angles are null still gets no gripper: `gripper/move` is `rejected` ("not driven"), `GET /state` has none.
- **One reader**: the file is read once, by robot_body's `load_profile`, in `aiworker_robot/real/profile.py`; the `tool` block (URDF, base
  frame, tool links) and `hardware_facts` are fields of that schema, the same ones the sim's skills read. Poses `pick_ready` and `work_ready`
  are in the same file (`assumed`, found by kinematics on the URDF, not measured on the robot).
- **Kinematics**: `--kinematics aiworker_robot.real.sg2_kinematics:build` gives the service the SG2 model from the URDF
  (`aiworker_robot/urdf_kinematics.py`): `GET /tool_pose` is plain Python; the straight line of `movel`/`movet` needs the mujoco engine
  and robot_body's `Chain` in the container (without them a line is refused with that said). Without `--kinematics`, `GET /tool_pose`
  answers 501 and `joints/move_linear` is `unsupported`. Poses are in the URDF root frame, with the measured lift.

## The network settings (source)

ROBOTIS docs, In-depth Guide, "External ROS 2 Communication"
(https://docs.robotis.com/docs/systems/aiworker/quick_start_guide/in_depth_guide/external_ros2_communication): "By default, the robot's ROS 2
nodes use the local Zenoh router. To communicate from another PC, configure the external ROS 2 environment to connect to the robot's router
over the network." For the external PC:

```
source /opt/ros/jazzy/setup.bash
export RMW_IMPLEMENTATION=rmw_zenoh_cpp
export ROS_DOMAIN_ID=30
export ZENOH_CONFIG_OVERRIDE='transport/shared_memory/enabled=true;mode="client";connect/endpoints=["tcp/192.168.6.2:7447"]'
```

"30 is the default ROS domain used by the AI Worker services" ("RMW & ROS Domain ID" page: `RMW_IMPLEMENTATION=rmw_zenoh_cpp`, `ROS_DOMAIN_ID=30`
are the defaults inside the `ai_worker` container). The same page says to install `ros-jazzy-rmw-zenoh-cpp` on the PC.

Here these are DATA, not typed by hand:

| What | Where | Value |
|---|---|---|
| `RMW_IMPLEMENTATION`, `ROS_DOMAIN_ID`, router endpoint | `sim/docker/ros/jazzy.env` keys `REAL_RMW_IMPLEMENTATION`, `REAL_DOMAIN_ID`, `REAL_ZENOH_ENDPOINT` (source in the file) | `rmw_zenoh_cpp`, `30`, `tcp/192.168.6.2:7447` |
| the Zenoh client line | built by `sim/scripts/run_real.sh` from the endpoint | the `ZENOH_CONFIG_OVERRIDE` above |
| the apt package | `sim/docker/ros/jazzy.apt` | `ros-jazzy-rmw-zenoh-cpp` |
| the robot profile | `AIWORKER_PROFILE` (`REAL_PROFILE`) | `ffw_sg2` |

On the make line they can be overridden: `REAL_ZENOH_ENDPOINT=tcp/<ip>:7447`, `ROS_DOMAIN_ID=<n>` (typed or exported in the shell; the older `REAL_DOMAIN_ID=<n>` wins over it), `REAL_PROFILE=...`, `REAL_SERVICE_PORT=<n>`.
The simulator is untouched: it keeps `rmw_fastrtps_cpp` and domain 52. The apt line takes effect at the next image build or install of the
`aiworker_jazzy` container; nothing installs it into a running container (`make run` of the real robot installs nothing).

## Bring-up order

1. **Network.** Cable between the PC and the robot. PC address `192.168.6.10/24` (robot `192.168.6.2`). Check with `ping -c 1 192.168.6.2`.
2. **Robot software, on the robot.** `ssh_sg2` (an alias in the lab PC's `~/.bashrc` for `ssh robotis@192.168.6.2`; it asks for the robot
   password). On the robot PC the shell function `run_robot` (with `stop_robot`) does, as saved for this lab: stop an earlier bring-up; start
   `ros2 run rmw_zenoh_cpp rmw_zenohd` inside the `ai_worker` container when no router runs; then, in the foreground,
   `ros2 launch ffw_bringup ffw_sg2_follower_ai.launch.py`. Ctrl+C stops the robot software. Keep that terminal open. The controllers move the
   robot to the all-zero start pose (5 s) when they come up: people and objects away.
3. **PC, container.** `make container-up` if `aiworker_jazzy` is not running (`make run` does not start it and installs nothing), and an image
   that has `rmw_zenoh_cpp` (`sim/docker/ros/jazzy.apt`: rebuild the image once; `run_real.sh` prints a note when the library is missing).
4. **PC, software.** `make run` (no `SIM`): the container script starts the API with the motion service in it (DISARMED); the last line is
   `RUNNING aiworker real: API http://127.0.0.1:8210, ...` (with `AIWORKER_MOTION=http` it also names `scene http://127.0.0.1:9010`). The service needs `robot_body` from branch ros-all
   (`robot_body.profile.schema.fact_tree_dict`): with robot_body main it stops at once with `robot_body is too old: needs ... (merge robot_body ros-all)`.
5. **Look before touching.** `make status` prints the server(s) and the safety state (`armed: false`). In the container,
   `ros2 topic echo /joint_states` should show messages (ROBOTIS guide, section 5; `ros2 daemon stop` first after a change of settings).
   The dashboard's `Safety status` button (in `Ready`) has `robot_safety::` (read-only status). Read first (`arm_joints`, `arm_pose`), move later.
6. **Arm.** Only when Physical AI Manager is NOT driving the robot and a way to cut power is within reach: `Arm` (`robot_arm::`), then small moves.
7. **Finish.** `Disarm`, then `make terminate 8210` (http mode: `make terminate 8210 9010`; also what the RUNNING line prints). `make logs`
   shows `sim/out/real_api_8210.log` (http mode: also `real_service_9010.log`) in the container. Stop the robot software on the robot with Ctrl+C or `stop_robot`.

## Running on the robot PC

The robot PC (Ubuntu 22.04) has no ROS 2 of its own: it is inside the robot's container `ai_worker`. There `make run` (runner=robot)
makes our own container `aiworker_jazzy` from that image (`sim/scripts/real_box.sh`: host network, the workdir at the same path, no
download), runs our server(s) in it, with the router `tcp/127.0.0.1:7447`; pid files and logs are in `sim/out/robot_pc`. It runs as root, as `ai_worker` does (an
import fails for another user), so stop it with `docker stop aiworker_jazzy` (`make terminate` cannot end root processes). `ai_worker` is
not changed. After a reboot `make run` starts the container again; remove it with `docker rm -f aiworker_jazzy`. What the image lacks (`sim/requirements/real_box.txt`: websockets, mujoco) `make run` installs from
`../aiworker_data/wheels`, without internet; `make wheels` on a PC with internet fetches them.

### Without any container (a PC with its own ROS 2) (no container, no `docker exec`)

`make run|status|logs` choose the runner themselves; the first line says which: `aiworker real: runner=host|container (<why>); domain ..., router ...`.
`sim/scripts/real_runner.sh` tests these facts in order (the first that holds wins):

1. `docker container inspect aiworker_jazzy` succeeds: **container** (the lab PC; nothing changes, `docker exec` as before).
2. else this host has ROS 2: the file `$ROS_SETUP` (default `/opt/ros/jazzy/setup.bash`) exists, or `python3` (`PY=` to name another) imports `rclpy`: **host**.
3. else a `docker` command exists: **container**, which answers "container ... is not running" as it always did.
4. else `make` stops: no container and no ROS 2 here.

The order of the two servers (start, status, stop, logs) is robot_body's `mk/sh/real_pair.sh`
(`sim/scripts/real_pair_old_body.sh` stands in when that file is missing).

In host mode the same `run_real.sh` runs directly: same ports (8210 API, 9010 service), same settings (`rmw_zenoh_cpp`, domain 30, profile), still
the service DISARMED. Differences: no `/venv`, the server(s) use `python3` (or `PY=`; it needs the modules of `sim/docker/ros/jazzy.apt`
and pip lines, and `mujoco` for straight lines); ROS 2 is sourced from `$ROS_SETUP`; pid files and logs are `sim/out/real_*_<port>.{pid,log}`
of THIS checkout (`RUN_OUT=<folder>` moves them); `make terminate 8210 9010` stops what listens on the ports, `run_real.sh stop` only our pid files.

**The owner must set `REAL_ZENOH_ENDPOINT`** to the router as the robot PC sees it (`make run REAL_ZENOH_ENDPOINT=tcp/<host>:7447`, or in `env.local.mk`).
The default is the lab PC's `tcp/192.168.6.2:7447`; whether the router is `127.0.0.1:7447` or the robot's own LAN address on the robot PC is NOT known here.
Also `ROBOT_BODY_DIR` and robot_agent must be next to the checkout (or named), as everywhere.

Not verified: nothing here ran on the robot PC. Unknown: whether it has docker, which python3 and which Python modules (rclpy, numpy, mujoco, aiohttp-like
deps of `aiworker_robot.serve`), where the checkout lives, whether `sim/out` is writable, and whether `source /opt/ros/jazzy/setup.bash` there is the
Jazzy of `ai_worker`. Tested with fakes only: `tests/test_real_run_host.py`.

## The motion service

```
python -m aiworker_robot.real --host 127.0.0.1 --port 9010 [--profile ffw_sg2] [--link ros2|fake] [--kinematics module:factory]
```

- `--link ros2` (default) opens rclpy: `/joint_states` and one `FollowJointTrajectory` action client per controller
  (`/<controller>/follow_joint_trajectory`). The ROS environment (RMW, domain id, Zenoh router) is the process
  environment's: nothing is set here.
- `--link fake` serves a robot in memory (every goal arrives at once): for the skills and the dashboard with no robot.
- Loopback only: a non-loopback `--host` stops the start. A page of another web site is refused (Host and Origin).
- One goal per move (2026-12-10): `make run` starts the service with `--step-limit-rad 3.2 --step-limit-m 0.5 --max-speed-rad-s 0.5 --max-speed-m-s 0.05`
  (`REAL_SPEED_RAD_S`, `REAL_SPEED_M_S` change the speeds; the step flags are a fixed ceiling, no variable) and the SG2 profile's `max_step` is 3.2 rad
  (lift 0.5 m), `max_velocity` 0.5 rad/s: the profile is where a step cap is lowered, per joint. A move of up to 3.2 rad is ONE goal, not 0.1 rad hops with a stop between them. Next to the vendor's way (docs of robot_body `vendor_first.md`):
  still ONE point per goal, linear between the start and the target, so velocity jumps at both ends (the servos' 100 ms profile smooths it). A quintic
  multi-point goal is the next step if that is still rough. Not verified on the robot; try at 0.5 rad/s first with a hand on the emergency stop.
- Old defaults of the code (unchanged, used when the service is started without these flags): `--step-limit-rad 0.1`, `--step-limit-m 0.02`, `--max-speed-rad-s 0.3`,
  `--max-speed-m-s 0.03` (assumed), `--stale-s 1.0`. `--latch-dir` holds the saved e-stop latch (default `sim/out` of the checkout; `run_real.sh` passes its own output folder, the container's writable one).

### The safety layer

| Rule | Behaviour |
|---|---|
| Starts disarmed | every move is refused (`rejected`, "disarmed") until the operator arms it (the Arm button / `POST /arm`) |
| Arm | refused while e-stopped, link down or the joint state stale |
| Step clip | per command, from the MEASURED position: 0.1 rad per joint, 0.02 m lift. The whole joint vector is scaled so its direction is kept. The clipped step is sent and the result is `aborted` / `software` with "step limited ..." (never a false success): repeat the command to go on, which the SKILLS do themselves now (below). The gripper's finger is clipped the same way (on a profile that has a gripper map) |
| Assumed finger angles | the SG2's finger angles are `assumed` (URDF limits, not measured). On the robot's own link (`Ros2Link`, `HARDWARE` true) a gripper command is `rejected` ("software") with the reason, unless the profile says `allow_assumed_limits: true` or states the three finger facts as `sourced`. The sim links (`mujoco`, `fake`) move the grippers. The assumed step and speed caps are not asked: they only make a move smaller or slower |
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
(With a gripper map, a close that stops short after moving at least 1 mm is `succeeded` with `blocked` true, the sim's rule.)

### Routes

Same as the sim's scene server: `GET /state`, `/health`, `/capabilities`, `/tool_pose?arm=`, `POST /command`, `/cancel`,
`/estop`, `/estop/clear`. `GET /state` answers 503 while the joint state is stale. Added:

| Route | Answer |
|---|---|
| `GET /safety` | `{armed, estopped, stale, link: ok|down, step_limit_rad, step_limit_m, max_speed_rad_s, max_speed_m_s, stale_after_s, state_age_s, message}` |
| `POST /arm`, `/disarm`, `/stop` | `{success, message}`; `/arm` needs `Content-Type: application/json` |
| `POST /base/move`, `POST /base/stop`, `GET /base/state`, `GET /scan` | the base: next section |

## The base (swerve): `/base/move`, `/base/stop`, `/base/state`, `/scan`

The swerve base is driven through the SAME service and the same safety, written for the robot but **never run on it** (see "What is NOT
verified"). On the SG2 sim (`--link mujoco`) it is a kinematic body and runs today. A move is a **velocity with a duration**, never a latch.

| Route | Body / answer |
|---|---|
| `POST /base/move` | `{vx, vy, wz, duration_s}` (m/s forward, m/s left, rad/s turn left, seconds; all required but the zero ones; JSON content type). Blocks until the move ends and answers a Result (`ok, status, code, msg, final, data`) like `/command`. `final` = the odometry pose `{x, y, yaw}`; `data` = `asked`, `applied`, `clipped`, `moved` (`dx` forward, `dy` left, `dyaw`, in the frame the base started in), `obstacle_m` when the lidar stopped it |
| `POST /base/stop` | `{success, message}`: stop the base now, armed or not. `/stop`, `/cancel`, `/disarm`, `/estop` stop it too |
| `GET /base/state` | `{armed, estopped, pose, velocity, moving, blocked, last_limit, nearest_obstacle, scan_age_s, limits}`; 501 when the link has no base |
| `GET /scan` | the merged lidar scan in `base_link`: `{frame, angle_min, angle_max, angle_increment, range_min, range_max, ranges, t}` (a ray with no return carries `range_max`); 501 when the link has no lidar |

| Rule | Behaviour |
|---|---|
| Arm | needs Arm like the arms: disarmed -> `rejected` "disarmed"; e-stop latched -> `estopped`; nothing is sent to the link |
| Speed caps | 0.1 m/s over the ground, 0.2 rad/s (`hardware_facts.base.limits` of the profile, `assumed`: the owner's decision, not a motor rating). A faster request is cut with its direction kept, the cut command RUNS at the cap, and the answer is `aborted` / `software` with "... cut to the cap ..." and `data.clipped` (never a silent clip, never a false success: as the arm step clip). One command runs at most 5 s (a longer one is cut and says so) |
| Watchdog | 0.3 s. The service keeps a move alive by renewing a SHORT command (no command to the link is longer than 0.3 s) every 50 ms; the link stops the base by itself when the duration is over. A service that hangs, a link that fails or a lost renewal stops the base within 0.3 s. A stale joint state disarms (the arms' watchdog) and stops it |
| Lidar stop | the nearest return of `/scan` inside `stop_distance_m` = 0.4 m in the direction of motion (atan2(vy, vx) with 60 deg each side, `assumed`) stops it (`aborted` / `blocked`, "lidar stop: something at 0.31 m ..."); a turn looks at the WHOLE scan. An obstacle already inside 0.4 m refuses the move before anything is sent; no fresh scan (older than 1 s) refuses it too (`hw_fault`): the base does not move blind |
| Stop, disarm, e-stop | end a running move at once (`canceled`, or `estopped` for the latch) and tell the link to stop; the next move is not affected by an earlier stop |
| Busy | a second move while one runs answers `busy` |

Link methods (`aiworker_robot/real/link.py`, `BaseLink`, additive to `RosLink`; a link without a base keeps `has_base()` False and the service
answers `unsupported`/501): `send_base_velocity(vx, vy, wz, duration_s)`, `stop_base()`, `base_pose()` (a `BaseState`: odometry x, y, yaw, the
velocity applied now, `blocked`, stamp) and `scan()` (a `BaseScan`: 960 rays, `angle_min` -pi, increment 0.006544985, range 0.05-20 m, frame
`base_link`, as ROBOTIS's merged `/scan`). Three implementations:

- **FakeLink(joints, base=True)** (tests, `--link fake`): a point that follows the command on the link's fake clock, obstacle points for a lidar.
- **MujocoLink** (`--link mujoco`): `base_link` of the SG2 scene is a MuJoCo **mocap body** (`scene_loader._weld_base`: no joint, same pose as before
  until moved). Each 10 ms tick the physics thread integrates the command (omnidirectional, no wheel physics, the wheels are visual) into a new
  pose and takes it only if the whole robot touches nothing NEW of the scene there (contacts of robot geoms against anything else, compared with
  the ones it had): else the command is dropped, `blocked` says what ("stopped by wall_ahead") and the base stays out of the wall (a tick is
  1 mm at the speed cap, 2 cm at 2 m/s: no tunnelling). The odometry is the integrated applied motion, exact by default; `--odom-noise 0.05` makes
  every step 5 % off (gaussian, relative; seeded in tests). The lidar is `mujoco.mj_multiRay` from the two lidars (frames `lidar_l_link`,
  `lidar_r_link`; 4 x 960 native rays each), the hit points put in `base_link` and binned by bearing from the base origin, nearest per bin: the
  merged scan the robot makes. **The scanned model has no lidar bodies** (the MJCF of the menagerie lacks `lidar_l_link`/`lidar_r_link`), so the
  mounts come from the profile (`hardware_facts.base.lidars`, read from the URDF); a model that has bodies of those names is read from the model.
  The robot's own parts are skipped (geom groups 2 and 3, the base body, and a ray that hits a hand is cast on past it). Not modelled: the real
  lidars' blind sector (45-315 deg of each), noise. A 2D lidar at 0.34 m does not see a table top: the bench is stopped by the collision, not by the lidar.
- **Ros2Link** (`--link ros2`, the robot): publishes `geometry_msgs/Twist` on `/cmd_vel` (repeated every 50 ms while a command lasts, then one zero;
  one zero on EVERY stop and on close, also if it never drove: deciding and publishing share one lock, so the last message after a halt is
  always zero, job RV1), reads `/odom` (`nav_msgs/Odometry`) and `/scan` (`sensor_msgs/LaserScan`). **Written, not run**:
  tested only with a stand-in rclpy (what it publishes and how it converts the messages), never against rclpy or the robot. The topic types and QoS
  are read from ROBOTIS's code (`docs/slam_navigation.md`), not seen on the robot; `/cmd_vel` may want `TwistStamped` on this robot's controller.

One writer on `/cmd_vel` (`docs/slam_navigation.md`): while this service drives, Mobile Teleop and Nav2 must not publish it. The skill `move_base` and the
dashboard group `Base` (below) are the way to use the routes.

### Skill `move_base` and the `Base` buttons

`move_base(dx=, dy=, drz=, speed=)`: dx m forward (negative = back), dy m left, drz degrees left (negative = right), at most 1 m and 90 deg per call.
It asks the service for its caps (`GET /base/state`), cuts the translation and then the turn into steps of at most 1 s at the caps times `speed`,
sends each to `POST /base/move` (the agent's Stop is watched: it cancels the running step) and stops at the first step that does not succeed, saying
how far the base got (`moved` in the result, measured by the odometry). Only real mode (`AIWORKER_REAL_ROBOT=1`): the registry and
`manifest_real.yaml` have it, the BG2 sim's pack does not. The group `Base` of `buttons.json`: forward/back/left/right 0.1 m, turn left/right 15 deg,
STOP base (= `robot_stop`); Arm first. `buttons.json` (BG2) is unchanged. The SG2 sim's site (`sg2_sim`) seeds the SG2 set (`buttons.json`; job B1) plus the three scene task buttons (job B2, below).

## Arm, Disarm, Stop (the first four buttons of the dashboard group `Ready`; a group `Safety` of its own until 2026-12-21)

| Button | Skill | What it means |
|---|---|---|
| Arm | `robot_arm::by="operator"` | allow moves; refused while the E-STOP is latched or the joint states are stale |
| Disarm | `robot_disarm::` | refuse every move again |
| STOP | `robot_stop::` | cancel the running goal and hold |
| Safety status | `robot_safety::` | read-only: armed, estopped, stale, link, step limit, speed limit |

**Arming is the operator's, not a planner step.** `robot_arm` is in no manifest, so no planner is told it exists, and the skill refuses a
call that does not carry the operator word: the Arm button's plan is `robot_arm::by="operator"`. This is a guard against a planner, not a
security boundary: anyone who can type that plan, or `POST /arm` on loopback, can arm. `robot_disarm` and `robot_stop` stay ordinary skills.

The skills (`skills/robot_safety.py`) always return `{isdone, msg}`. On the sim's scene server those routes do not exist and the skills
fail with a 404 note.

## Dashboard buttons

ONE button set serves the SG2, real and sim: `aiworker_robot/configs/common/buttons.json` and `button_groups.json`.
The `Ready` group comes first: `Disarm`, `STOP`, `Safety status`, `Arm`, then `init`, `pick ready`, `work ready` (its name carries the warning
"Physical AI Manager or this UI, one at a time"); then `Head`, `Lift`, `Arm L`, `Arm R`, `Grip` (L/R open and close). The motion buttons are the BG2 sim's
(`buttons.json`) with the same labels and sizes (head names, lift 5 cm, tool lines 5 cm, tool roll 30 deg), plus `work ready`. The scene
tasks (find, pick, place) are NOT in the set of the real robot: only the SG2 sim's folder (`sg2_sim`) gets a `Task` group with the three BG2
sim buttons exactly (`find_cube`, `pick_cube`, `place_left`; `site.scene_task_seed`), and the real service answers `find`/`pick`/`place` with
501 `unsupported` ("the scene routes exist only on the sim link"), so nothing moves. The BG2 sim keeps `buttons.json` as it was.
Job B2: on the SG2 sim `find` tilts the head down itself and gives each item's base-frame pose from the head camera's RGB-D shot
(`GET /rgbd`; the real robot has depth only at the wrists, so a wrist camera is the way when it goes there), `pick` and `place` move only
through the service (Arm, step clip, limits). The grasp facts (stance `grasp_ready`, tool frame, finger-pad centre, pitches) are the SG2
profile's `hardware_facts.grasp`, all `assumed`, "not measured on the robot"; `docs/sg2_buttons.md` has the measured table.

**A button is one press, several commands.** The service clips every command (0.1 rad per joint, 0.02 m lift), so the skills (movej, movet,
movel, moveh, lift, dlift, grip, init_arm; `skills/_stepper.py`) split a far target into several requests, each through the service and its
safety layer unchanged, until the target is reached; they stop at once when a step is refused (the service's reason is the answer), at
Stop, Disarm or an emergency stop, or when a step gains nothing (`blocked`). A move still under way after 120 s ends as `in progress`
(`status: in_progress`, `partial: true`, `fraction`, the failure code `timeout`): not an error, press the button again to go on. A close that
stops on an object after moving is done with `blocked: true`, also when the last step began on the object.
Each step ends at rest (the service waits for the joints), so a long move is stop-and-go, about 0.6 s a step.

The straight-line buttons need the kinematics engine (the sim python; on the robot the service's `--kinematics`). A line can leave an
arm's reach (the service says which waypoint is unreachable) and, at a straight arm, a singularity. `docs/sg2_buttons.md` is the table of
every button on the SG2 sim from four states. The real robot (`AIWORKER_REAL_ROBOT=1`) and
the SG2 sim read and edit these same two files, so the sim shows no `Task` group (only a `--run-dir` copy gets it). The SG2 sim lists the service's Arm, Disarm, Stop and Status skills like the robot (`real_pack.service_skills_wanted`), and
is not the real robot. Tests: `tests/test_sg2_buttons.py` (the set and the seeding), `tests/test_real_buttons.py` and
`tests/test_real_button_set.py` (every button through robot_agent's plan runner on a FakeLink service), `tests/test_goto_*.py` (the steps),
`tests/test_sg2_sim_buttons.py` (the real service on MuJoCo). A test (`tests/test_real_integration.py`) checks that every skill a real
button names is listed and declared in real mode.

**The gripper on the robot.** The SG2's finger angles are `assumed` (URDF limits). On the robot's own link the service refuses a gripper
command, with that reason, unless the profile sets `allow_assumed_limits: true` (so the four grip buttons and the last step of `init`
say so on the robot until the owner measures the angles or allows them). On the sim they move.

## Your own ROS command connection (`guard: joint_trajectory`)

A skill can publish on a JointTrajectory topic of your own through a connection YOU add in the dashboard (Connections, ROS topic,
publisher). Give it `"guard": "joint_trajectory"`, or nothing limits it. The entry in `connections.json`:

```json
{"type": "ros_topic", "name": "head_cmd",
 "config": {"conn_name": "<your controller's command topic>", "conn_type": "ros_topic", "is_client": false, "agent_name": "head_cmd",
            "data_interface": "trajectory_msgs/msg/JointTrajectory",
            "encode_func": "aiworker_robot.trajectory:encode_joint_trajectory", "guard": "joint_trajectory"}}
```

The skill:

```python
def nudge_head(node, down_rad=0.05):
    """Tilt the head down a little on the user's own connection `head_cmd`."""
    reply = node.agents['head_cmd'].send({'joint_names': ['head_joint1'], 'positions': [down_rad]})
    if reply is not None:  # None = published; a dict says why nothing was sent
        return reply
    return {'isdone': True, 'msg': 'head command sent'}
```

The guard (`aiworker_robot/guards.py`) refuses while disarmed, e-stopped, stale or without the link, and past a joint limit; it cuts a
step to the profile's `max_step` (direction kept) and stretches the time so that no joint is faster than `max_velocity`, never under
0.5 s. A joint without `max_step` or `max_velocity` in the profile has that check OFF (a warning in the log). It is NOT the motion
service: nothing waits for the joints, `Stop` does not cancel a point already published, and two publishers on one controller are
not arbitrated.

## Dashboard connections of the real robot

With `AIWORKER_REAL_ROBOT=1` the API's location is **`sg2_yujin`** (`site.REAL_SITE`; the sim keeps `aiworker_sim`, the robot's site name
`sg2_jazzy` is untouched), kept in `aiworker_robot/configs/locations/sg2_yujin/connections.json` (rewritten only when the site's entries change).
The connections come from ONE data file, `aiworker_robot/configs/site_connections.yaml` (each value with `source` and `ref`, and a
`backend` per entry), read by `aiworker_robot/site_connections.py`; `real_topics.py` is a thin view of it (the old `camera_topics.py` went with the `/aiworker/<cam>/image_raw` topic, job AB).
Connections the user adds in the dashboard stay across starts.

The real site also has two PUBLISHERS, `vla_arm_l_cmd` and `vla_arm_r_cmd` (guard `vla_arm`), for `vla_bin` (`docs/vla_bin.md`).
They can be sent to from the API (`POST /agent/<name>/send`) like any connection: the guard refuses unless the robot is armed and the
target is within 0.6 rad of the arm, but there is no speed limit on such a send (`vla_bin` applies its own before it sends).

### The same list in the SG2 sim (location `sg2_sim`)

The SG2 in the MuJoCo sim (`ROBOT=ffw_sg2` or `ffw_sg2_pi05`) runs as location **`sg2_sim`** with the very same connection list: the same six
topics, message types and decoders (eight with the two wrist depth tiles). Only the location name and its backend note differ (the `locations` section of the data file), plus one
entry in the clearly marked `sim_only` section: the `overview` camera (`/sim_overview/color/image_rect_raw/compressed`), which the real robot does not have (the SG2 sim does not publish it yet; the BG2 sim does). The
sim publishes the real topic names (job C2, "The SG2 sim publishes ROS" below; with `ROS=0` or without rclpy the entries of `sg2_sim` are red). Without ROS in the API process (`--camera-kind http`)
`sg2_sim` has the four cameras polled from the scene server and no state entries.

| Start | Location | Connections |
|---|---|---|
| `AIWORKER_REAL_ROBOT=1` (always the SG2) | `sg2_yujin` | the eight below (3 colour cameras, 2 wrist depth, 3 state) |
| SG2 in the sim (`ROBOT=ffw_sg2*`) | `sg2_sim` | the eight below + `overview` (sim only) |
| BG2 in the sim (`ROBOT=ffw_bg2`) | `aiworker_sim` | the same list without `odom` and `scan` (a BG2 has no base) + `overview` (sim only): seven, see "The BG2 sim publishes ROS" |

`site.site_name(env)` chooses by `ROBOT` (else `default_variant` of `robot.yaml`) and the switch; `sim/scripts/run_scene.sh` gives `ROBOT` to the API.
Config layers as in robot_agent (`docs/common_config.md`): the COMMON part (connection list, button seeds, `FIND_CONFIGS`) is the same for
`sg2_sim` and `sg2_yujin`, the SITE part (name, `ENV`, `MAP`; `tasks.CONFIG_LAYERS['required']`) is each location's own.

| Connection | Topic | Message type |
|---|---|---|
| `head_cam` | `/zed/zed_node/rgb/image_rect_color/compressed` | `sensor_msgs/msg/CompressedImage` |
| `wrist_l_cam` | `/camera_left/camera_left/color/image_rect_raw/compressed` | `CompressedImage` |
| `wrist_r_cam` | `/camera_right/camera_right/color/image_rect_raw/compressed` | `CompressedImage` |
| `wrist_l_depth` | `/camera_left/camera_left/depth/image_rect_raw/compressed` | `CompressedImage` |
| `wrist_r_depth` | `/camera_right/camera_right/depth/image_rect_raw/compressed` | `CompressedImage` |
| `joint_states` | `/joint_states` | `sensor_msgs/msg/JointState` |
| `odom` | `/odom` | `nav_msgs/msg/Odometry` |
| `scan` | `/scan` | `sensor_msgs/msg/LaserScan` |

- No `overview` camera (the robot has none) and no sim-only topic. The compressed topics are chosen for less Zenoh traffic (not measured); the decoder is
  robot_agent's `decode_imgmsg`, which reads both `Image` and `CompressedImage`. The state topics are decoded by `aiworker_robot/state_codecs.py`
  (a scan is summarised, not copied).
- **Wrist depth (job DE1).** The robot's two wrist RealSense cameras publish depth (`depth/image_rect_raw`, `sensor_msgs/Image`, ~18 Hz, plus the
  `.../compressed` and camera_info topics; topic list read from the robot on 2026-12-08). The head ZED publishes NO depth topic (rgb, left/right,
  stereo and IMU only), so there is no head depth tile. Owner decision: only the wrist depth, shown as `CompressedImage` on the plain
  `.../compressed` topics (not `compressedDepth`). `decode_imgmsg` would read that 16-bit PNG as a colour picture, so the two depth tiles use
  `aiworker_robot/depth_codecs.py` (`decode_depth_compressed`): it returns the millimetres as a 2-D uint16 array, which the dashboard
  (`robot_agent/api/camera.py`) colours itself and offers raw. It also reads a `compressedDepth` payload (12-byte header). No `camera_info`
  entry: the dashboard does not need one. The sim publishes the same topic names (job C2, below); without ROS (`--camera-kind http`) the depth tiles
  are not polled (depth comes through `/rgbd` there).

### `GET /rgbd` on the real robot: NOT done (501 `unsupported`)

On the sim link (`--link mujoco`) `GET /rgbd?camera=head_cam|wrist_l_cam|wrist_r_cam` answers the scene server's JSON (colour JPEG, depth in metres,
intrinsics, camera pose in `base_link`), which `find`, `pick` and `place` read through `rgbd_shot`. On the `ros2` link the route stays
**501 unsupported for every camera**, so the skills report `unsupported` instead of an invented shot. NOT done, and not tried on the robot. It would be served like this:

1. Depth: subscribe to the RAW `sensor_msgs/Image` `/camera_left/camera_left/depth/image_rect_raw` (and `/camera_right/...`), encoding `16UC1`, mm
   (the raw topic, not `/compressed`: one frame without a PNG round trip), divide by 1000 to metres, 0 stays "no measurement".
2. Intrinsics: from the matching depth `camera_info` (K = fx, 0, cx; 0, fy, cy; the usual realsense2_camera name is
   `/camera_left/camera_left/depth/camera_info`: the exact name was not given, check the topic list). Depth and colour of a RealSense are different
   sensors with different intrinsics: either use the depth camera_info for the depth picture and the colour camera_info for the colour picture, or align
   depth to colour on the driver (`align_depth`, its topic names are not in what was read) and use the colour camera_info for both.
3. Camera pose in the base frame: from tf (`base_link` to the camera's optical frame, the `frame_id` of the depth message) at the message's stamp.
   This needs a tf listener in the service and the lift and arm joint states in tf; not read from the robot yet. A wrist camera moves with the arm, so a
   pose taken from another instant than the picture would put the object in the wrong place: use the stamp.
4. The reply is `robot_body.skill.rgbd.reply_body`'s JSON (the same body the sim serves), so `find`, `pick` and `place` do not change.
Unknown today: the optical frame names, the depth/colour alignment, the QoS of the depth topics (a RealSense usually publishes best-effort, and robot_agent
subscribes reliably, see QoS below), and whether Zenoh carries the raw 640x480 depth at the rate wanted.
- **Read only.** Every entry is a subscription (`ros_topic`, the agent is the client). There is NO action (`follow_joint_trajectory`), NO
  command topic (`joint_trajectory`) and NO `cmd_vel`, and the swerve base is not driven at all: the dashboard moves the robot only through the
  real motion service (HTTP, its safety layer: armed, step clip, limits, stop), so no button can go around it. A test (`tests/test_real_site.py`)
  fails if a connection mentions a command or is anything but a ROS topic.
- Head and neck are the one thing: `head_joint1` and `head_joint2` (group `head` of the buttons; the other groups are `lift`, `arm_l`, `arm_r`).
- **AI cards:** `vlm` and `stt` only. The `detector` card is not declared on the real robot (`tasks.ai_cards_for`; find, pick and place are not
  part of it), so no entry waits for a vision server. The sim declares the three as before.
- A real start asks for ROS cameras (`serve.requested_camera_kind`): `--camera-kind auto` becomes `ros_topic`, and without rclpy the start
  stops with its message instead of falling back to http frames of a scene server that is not there.
- **QoS (known limit).** robot_agent's topic subscription is always `qos=10` (reliable, volatile): `DeviceManager.add_connect` passes only
  `data_interface`, the codecs and the timeout from a connection, so a connection cannot ask for `best_effort` or `transient_local`. A publisher
  that is `best_effort` only, or a subscriber that must get a retained value, would show a red entry here; the fix is in robot_agent (a `qos` key
  of the connection), not in this repo. `/estop/state` is such a case and is NOT connected: the agent publishes it only on a change ("a fresh
  agent says nothing") and this subscriber is volatile, so the entry would stay red until the first e-stop press or release. The e-stop is read
  through the motion service (`GET /safety`, the `robot_safety::` skill). `state_codecs.decode_estop` is kept for when a `qos` key exists.
- The API process gets the robot's network settings from `run_real.sh` (`RMW_IMPLEMENTATION`, `ROS_DOMAIN_ID`, `ZENOH_CONFIG_OVERRIDE` are exported
  before both servers start; `make run` passes the first two with `docker exec -e`).

## The SG2 sim publishes ROS like the robot (job C2, rule R14)

Owner decision (2026-12-08): the SG2 in MuJoCo publishes the robot's ROS topics BY DEFAULT, so that the dashboard's `sg2_sim` connections (the
list above) and any ROS tool see the same names as on `sg2_yujin`. The code is robot_body's generic `robot_body.simros` bridge (its
`docs/simros.md`); this repo gives it the profile and a backend.

| Piece | Where |
|---|---|
| What is published: topics, types, rates (`contract`) and the colour topics (`cameras`) of the robot, measured on 2026-12-08 | `profile/ffw_sg2.yaml` |
| The backend: joints = the link's sample, trajectories -> `MujocoLink.send_trajectory` (sim time, never blocks the bridge), rgb/depth = the world's render (`depth` uint16 mm, 0 = no reading), e-stop = the service's latch | `aiworker_robot/real/sim_ros_backend.py` |
| The start: `python -m aiworker_robot.real --link mujoco` calls `start_sim_ros` before it serves | `aiworker_robot/real/__main__.py` |
| Contract = dashboard: a test keeps the profile's topics equal to `configs/site_connections.yaml` | `tests/test_sim_ros_contract.py` |

- **Published** (only while a topic has a subscriber): `/joint_states` 100 Hz (19 joints, profile order), `/odom` 100 Hz and `/tf` odom->base_link,
  `/scan` 30 Hz, the three colour cameras and the two wrist depth cameras as `CompressedImage` on `<topic>/compressed` at 10 Hz (colour JPEG, else PNG;
  depth a 16-bit PNG in millimetres), `/estop/state` (`std_msgs/String`, retained, JSON `{"estopped": bool}`). **Taken:** `/<controller>/joint_trajectory`
  of `arm_l_controller`, `arm_r_controller`, `head_controller`, `lift_controller` (`trajectory_msgs/JointTrajectory`). A trajectory with an unknown joint,
  a NaN, a value outside the profile limits, or while the e-stop is latched is REJECTED (never clipped; `bridge.last_rejection`, in the service log).
  A time of 0 is refused by the link (a trajectory time must be above 0). This is the controllers' topic, like on the robot: the service's Arm and per-command
  step clip apply to the HTTP routes only.
- **`/odom`, `/scan` and `/tf` carry the base** (BA1 landed; job SL1 checked them in the container): `base_odom(link)` and `base_scan(link)` in
  `sim_ros_backend.py` read BA1's `BaseLink` (`has_base()`, `base_pose()`, `scan()`) and return `None` for a link without a base. Measured with SLAM running
  (2026-12-08): `/scan` 30.0 Hz in `base_link` (960 rays), `/odom` 77 Hz, `/tf` odom -> base_link, stamps from the wall clock (no `/clock`: a ROS tool of
  the sim uses `use_sim_time:=false`). The scan is already in `base_link`, so no static tf to the lidar frames is needed or published. SLAM on top: `docs/slam_navigation.md` "Done in the sim".
- **Switch:** `ROS=0` (environment, or `make run SIM=mujoco ROBOT=ffw_sg2 ROS=0`) or `--ros 0` turns it off (`--ros 1` forces the default). Without `rclpy` the
  HTTP service runs as before. The start prints one line, `ROS: on domain N` or `ROS: off (reason)` (`ROS=0`, `rclpy missing`, `not isolated: ...`,
  a profile error), writes it to `--ros-status-file`, and `make run` puts it in the RUNNING line (`ros_cmd`, the status file in the container's `sim/out`).
- **Isolation from the robot (mandatory):** the sim's domain is `40 + ports.slot` of the profile (slot 1: **41**), `ROS_LOCALHOST_ONLY=1`,
  `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`, every `ZENOH_*` / `RMW_ZENOH*` variable removed and a Zenoh `RMW_IMPLEMENTATION` replaced by the default. It is applied to
  the process BEFORE rclpy starts and `assert_isolated` refuses domain 30 or any Zenoh setting (then `ROS: off (not isolated: ...)`). `run_scene.sh` gives the same
  environment to the API, so its ROS connections meet the sim's topics and nobody else's.
- **Run:** on this host `make sim-sg2 PY=<python with mujoco>` (no ROS on the host: `ROS: off (rclpy missing)`; HTTP as before). In the container
  `make run SIM=mujoco ROBOT=ffw_sg2 ROS_DISTRO=jazzy` (ports: API 8211, scene 9012 jazzy / 9011 humble, as every sim run; `make run` stops whatever listens on them):
  `run_scene.sh` starts, instead of the BG2's `scene_server.py`, the ONE motion service on the mujoco link (scene `sg2/<SCENE>`, its e-stop latch in
  `sim/out/sg2_sim_latch`, apart from the real service's) and the API as `ROBOT=ffw_sg2` (location `sg2_sim`). The BG2 has its own section below (job AB).
- **Check by hand in the container** (the domain is 41, not the container's 52):
  `docker exec -e ROS_DOMAIN_ID=41 -e ROS_LOCALHOST_ONLY=1 aiworker_jazzy bash -c 'source /opt/ros/jazzy/setup.bash; ros2 topic list -t; ros2 topic hz /joint_states'`.
- **Known limit (fixed in robot_body ros-all 5ee47f9, RP job):** the bridge used to run one thread, so every camera tick delayed the 100 Hz timers (74 Hz with all five images read). With a multi-threaded executor and the picture timers in a mutually exclusive group the SG2 sim measured 99.97-100.02 Hz /joint_states, 100 Hz /odom, 30 Hz /scan, pictures 10 Hz (3 of 3 runs; two outliers near 60 Hz under host load stay unexplained). Text kept for history:
  measured in the container `/joint_states` 100 Hz with no image subscriber, 90 Hz with two, 74 Hz while the API subscribes to all five image topics. The fix is in
  robot_body (a multi-threaded executor with the images in their own callback group), not here. The `overview` entry of `sg2_sim` stays red (nobody publishes
  `/sim_overview/color/image_rect_raw/compressed` in the SG2 path); the agent's own `aiworker_robot` node publishes `/estop/state` too.

## The BG2 sim publishes ROS like the robot (job AB, rule R14)

The BG2 scene server (`sim/scripts/scene_server.py`, `make sim` / `make run SIM=mujoco`) now publishes the robot's real-like topics and takes its
trajectories. It **replaces** the old `/aiworker/<cam>/image_raw` `Image` topic completely (`camera_publisher.py` and `camera_topics.py` are deleted).

- **Names.** Declared once in `profile/ffw_bg2.yaml` (`cameras`, `contract`): the SG2's measured names, every one `assumed`, ref "same ROBOTIS stack as the
  SG2; not measured on a BG2". Head `/zed/zed_node/rgb/image_rect_color/compressed`; wrists `/camera_left|right/camera_left|right/color/image_rect_raw/compressed`;
  wrist depth `.../depth/image_rect_raw/compressed` (16-bit PNG, mm); `/joint_states` (100 Hz); `/estop/state` (retained, sent on change); the four
  `/<controller>/joint_trajectory` (arm_l, arm_r, head, lift; the arms with their gripper joints); sim-only `/sim_overview/color/image_rect_raw/compressed`
  (the `overview` camera). Pictures 10 Hz.
- **What a BG2 does not have.** No base (`base.type none`), so no `/odom`, `/scan`, `/tf`. Depth only for the two wrist cameras: the head camera has no
  depth topic (the sim renders depth for every camera, but the profile promises it only where the real SG2 has it; same list as the SG2).
- **Who publishes.** robot_body's `simros` bridge, on the scene server's ONE `RobotAPI` (`aiworker_robot/sim_ros.py`: `make_backend`, `start_scene_ros`),
  so the HTTP e-stop and the ROS e-stop are the same latch. A trajectory with an unknown joint, a NaN, a value outside the limits, or while the e-stop is
  latched is rejected (and a scene started with `MOTION=0` refuses all). Streams are sent only while somebody subscribes.
- **Isolation (R14).** The process environment is set before rclpy starts: domain 40 + the profile's slot (BG2 slot 1 = **41**), localhost only, no
  Zenoh; `assert_isolated` refuses domain 30 or any Zenoh setting. `run_scene.sh` asks `python -m aiworker_robot.real.sim_ros_backend domain ffw_bg2`
  and gives it to both servers. **The BG2 and the SG2 sim have the same slot 1, so both are on domain 41 and must not run together** (they would both
  publish `/joint_states` and both take `/<controller>/joint_trajectory`). Not changed here (a profile number in both profiles).
- **Words and switch.** The scene server prints and writes `ROS: on domain 41` or `ROS: off (<reason>)` (`ros_status_<scene port>.txt`, read into the
  RUNNING line by `mk/mujoco.mk`). `ROS=0` (or no rclpy) gives `ROS: off`, the HTTP routes stay, and the API reads its cameras over HTTP
  (`--camera-kind http`). `SIM=issac` has no ROS side (`ROS: off (Isaac backend ...)`); `GET /` of the scene server has `ros_bridge: true|false`.
- **Dashboard.** Location `bg2_sim` in `aiworker_robot/configs/site_connections.yaml` (the SG2 sim's list without `odom` and `scan`, plus `overview`):
  seven connections. `tests/test_bg2_ros_contract.py` keeps the profile and this list equal.
- **Look from outside.** `sim/scripts/ros_probe.py` (ROS sourced, the sim's domain): subscribes to every topic of the profile, prints rate per topic,
  lists topics the profile does not promise, `--move arm_l_controller:arm_l_joint1=0.3` sends one trajectory.

### Proof in the containers (2026-12-08, no container restarted; own ports 18211/19011 humble, 18212/19012 jazzy, 19013/19014 for phase B)

Phase A, the real start path `sim/scripts/run_scene.sh start` in both containers: words file `ROS: on domain 41`; the scene server's and the API's
environment (read from `/proc/<pid>/environ`) have `ROS_DOMAIN_ID=41`, `ROS_LOCALHOST_ONLY=1`, `RMW_IMPLEMENTATION=rmw_fastrtps_cpp` and **no `ZENOH_*`**;
the API wrote the seven BG2 connections (all on the new names); `/health` of the scene server and `/skills` of the API answer; `run_scene.sh stop` stops both.
Domain 41 was shared at that moment with another agent's SG2 sim (it showed `/scan`, `/tf`, slam topics), so phase A was look-only (no `hz`, no command).

Phase B, the same scene server code on an isolated domain (`sim/scripts/scene_server.py` run through a proof wrapper that only changes robot_body's
slot lookup to slot 9, so the domain was 49; not part of the repo), humble and jazzy:

- `ros2 topic list -t`: the 8 topics of the contract, the 4 controller trajectory topics, nothing else except `/rosout`, `/parameter_events`; none under `/aiworker`.
  (Jazzy: use `ros2 topic list --no-daemon`; the CLI daemon of the container showed only `/rosout` there. The probe, `hz` and `echo` with the type given worked.)
- `ros2 topic hz`, one topic at a time (8 s): humble `/joint_states` 99.998 Hz, head colour 10.15 Hz, left depth 10.24 Hz, overview 10.01 Hz; jazzy 99.999 /
  10.18 / 10.24 / 10.00 Hz.
- `ros2 topic hz` on ALL seven stream topics at once (one process each, 10 s): humble `/joint_states` 68.7 Hz, the six picture topics 9.94-10.08 Hz; jazzy 82.4 Hz and
  9.90-10.07 Hz. Without the two depth topics: humble 81.7 Hz, jazzy 92.0 Hz, pictures 9.99-10.00 Hz. The `/joint_states` drop under load is the known
  single-thread executor limit of robot_body (see the SG2 section); fixed since in robot_body 5ee47f9 (BG2: median 88 Hz before, 100 Hz in 6 of 7 runs after).
- `ros2 topic echo --once /estop/state`: `data: '{"estopped": false}'`; `/joint_states` carries 19 joints.
- `ros_probe.py`: every promised topic sent (humble and jazzy); extra topics "none"; trajectory `arm_l_joint1 -> 0.3`: before -6.8e-12, after 0.29990 (humble),
  0.29993 (jazzy), i.e. a trajectory over ROS moves the sim.
- E-stop shared: `POST /estop` on the HTTP port, then a retained reader on `/estop/state` saw `estopped: true` (humble), then `false` after `/estop/clear`; a
  trajectory sent while latched did not move the joint (0.29992 before and after, both releases) and the server logged `trajectory rejected, arm_l_controller:
  the emergency stop is latched`.
- Stopped by pid, `/health` of the proof ports does not answer afterwards; the owners' APIs (8210, 8211, 8239) were never touched.

Not verified: the rates with the real dashboard subscribed (only `ros2 topic hz` processes), a BG2 real robot (the topic names are the SG2's, `assumed`),
a trajectory on `head_controller`/`lift_controller`/`arm_r_controller` (only `arm_l_controller` was sent), Isaac.

## What is NOT verified

- The SG2 sim's ROS side (job C2) was run in the container `aiworker_jazzy` only (rclpy 7.1.13, fastrtps, localhost); the BG2 sim's (job AB) in both
  `aiworker_humble` and `aiworker_jazzy`. Not with a ROS tool
  outside the container, not against the real robot's network (that must never happen: see the isolation above). `/odom`, `/scan` and `/tf` carry no data until BA1.
- Anything on the robot. No test, and nothing in this package, has ever sent a command to a real robot, and no `make run` of the real
  robot was run: the run tests are dry runs with `DOCKER=echo` and read the scripts as text; the service tests use a `FakeLink`.
  Treat the first run on the robot as an untested bring-up (read-only first).
- `Ros2Link` against rclpy (rclpy is not installed in the test pythons; only its goal builder is tested): the action names, the joint names in
  `/joint_states`, QoS, how a controller reacts to a cancel (the hold after a cancel is the controller's own behaviour, assumed), the real speed of a move.
- Whether `aiworker_jazzy` has `rmw_zenoh_cpp` (it did not when this was written), whether `aiworker_venv` there sees `rclpy`, and whether
  it has mujoco and robot_body's `Chain` for `movel`/`movet`.
- That the PC at `192.168.6.10` reaches `tcp/192.168.6.2:7447` from inside the container (host network is the design, not a measurement).
- The SG2 numbers that are `assumed`: speed and step caps, the all-zero `ready` pose, the finger angles (URDF limits, which end is open is
  the BG2's convention), the poses `pick_ready` and `work_ready` (found on the URDF model, never run on the arm), the tool point. The URDF kinematics are tested against
  hand-computed poses, not against the real arm. Straight lines are tested on a FakeLink with the mujoco engine only; there is no collision check.
- The base on the robot (`Ros2Link` base half, `/cmd_vel`, `/odom`, `/scan`): written and tested with a stand-in rclpy and the sim only. Unknown until
  the owner runs it: whether `/cmd_vel` is `Twist` or `TwistStamped`, the QoS, whether the swerve controller takes 0.1 m/s and 20 Hz commands as
  expected, the real `/scan` ray count, how much of the robot's own body the real lidars see below 0.4 m (it would trip the lidar stop), and that
  the 0.3 s command watchdog and the lidar stop work on hardware. If `/cmd_vel` is `TwistStamped`, `move_base` may report success while nothing
  moves: `BaseDrive` ends `succeeded` when nothing stopped it and only REPORTS `moved` from `/odom`: it does not fail a move whose odometry shows no progress (a check was not added: owner decision). The caps (0.1 m/s, 0.2 rad/s, 0.3 s, 0.4 m, the 60 deg sector) are the owner's
  decision recorded as `assumed`, not measured. In the sim the base is a kinematic body: no wheel slip, no swerve geometry, no inertia.
- The grippers: driven with the URDF-limit finger angles, which were never run on the SG2 (assumed, not measured). The buttons that need
  named poses were not run on the robot; `pick_ready` and `work_ready` were found by kinematics only; `init_arm` is untested too.
- The dashboard connections (section above): the topic names were given by the lead, not seen by this code; that the three camera and four state
  connections come up green on the robot, that `/compressed` is published under rmw_zenoh, that `cv_bridge` decodes the ZED/RealSense jpeg, and the
  QoS match with the publishers (reliable assumed). The Map tab of the real location still shows the sim's picture.
- The `ssh_sg2` alias and `run_robot` are the owner's private shell setup, read from saved copies: this repo never runs `ssh` or touches the robot PC.
- The remote E-STOP is broken at the time of writing and the robot has torque off: do not command it.

## Leader follow on the sim (job TS1)
The dashboard's Leader follow card (robot_teleop's `leader_follow` node: the follower arms copy the leader arms while a pedal, a spoken "go" or Start says go) was run end to end on the SG2 sim, never on the robot.
- `configs/tasks.py` TELEOP lists `leader_follow` ('Leader follow') after `leader`; robot_agent turns that into `/teleop/leader_follow/...` routes (mode, enable, disable, realign) and the card.
- How: start the SG2 sim in `aiworker_jazzy` (`sim/scripts/run_scene.sh start` with `ROBOT=ffw_sg2`, free ports, ROS domain 41 on loopback; never 8210 / 9010), then in robot_teleop inside the container `python3 -m tools.sim_follow --list` shows the scenarios.
  The node's command topics `/arm_l_controller/joint_trajectory` and `/arm_r_controller/joint_trajectory` are the ones the sim's bridge listens on (`tests/test_teleop_follow_entry.py` compares robot_teleop's profile with robot_body's contract). The real robot's names stay UNVERIFIED.
- Numbers, stop paths and findings (the sim's follower lags 0.4 to 0.8 s behind the command, host load can trigger the 0.2 s stale stop): robot_teleop `docs/follow_sim.md`.
- **Disarm and Stop end the follow (job FX).** The follow node publishes to the controllers, past the service's refusal of moves, so a Disarm at the service did not stop it. `configs/adapter.py` now has the hook
  `safety_status(node=None) -> {armed, stops}` (GET `/safety`, 1 s timeout; `{}` when the service has no such route or does not answer), which robot_agent's teleop bridge reads while a function marked `needs_armed` is on: `armed: false` or a
  rising `stops` sends `disable` to that function (sim: Disarm to the last follower command 0.017 to 0.095 s). `TELEOP` marks `leader_follow` with `needs_armed: True`, so robot_agent also refuses to start it (409) while
  the service is disarmed; the `leader` function (it only reads; the robot's own stack makes the follower copy it) is not marked and is never touched by this. The real robot's service was not touched: the same hook reads the real service's `/safety`, unverified there.
- Not run: the real pedal and microphone, the real controllers, the robot.
