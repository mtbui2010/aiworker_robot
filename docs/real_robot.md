# The real robot (ROBOTIS AI Worker FFW-SG2)

`make run|status|logs` WITHOUT `SIM` start, show and read the logs of the software that talks to the real robot from this PC.
Status of this page: written from the ROBOTIS documentation and from the commands saved for the lab robot; **nothing here has been run
against the robot** (see "What is NOT verified").

!!! danger "Safety first"
    - Starting `make run` never moves the robot: the motion service starts **DISARMED** and refuses every move until a person
      presses **Arm** (`robot_arm::`). Bringing the robot up with `run_robot` (on the robot) is another matter: ROBOTIS says
      "Starting robot bringup will cause the robot to move" (Bringup Guide).
    - The robot's physical remote E-STOP was reported broken and its torque was OFF when this was written. Do not arm until a working
      way to cut power is within reach.
    - **One controller at a time**: Physical AI Manager (the ROBOTIS recorder UI) and this repo's dashboard must never both drive the
      robot. There is no code that arbitrates it: it is a rule for the people. The dashboard shows it on the `Safety` group.

## What runs where

```
PC 192.168.6.10/24 ---- LAN cable ---- robot 192.168.6.2 (ai_worker container, Zenoh router tcp/192.168.6.2:7447)
 container aiworker_jazzy (host network)
   python -m aiworker_robot.real  127.0.0.1:9010   the motion service (ROS 2 to the robot), DISARMED at start
   python -m aiworker_robot.serve 8210             robot_agent API, AIWORKER_SCENE_URL=http://127.0.0.1:9010,
                                                   AIWORKER_PROFILE=ffw_sg2, dashboard buttons of the real robot
```

The skills do not change: they reach the robot only through `aiworker_robot/skills/_motion_client.py` (HTTP to `AIWORKER_SCENE_URL`).
The real service speaks the same protocol as the sim's scene server, backed by ROS 2, plus `GET /safety`, `POST /arm`, `/disarm`, `/stop`.
Scope: read state; arms (movej, movel, movet), lift, head, gripper. Not the swerve base, not find/pick/place.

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

On the make line they can be overridden: `REAL_ZENOH_ENDPOINT=tcp/<ip>:7447`, `REAL_DOMAIN_ID=<n>`, `REAL_PROFILE=...`, `REAL_SERVICE_PORT=<n>`.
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
4. **PC, software.** `make run` (no `SIM`): the container script starts the motion service (DISARMED), then the API; the last line is
   `RUNNING aiworker real: API http://127.0.0.1:8210, scene http://127.0.0.1:9010, ...`.
5. **Look before touching.** `make status` prints both servers and the safety state (`armed: false`). In the container,
   `ros2 topic echo /joint_states` should show messages (ROBOTIS guide, section 5; `ros2 daemon stop` first after a change of settings).
   The dashboard's `Safety` group has `robot_safety::` (read-only status).
6. **Arm.** Only when Physical AI Manager is NOT driving the robot and a way to cut power is within reach: `Arm` (`robot_arm::`), then small moves.
7. **Finish.** `Disarm`, then `make terminate 8210 9010` (also what the RUNNING line prints). `make logs` shows the two logs
   (`sim/out/real_service_9010.log`, `sim/out/real_api_8210.log` in the container). Stop the robot software on the robot with Ctrl+C or `stop_robot`.

## Arm, Disarm, Stop (dashboard group `Safety`)

| Button | Skill | What it means |
|---|---|---|
| Arm | `robot_arm::` | allow moves; refused while the E-STOP is latched or the joint states are stale |
| Disarm | `robot_disarm::` | refuse every move again |
| STOP | `robot_stop::` | cancel the running goal and hold |
| Safety status | `robot_safety::` | read-only: armed, estopped, stale, link, step limit, speed limit |

Rules of the service (the contract of this work; the service itself is `aiworker_robot/real/`, another part of the repo): it starts disarmed;
every move is refused while disarmed; each command is clipped per step (default 0.1 rad per joint, 0.02 m for the lift) and is slow (duration
from a maximum joint speed, default 0.3 rad/s); stale `/joint_states` (more than 1 s) or a lost link disarms and cancels; an E-STOP latch
follows robot_body and never clears by itself.

## Dashboard buttons

`aiworker_robot/configs/buttons_real.json` and `button_groups_real.json` are the real robot's defaults: the `Safety` group first (its name
carries the warning "use Physical AI Manager or this UI, one at a time, never both"), then the sim's motion buttons; the scene tasks
(find, pick, place) are left out. `run_real.sh` sets `AIWORKER_REAL_ROBOT=1` for its API, and `aiworker_robot/site.py` then writes these files
into a NEW run folder (`sim/out/real_api_8210`); a folder that already has button files keeps them (they are the user's edits). The sim's
`buttons.json` is unchanged, so the sim never shows the Safety group.

## What is NOT verified

- No part of this was run against the robot, and no `make run` of the real robot was run at all: the tests are dry runs with `DOCKER=echo`
  and read the scripts as text.
- `aiworker_robot.real` (the service) and the four safety skills belong to another work stream; `run_real.sh` calls the documented command line
  `python -m aiworker_robot.real --host 127.0.0.1 --port 9010 --profile ffw_sg2` and stops with a clear line if the module is absent.
- Whether `aiworker_jazzy` has `rmw_zenoh_cpp` (it did not when this was written) and whether `aiworker_venv` sees `rclpy` there.
- That the PC at `192.168.6.10` reaches `tcp/192.168.6.2:7447` from inside the container (host network is the design, not a measurement).
- The camera connections: they are the sim's (`/aiworker/<camera>/image_raw`) and show nothing from the real cameras.
- The `ssh_sg2` alias and `run_robot` are the owner's private shell setup, read from saved copies: this repo never runs `ssh` or touches the robot PC.
- The sim's motion buttons that depend on named poses (`ready`, `pick_ready`, `init`) need those poses in the SG2 profile.
