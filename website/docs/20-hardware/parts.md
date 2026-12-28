# Parts of the robot

**Level: Use.** For whoever checks the hardware. Read [Controls and safety](safety.md) before powering anything.

**In one sentence:** every part of the FFW-SG2 (the ROBOTIS AI Worker with a swerve base), what it is for, what drives
it, and how to check that it is alive.

!!! note "What was checked"
    None of the commands on this page were run while it was written. Each check says "Expected:" when the text comes from
    the code and not from a log. Vendor facts come from the
    [ROBOTIS AI Worker hardware page](https://ai.robotis.com/ai_worker/hardware_ai_worker.html) and were not checked on this
    robot. Photos are not shown; use the vendor page for them.

| Word | Meaning |
|---|---|
| joint | one motor axis |
| topic | a named ROS 2 data stream |
| controller | the ROS 2 program that takes a target and moves motors |
| follower | the robot's own two arms |
| leader | the arms a person wears to move the follower |
| Zenoh | the network layer ROS 2 uses between the robot and your PC |

## The whole robot

<!-- no-code: an overview; each part's code is in its own section -->

![Your PC talks to the robot computer, which drives controllers, which move the parts](img/hw-drive-map.svg)

| Part | Count and size | What it is for | Driven by | Source |
|---|---|---|---|---|
| Body and base | 604 x 602 x 1623 mm, 90 kg | carries everything | not driven | vendor |
| Lift | 1 joint, 0 to 500 mm | raises and lowers the shoulders, arms and head | `lift_controller` | URDF, vendor |
| Arms | 2 x 7 joints, reach 641 mm to wrist, 3 kg nominal per arm | manipulation | `arm_l_controller`, `arm_r_controller` | vendor |
| Grippers | 2 x RH-P12-RN, 1 joint, 0 to 107.6 mm | holding objects | 8th joint of each arm controller | URDF, vendor |
| Head | 2 joints (pitch, yaw) | aims the head camera | `head_controller` | URDF |
| Mobile base | swerve drive, 3 wheels, each steers and drives | driving | swerve controller, `/cmd_vel` | URDF |
| Lidars | 2 x LakiBeam 1 (2D) | obstacles, mapping | publish `/scan` | vendor, ROBOTIS code |
| Cameras | 1 head, 2 wrist | seeing | publish image topics | vendor, robot topic list |
| IMU | frame `imu_link` | body motion | topic: not verified | URDF |
| Onboard computer | NVIDIA Jetson AGX Orin 32GB | runs the robot software | - | vendor |
| Leader arms | FFW-LG2, 3 kg | teaching by demonstration | read only | vendor |
| Foot pedal | USB, sends one key | "follow now" switch | read only | `robot_teleop` |

The "URDF" is the robot description file (links, joints, limits). This repository keeps a copy read from the robot:
`profile/ffw_sg2/ffw_sg2_follower.urdf`.

## Before you check anything

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** every check below needs the robot powered, its software up, and a ROS 2 shell that reaches it.

    | Step | Where | Read |
    |---|---|---|
    | Power on safely, have a way to cut power | robot | [First power-on](first-power-on.md), [Controls and safety](safety.md) |
    | Cable and addresses | PC and robot | [Computers and network](computers.md) |
    | Start the robot software | robot computer | [Computers and network](computers.md) |

    !!! danger "Powering up moves the robot"
        ROBOTIS states that starting the robot bringup causes the robot to move. Keep people and objects away. Keep the robot
        network private and always have a way to cut power.

    Open a ROS 2 shell on your PC. Here it runs inside the container `aiworker_jazzy` (made by `make container-up`):

    ```bash
    docker exec -it aiworker_jazzy bash
    source /opt/ros/jazzy/setup.bash
    export RMW_IMPLEMENTATION=rmw_zenoh_cpp
    export ROS_DOMAIN_ID=30
    export ZENOH_CONFIG_OVERRIDE='transport/shared_memory/enabled=false;mode="client";connect/endpoints=["tcp/<robot-ip>:7447"]'
    ros2 daemon stop
    ros2 topic list
    ```

    - **You should see** (Expected): `/joint_states`, `/odom`, `/scan`, `/zed/...`, `/camera_left/...`, `/camera_right/...`,
      and the four controller topics.
    - **Check:** `ros2 topic hz /joint_states` settles near 100 Hz (the rate read from the robot on 2026-12-08). Stop with Ctrl+C.

    | Symptom | Likely cause | Fix |
    |---|---|---|
    | only `/rosout`, `/parameter_events` | wrong domain id, router address, or robot software down | check the three `export` lines; start the robot software |
    | stale list after changing settings | the `ros2` daemon kept the old settings | `ros2 daemon stop` |
    | `rmw_zenoh_cpp` not found | the container image lacks the package | rebuild the image (package `ros-jazzy-rmw-zenoh-cpp`) |
    | logs say a timestamp "exceeding delta" | robot clock and PC clock differ by more than 500 ms, so Zenoh drops data | set the clocks, restart the Zenoh router |
    | `OS error 12` at start | shared memory in the container | keep `shared_memory/enabled=false` as above |

=== "Real code"

    ```make linenums="24" title="mk/real.mk, lines 24-26 (profile, middleware, domain)"
    --8<-- "mk/real.mk:24:26"
    ```

## Body, lift and head

<!-- no-code: only configuration backs this section, see the Config tab -->

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** the lift and head decide what the arms can reach and what the head camera sees.

    | Item | Lift | Head pitch | Head yaw |
    |---|---|---|---|
    | Joint | `lift_joint` | `head_joint1` | `head_joint2` |
    | Range in the URDF copy | -0.5 to 0.0 m (0 = top) | -0.2317 to 0.6951 rad | -0.35 to 0.35 rad |
    | Controller | `lift_controller` | `head_controller` | `head_controller` |
    | Motor (vendor) | DYNAMIXEL-Y | DYNAMIXEL-X | DYNAMIXEL-X |

    **Alive check (read only):**

    ```bash
    ros2 topic echo /joint_states --once
    ros2 control list_controllers      # run this one on the robot computer
    ```

    - **You should see** (Expected): `lift_joint`, `head_joint1`, `head_joint2` in `name`, with numbers in `position`; the
      controllers listed as `active`.
    - **Check by moving** (dashboard, after **Arm**): `Head` -> `left`, then `front`; `Lift` -> `down` (5 cm), then `highest`.

    | Symptom | Likely cause | Fix |
    |---|---|---|
    | `lift up` is refused | the lift is already at its top (0 m) | move down first |
    | head or lift moves on its own | the leader's joystick is wired to them (see "Leader arms" below) | switch the joystick off: `make pedal-run` in `robot_teleop` |
    | every move refused "disarmed" | the motion service starts disarmed | press **Arm** only when it is safe ([Controls and safety](safety.md)) |

=== "Config"

    Read, not run.

    ```yaml linenums="682" title="profile/ffw_sg2.yaml, lines 682-704 (head and lift facts)"
    --8<-- "profile/ffw_sg2.yaml:682:704"
    ```

## Arms and joints

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** the two 7-joint arms do the work. Each arm controller also owns that arm's gripper joint.

    | Joint | Name (vendor) | Motor (vendor) |
    |---|---|---|
    | `arm_*_joint1` | shoulder pitch | DYNAMIXEL-Y |
    | `arm_*_joint2` | shoulder roll | DYNAMIXEL-Y |
    | `arm_*_joint3` | shoulder yaw | DYNAMIXEL-Y |
    | `arm_*_joint4` | elbow | DYNAMIXEL-Y |
    | `arm_*_joint5` | wrist yaw | DYNAMIXEL-Y |
    | `arm_*_joint6` | wrist pitch | DYNAMIXEL-Y |
    | `arm_*_joint7` | wrist roll | DYNAMIXEL-P |

    `l` is the robot's left arm, `r` its right arm. Limits and poses are on [Cameras, joints, grippers](cameras-and-joints.md).
    Motors talk to the robot computer over RS-485 at 4 Mbps (vendor).

    The controller list this repository uses is in the **Config** tab.

    **Alive check (read only):**

    ```bash
    ros2 action list | grep follow_joint_trajectory
    ```

    - **You should see** (Expected): `/arm_l_controller/follow_joint_trajectory`, `/arm_r_controller/...`,
      `/head_controller/...`, `/lift_controller/...`.
    - **Check:** in the dashboard, `arm_joints::arm="left"` prints seven angles in radians. It moves nothing.

    | Symptom | Likely cause | Fix |
    |---|---|---|
    | an action is missing | the controller did not start | read the bringup terminal on the robot computer |
    | a move answers `busy` | that controller still runs a goal | wait, or press **STOP** |
    | a move is `aborted`, "stopped short" | something blocks the arm, or a limit | look at the robot; do not repeat blindly |

=== "Real code"

    ```python linenums="26" title="aiworker_robot/real/ros2_link.py, lines 26-49 (action name and trajectory checks)"
    --8<-- "aiworker_robot/real/ros2_link.py:26:49"
    ```

=== "Config"

    Read, not run.

    ```yaml title="aiworker_robot/real/controllers.yaml, lines 9-20" linenums="9"
    --8<-- "aiworker_robot/real/controllers.yaml:9:20"
    ```

## Grippers

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** RH-P12-RN is a two-finger, one-motor hand. Its passive finger joints let it wrap around an object (vendor: 500 g,
    5 kg payload, replaceable fingertips).

    | Item | Value |
    |---|---|
    | Commanded joint | `gripper_l_joint1`, `gripper_r_joint1` (finger joints 2 to 4 follow it) |
    | Open / closed | 0 rad / 1.1 rad (measured reachable, [details](cameras-and-joints.md#grippers-angles-and-widths)) |
    | Controller | the arm controller of the same side |

    **Alive check:** read the joint in `/joint_states`. Expected: about 0.005 rad when open (measured on 2026-12-09).

    | Symptom | Likely cause | Fix |
    |---|---|---|
    | a close stops before 1.1 rad | an object is between the fingers | normal; the result says `blocked` |
    | a grip command is refused "assumed" | an older profile without `sourced` finger angles | update the checkout; see `profile/ffw_sg2.yaml` |

=== "Real code"

    ```python linenums="417" title="aiworker_robot/real/api.py, lines 417-427 (no assumed finger angle on hardware)"
    --8<-- "aiworker_robot/real/api.py:417:427"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="662" title="profile/ffw_sg2.yaml, lines 662-680 (gripper facts)"
    --8<-- "profile/ffw_sg2.yaml:662:680"
    ```

## Mobile base and lidar

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** the base moves the robot. The two lidars give the distance to things around it.

    | Item | Value | Source |
    |---|---|---|
    | Wheels | left, right, rear; each with a steer and a drive joint | URDF |
    | Top speed | 1.5 m/s | vendor |
    | Speed cap of this repository | 0.1 m/s, 0.2 rad/s (our decision, not measured) | `profile/ffw_sg2.yaml` |
    | Command topic | `/cmd_vel` (`Twist` or `TwistStamped`: not verified) | code |
    | Odometry | `/odom` | robot topic list |
    | Lidar | LakiBeam 1 x 2, 270 deg each, up to 25 m, +-2 cm, Ethernet | vendor |
    | Lidar mounts in `base_link` | x -0.112 m, y +0.240 / -0.240 m, z 0.344 m | URDF |
    | Merged scan | `/scan`, frame `base_link`, -180 to 180 deg, 0.375 deg step, 0.05 to 20 m | ROBOTIS code |

    **Alive check (read only):**

    ```bash
    ros2 topic hz /scan
    ros2 topic echo /odom --once
    ros2 topic info /cmd_vel -v        # who publishes and what type it is
    ```

    - **You should see** (Expected): `/scan` at about 30 Hz (the configured lidar rate, not measured), one odometry message.
    - **Check:** `ros2 topic echo /scan --once` shows `frame_id: base_link`.

    !!! warning "Not run on this robot"
        The base code of this repository was tested only in simulation. Only one program may publish `/cmd_vel` at a time.

    | Symptom | Likely cause | Fix |
    |---|---|---|
    | no `/scan` | a lidar or the merger node is down | read the bringup terminal; ping `<lidar-ip>` from the robot computer |
    | base move refused, lidar stop | something is inside 0.4 m, maybe the robot's own body | look at `/scan` standing still |
    | base move says done, robot still | `/cmd_vel` type does not match | check `ros2 topic info /cmd_vel -v` |

=== "Real code"

    ```python linenums="87" title="aiworker_robot/real/link.py, lines 87-93 (a base command is checked)"
    --8<-- "aiworker_robot/real/link.py:87:93"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="712" title="profile/ffw_sg2.yaml, lines 712-728 (base limits)"
    --8<-- "profile/ffw_sg2.yaml:712:728"
    ```

    ```yaml linenums="738" title="profile/ffw_sg2.yaml, lines 738-741 (merged scan)"
    --8<-- "profile/ffw_sg2.yaml:738:741"
    ```

## Cameras

<!-- no-code: only configuration backs this section, see the Config tab -->

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** the head camera sees the scene; the wrist cameras see the grasp.

    | Camera | Model (vendor) | Where | Depth on the robot |
    |---|---|---|---|
    | head | Stereolabs ZED Mini (stereo, with IMU) | head | no depth topic was in the topic list |
    | wrist left, right | Intel RealSense D405 | next to each gripper | yes, about 18 Hz |

    Topics, sizes, rates and rotation: [Cameras, joints, grippers](cameras-and-joints.md).

    **Alive check:**

    ```bash
    ros2 topic hz /zed/zed_node/rgb/image_rect_color/compressed
    ros2 topic hz /camera_left/camera_left/color/image_rect_raw/compressed
    ros2 topic hz /camera_right/camera_right/color/image_rect_raw/compressed
    ```

    Expected: a steady rate on all three. In the dashboard, the three camera connections are green.

    | Symptom | Likely cause | Fix |
    |---|---|---|
    | one topic silent | that camera or its USB cable | reseat the cable, restart the robot software |
    | topic has a rate, dashboard is red | the publisher is best-effort, the dashboard subscribes reliably | known limit; check with `ros2 topic info -v` |

=== "Config"

    Read, not run.

    ```yaml linenums="521" title="profile/ffw_sg2.yaml, lines 521-545 (the three cameras)"
    --8<-- "profile/ffw_sg2.yaml:521:545"
    ```

## Onboard computer

<!-- no-code: vendor hardware and software, not in this repository -->

**Why:** it runs ROS 2, the motor controllers and the cameras. Your PC only sends requests and shows pictures.

| Item | Value | Source |
|---|---|---|
| Computer | NVIDIA Jetson AGX Orin 32GB | vendor |
| Operating system | Ubuntu 22.04 | this repository's notes |
| ROS 2 | Jazzy, inside the Docker container `ai_worker` | this repository's notes |
| Robot software | ROBOTIS `ai_worker`; 2.2.8 on 2026-12-09 | measurement note |
| Internal router | TP-Link AC1200 | vendor |
| Host interface | Ethernet, up to 100 Mbps | vendor |

**Alive check:** `ping -c 1 <robot-ip>`, then `ssh <user>@<robot-ip>` and `docker ps`. Expected: `ai_worker` is listed as up.

| Symptom | Likely cause | Fix |
|---|---|---|
| no ping | power, cable, or your PC is not in the robot's subnet | see [Computers and network](computers.md) |
| ping works, no topics | the bringup or the Zenoh router is not running | start them on the robot computer |

## Power

<!-- no-code: vendor facts only -->

**Why:** you must know how to cut power before anything moves.

| Item | Value (vendor) |
|---|---|
| Battery (SG2) | 25 V, 80 Ah (2040 Wh) |
| In the box | 2 robot power supplies (SMPS), 1 leader power supply, 1 E-stop remote, 1 USB cable |
| Ambient temperature | 0 to 40 C |

Charging steps, battery state topic and runtime: **not verified**. Follow ROBOTIS' manual.

## Leader arms

<!-- no-code: ROBOTIS software, not in this repository -->

**Why:** a person moves the leader arms and the robot arms copy them. This is how demonstrations are recorded.

![Leader arms and pedal reach the follow node, which commands the robot arms](img/hw-leader-path.svg)

| Item | Value | Source |
|---|---|---|
| Model | FFW-LG2: 7 joints and 1 gripper per arm, plus a 3-axis joystick per side | vendor |
| Actuators | DYNAMIXEL-X, TTL at 4 Mbps | vendor |
| Connection | USB into the robot computer, `/dev/left_leader` and `/dev/right_leader` | ROBOTIS docs |
| Joint states | `/leader/joint_states`, 100 Hz | read from the robot 2026-12-09 |
| Joysticks | move head and lift through `/leader/joystick_controller_left` and `_right` topics | read from the robot 2026-12-11 |

Start it on the robot computer (vendor commands):

```bash
ros2 launch ffw_bringup ffw_sg2_ai.launch.py          # follower, then the leader 30 s later
# or, when the follower already runs:
ros2 launch ffw_bringup ffw_lg2_leader_ai.launch.py
```

**Alive check:** `ros2 topic hz /leader/joint_states`. Expected: about 100 Hz. Move one leader joint and see its number change
with `ros2 topic echo /leader/joint_states`.

!!! danger "The robot can copy the leader by itself"
    In ROBOTIS' own mode, holding both gripper triggers for 2 seconds toggles "the follower copies the leader". Do not do
    that while another program commands the arms.

| Symptom | Likely cause | Fix |
|---|---|---|
| no `/leader/joint_states` | USB cable or the leader is not launched | check `ls /dev/left_leader /dev/right_leader`, relaunch |
| left joints 3 and 5 read about 3.04 rad at rest | seen in an audit log, cause not explained | check with `make leader-audit` before following |

## Foot pedal

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** the arms follow the leader only while the pedal is held. Releasing it stops the follow.

    The pedal is a USB keyboard. It plugs into **your PC**, not the robot. A small program reads it and passes the key to the
    container. The code is in the sibling repository `robot_teleop`.

    ```bash
    cd <workdir>/robot_teleop
    make pedal-run       # starts the programs; nothing moves
    make pedal-status    # expected: bridge, source and follow "running"
    make pedal-enable    # asks first; then the arms move only while the pedal is held
    make pedal-disable   # stop following
    ```

    **Alive check without moving:** `scripts/teleop.sh pedal check` prints `down` / `up` as you press the pedal.

    | Symptom | Likely cause | Fix |
    |---|---|---|
    | no `down` / `up` | user cannot read `/dev/input`, or wrong device | add your user to group `input`, log in again |
    | another key name appears | the pedal is programmed with a different key | set `key:` in your machine profile file |
    | "no data from the leader arms" | leader not launched or unplugged | see "Leader arms" |
    | follow switches itself off | the motion service is not armed | press **Arm**, run `make pedal-enable` again |

    Pedal model and the key it was programmed with: **not verified** for your pedal. The default in the profile (`KEY_F13`) is
    an assumption.

=== "Real code"

    ```make title="robot_teleop/Makefile, lines 78-85 (pasted)"
    pedal-run: ## stop, then start the pedal bridge (PC) + pedal source + follow node (CONTAINER); nothing moves until pedal-enable (HEADLIFT=1 allows head/lift jog)
    	./scripts/pedal_follow.sh run

    pedal-stop: ## disable following and stop the bridge, the pedal source and the follow node
    	./scripts/pedal_follow.sh stop

    pedal-enable: ## ask once, run pedal-run again with HEADLIFT/MIRROR (RERUN=0: only if stale; AUDIT=1: log each dashboard Record), then follow the leader WHILE THE PEDAL IS HELD (moves the robot: stand next to it)
    	./scripts/pedal_follow.sh enable
    ```

## What is not verified

<!-- no-code: a list of gaps -->

| Gap | Who can fill it |
|---|---|
| Charging procedure, battery state topic, runtime | owner, ROBOTIS manual |
| IMU topic name | `ros2 topic list` on the robot |
| Exact pedal model | owner |
| Lidar `/scan` rate and ray count on the real robot | `ros2 topic hz /scan` |
| Wiring between parts (connectors, fuses, voltages inside the robot) | ROBOTIS service documentation |

## Sources and status

<!-- no-code: sources list -->

| Item | Status |
|---|---|
| Files read | `mk/real.mk`, `profile/ffw_sg2.yaml`, `aiworker_robot/real/{controllers.yaml,ros2_link.py,api.py,link.py}`; `robot_teleop/Makefile` (pasted); the URDF copy; the ROBOTIS hardware page (vendor, not checked) |
| Not run | every command on this page; vendor facts were not checked on this robot |
