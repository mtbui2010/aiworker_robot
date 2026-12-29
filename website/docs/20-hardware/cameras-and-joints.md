# Cameras, joints, grippers

**Level: Understand.** For whoever writes code or checks data. Read [Parts of the robot](parts.md) first.

**In one sentence:** every number about the cameras, joints, grippers and poses.

| I want to | Go to |
|---|---|
| subscribe to a camera | [Camera topics](#camera-topics) |
| turn a pixel into a point | [Camera mounts and frames](#camera-mounts-and-frames) |
| send a joint target | [Joint names and limits](#joint-names-and-limits) |
| move to a named pose | [Poses](#poses) |

!!! note "Where the numbers come from"
    **Robot** = read or measured on this robot. **URDF** = the robot description copied from the robot
    (`profile/ffw_sg2/`). **Vendor** = [ROBOTIS hardware page](https://ai.robotis.com/ai_worker/hardware_ai_worker.html), not
    checked here. **Assumed** = our choice, never measured. The commands on this page were not run while it was written.

For how to open a ROS 2 shell that reaches the robot, see [Before you check anything](parts.md#before-you-check-anything).

## Camera topics

<!-- no-code: only configuration backs this section, see the Config tab -->

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** a **topic** is the name you subscribe to. A wrong name gives silence, not an error.

    | Camera (dashboard name) | Topic | Message type |
    |---|---|---|
    | `head_cam` | `/zed/zed_node/rgb/image_rect_color/compressed` | `sensor_msgs/msg/CompressedImage` |
    | head, as recorded for training | `/zed/zed_node/left/image_rect_color/compressed` | `CompressedImage` |
    | `wrist_l_cam` | `/camera_left/camera_left/color/image_rect_raw/compressed` | `CompressedImage` |
    | `wrist_r_cam` | `/camera_right/camera_right/color/image_rect_raw/compressed` | `CompressedImage` |
    | `wrist_l_depth` | `/camera_left/camera_left/depth/image_rect_raw/compressed` | `CompressedImage` (16-bit PNG, mm) |
    | `wrist_r_depth` | `/camera_right/camera_right/depth/image_rect_raw/compressed` | `CompressedImage` (16-bit PNG, mm) |

    !!! warning "Two different head topics"
        The dashboard shows the ZED `rgb` image. The recorder and the trained policy use the ZED `left` image. Do not swap them.

    **Check:**

    ```bash
    ros2 topic list | grep -E "zed|camera_(left|right)"
    ros2 topic info /camera_left/camera_left/color/image_rect_raw/compressed -v
    ```

    Expected: the topics above, each with one publisher. `-v` also prints the delivery settings (QoS).

=== "Config"

    Read, not run.

    ```yaml title="aiworker_robot/configs/site_connections.yaml, lines 37-54" linenums="37"
    --8<-- "aiworker_robot/configs/site_connections.yaml:37:54"
    ```

## Camera resolution and rate

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** the size declared by a camera setting and the size of the saved frames are not the same here.

    | Value | Head | Each wrist | Source |
    |---|---|---|---|
    | Sensor maximum | 2208 x 1242 | 1280 x 720 | vendor |
    | Field of view (H x V) | 102 x 57 deg | 87 x 58 deg | vendor |
    | Depth range | 0.1 to 9 m | 7 to 50 cm | vendor |
    | Declared in the recorder profile | 1280 x 720, 15 fps | 640 x 480, 15 fps | `robot_teleop` profile, from ROBOTIS config |
    | **Frames actually stored in recorded episodes** | **672 x 376** | **424 x 240** | robot, 3 episodes read |
    | Frame rate in those 3 episodes | 20 to 30 Hz | 20 to 30 Hz | robot, frames / duration |
    | Wrist depth rate | no depth topic | about 18 Hz | robot topic list, 2026-12-08 |
    | Focal length fitted to real frames, pixels | 391.2 (at 672 wide) | 215.0 left, 224.4 right (at 424 wide) | `sim/handover/config.json` |

    The three episodes (recorded 2026-12-15, 12-17 and 12-23) ran at about 27.5, 20 and 30 Hz. So do not assume a fixed rate:
    read the timestamps.

    ```bash
    ros2 topic hz /zed/zed_node/left/image_rect_color/compressed
    ros2 topic hz /camera_left/camera_left/color/image_rect_raw/compressed
    ```

    | Symptom | Likely cause | Fix |
    |---|---|---|
    | rate much lower than usual | slow link or a busy robot computer | close other subscribers; do not record |
    | size differs from the table | the ROBOTIS camera config changed | check one saved frame before training |

=== "Real code"

    ```python linenums="21" title="aiworker_robot/skills/_vla_io.py, lines 21-24 (frame sizes)"
    --8<-- "aiworker_robot/skills/_vla_io.py:21:24"
    ```

## Camera rotation

=== "Idea"

    **Why:** the wrist pictures need a quarter turn before a policy sees them. The wrong direction gives an upside-down image.

    ![Recorded frames are resized, and wrist frames are turned, before the policy sees them](img/hw-image-prep.svg)

    | Where | Wrist turn | Status |
    |---|---|---|
    | Recorder `meta.json` and `robot_teleop` profile (`camera_rotate`) | 270 | from ROBOTIS; gave upside-down images on the 2026-12-14/15 data |
    | Export of the trained data, and `vla_bin` | 90 counter-clockwise | used for training |
    | Simulation config (`rotate_to_upright_deg`) | 270 | the simulator's own convention |
    | Head | none | |

    **Check by eye:** export one episode, open one wrist frame, and confirm the picture is the right way up before you train.
    When exporting with `robot_teleop`, the turn is set per camera, for example
    `python tools/export_lerobot.py ... --rotate wrist_l=90 --rotate wrist_r=90`.

=== "Real code"

    ```python title="aiworker_robot/skills/_vla_io.py, lines 21-26" linenums="21"
    --8<-- "aiworker_robot/skills/_vla_io.py:21:26"
    ```

    ```python linenums="54" title="aiworker_robot/skills/_vla_io.py, lines 54-64 (resize and turn)"
    --8<-- "aiworker_robot/skills/_vla_io.py:54:64"
    ```

## Camera mounts and frames

<!-- no-code: the mounts are in the URDF copy and `sim/handover/config.json`; no short excerpt covers them -->

**Why:** to turn a pixel into a point in front of the robot you need the pose of the camera. A **frame** is a coordinate
system attached to a part. `base_link` is the root: x forward, y left, z up.

![The frame tree from base_link to the camera frames](img/hw-frames.svg)

| Camera or sensor | Parent frame | Offset from parent, m (x, y, z) | Turn (roll, pitch, yaw), rad |
|---|---|---|---|
| `zed_camera_link` | `head_link2` | 0.0238, -0.0065, -0.0242 | 0, 0, 0 |
| left eye `zed_left_camera_frame` | `zed_camera_center` (+0.01325 up) | 0, 0.0315, 0 | 0, 0, 0 |
| `camera_left_link` | `arm_l_link7`, through a screw frame | screw 0.1082, -0.021, -0.0626; then 0.0109, 0.009, 0.021 | -1.5708, 1.6668, 0 |
| `camera_right_link` | `arm_r_link7`, through a screw frame | same as left | same as left |
| `lidar_l_link`, `lidar_r_link` | `base_link` | -0.1119, +-0.240, 0.3443 | yaw +-1.5708 |
| `imu_link` | `base_link` | -0.1464, 0, 0.26 | 0, 0, 0 |

All rows are from the URDF. The simulation found that the real cameras sit less than 1 cm and 3 degrees from these mounts
(head), and fits each wrist mount to real frames. The fitted values are in `sim/handover/config.json`.

Other frame facts (URDF):

| From | To | Offset, m |
|---|---|---|
| `base_link` | `arm_base_link` (lift at 0) | -0.0199, 0, 1.4316 |
| `arm_base_link` | shoulders (`arm_*_link1`) | y +-0.1045 |
| `arm_base_link` | `head_link1` | 0.0495, 0, 0.1021 |
| `arm_*_link7` | `end_effector_*_link` (the tool point) | 0, 0, -0.215 |

**Check:** `ros2 run tf2_ros tf2_echo base_link camera_left_link` should print a transform that changes when the arm moves
(Expected; which frames the robot publishes on `/tf` was not verified).

## Joint names and limits

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** code sends joints by name. A target outside a limit is refused and nothing is sent.

    `/joint_states` of the robot also lists the base joints and the three passive finger joints per hand. This repository
    commands 19 joints.

    | Joint | Lower | Upper | Lower, deg | Upper, deg | Vendor range, deg |
    |---|---|---|---|---|---|
    | `lift_joint` (m) | -0.5 | 0.0 | - | - | 0 to 500 mm |
    | `head_joint1` (pitch) | -0.2317 | 0.6951 | -13.3 | 39.8 | -50 to 30 |
    | `head_joint2` (yaw) | -0.35 | 0.35 | -20.1 | 20.1 | -20 to 20 |
    | `arm_l_joint1`, `arm_r_joint1` | -3.14 | 3.14 | -179.9 | 179.9 | -180 to 180 |
    | `arm_l_joint2` | 0.0 | 3.14 | 0 | 179.9 | -10 to 190 |
    | `arm_r_joint2` | -3.14 | 0.0 | -179.9 | 0 | -190 to 10 |
    | `arm_l_joint3`, `arm_r_joint3` | -3.14 | 3.14 | -179.9 | 179.9 | -180 to 180 |
    | `arm_l_joint4`, `arm_r_joint4` | -2.9361 | 1.0786 | -168.2 | 61.8 | -170 to 65 |
    | `arm_l_joint5`, `arm_r_joint5` | -3.14 | 3.14 | -179.9 | 179.9 | -180 to 180 |
    | `arm_l_joint6`, `arm_r_joint6` | -1.57 | 1.57 | -90 | 90 | -105 to 105 |
    | `arm_l_joint7` | -1.5804 | 1.8201 | -90.5 | 104.3 | -90 to 120 |
    | `arm_r_joint7` | -1.8201 | 1.5804 | -104.3 | 90.5 | -120 to 90 |
    | `gripper_l_joint1`, `gripper_r_joint1` | 0.0 | 1.1 | 0 | 63.0 | 0 to 107.6 mm |

    Lower and upper are in rad from the URDF copy, and are what this repository enforces. The vendor table is wider or
    different for several joints. Trust the URDF of your own robot.

    !!! note "Right arm mirrors the left"
        A mirrored right arm pose has the signs of joints 2, 3, 5 and 7 flipped. Joints 1, 4 and 6 keep their sign.

    The speed limits of this repository (our caps, not motor ratings): 0.5 rad/s per joint, 0.05 m/s for the lift. The URDF
    says 4.8 rad/s.

    ??? note "Details: state and action order for training data"
        16 numbers, in this order: `arm_l_joint1..7`, `gripper_l_joint1`, `arm_r_joint1..7`, `gripper_r_joint1` (rad). Lift and
        head are recorded apart, as `lift_joint`, `head_joint1`, `head_joint2`.

    **Check:** `ros2 topic echo /joint_states --once`, or `arm_joints::arm="left"` in the dashboard (degrees).

=== "Real code"

    ```python linenums="54" title="aiworker_robot/real/plan.py, lines 54-59 (a target outside a limit is refused)"
    --8<-- "aiworker_robot/real/plan.py:54:59"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="13" title="profile/ffw_sg2.yaml, lines 13-35 (one joint: the lift)"
    --8<-- "profile/ffw_sg2.yaml:13:35"
    ```

## Grippers: angles and widths

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** you command an angle, but you think in millimetres.

    Measured on the robot on 2026-12-09, empty grippers, one joint at a time in slow steps:

    | Gripper | Goals reached, rad | Result |
    |---|---|---|
    | left | 0.3, 0.6, 0.9, 1.0, 1.1, back to 0.005 | every goal succeeded |
    | right | 0.4, 0.8, 1.1, back to 0.005 | every goal succeeded |

    The **width was not measured with a ruler**. The repository converts angle to width on a straight line: 0 rad = 107.6 mm
    (vendor), 1.1 rad = 0 mm (URDF).

    | Angle, rad | Computed width, mm | Seen in the data or code |
    |---|---|---|
    | 0.005 | 107.1 | resting open angle (measured) |
    | 0.3 | 78.3 | below this counts as "open again" in `vla_bin` |
    | 0.534 | 55.4 | left gripper "closed" threshold of the policy code |
    | 0.615 | 47.4 | `half` button is 50 mm |
    | 0.72 | 37.2 | where the gripper stops when holding the test bottle |
    | 0.95 | 14.7 | past this without a firm hold = missed grasp (optional rule) |
    | 1.1 | 0 | fully closed |

    Widths are calculated from the angle, not measured.

    !!! note "Leader gripper offset"
        ROBOTIS adds 0.3 rad to the leader's gripper value. Closing on an object stops early, so the command and the measured
        angle then differ.

    **Check:** press `L close` then `L open` in the dashboard (the arm must be armed, hands away). Expected: the joint goes to
    about 1.1, then back near 0.

    | Symptom | Likely cause | Fix |
    |---|---|---|
    | `blocked: true` on close | an object, or a finger touching something | normal when holding |
    | angle stops near 0.72 with a bottle | the bottle stops the fingers | normal |

=== "Real code"

    ```python linenums="59" title="aiworker_robot/skills/grip.py, lines 59-64 (angle to width)"
    --8<-- "aiworker_robot/skills/grip.py:59:64"
    ```

## Poses

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** skills and buttons move the arms to named poses. There are **two places** that define them, and they differ.

    | Layer | File | Used when |
    |---|---|---|
    | Config layer (taught, degrees) | `aiworker_robot/configs/common/skill_configs.json`, `ARM_CONFIGS` | wins over the profile |
    | Site override | `configs/locations/<site>/skill_configs_override.json` | wins over common, key by key |
    | Profile default (rad) | `profile/ffw_sg2.yaml`, `poses` | when the config has no such pose |

    Left arm, joints 1 to 7, in degrees. The right arm is the mirror.

    | Pose | Config layer (effective) | Profile default | Used by |
    |---|---|---|---|
    | home | 0, 0, 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0, 0, 0 (`ready`) | robot startup pose |
    | ready | -0.9, 3.9, 8.5, -75.7, 9.3, -16.8, -19.2 | all zero | `init` button |
    | pick_ready | 17.9, 2.7, 10.1, -94.0, 11.3, -17.0, -20.0 | -9.3, 38.8, -39.3, -120.1, -70.5, 35.2, -70.9 | pick ready button |
    | work_ready | -42.6, 40.7, -73.7, -101.8, -23.3, 58.1, -73.3 | -42.6, 40.7, -73.7, -101.8, -23.3, 58.1, -73.3 | work ready button |
    | grasp_ready | -57.8, 37.1, -34.3, -100.7, 81.3, 46.1, 52.9 | -57.8, 37.1, -34.3, -100.7, 81.3, 46.1, 52.9 | pick stance |
    | pre_ready | 75.5, 27.4, 31.4, -140.9, 23.0, -4.8, -34.4 | not defined | start of the older policy data |
    | ready_back | 40.3, 2.0, 16.1, -126.6, 17.2, -1.0, -20.4 | not defined | start of the 12-23 demos |

    !!! warning "Watch the first move"
        A pose move is a straight line in joint space. **Collisions are not checked.** Press the button with a clear space and
        a way to cut power. The profile poses were found by calculation on the URDF and never run on the real arm.

    Tool point positions of the profile poses (left arm, `base_link`, lift at 0; computed, not measured):

    | Pose | x, y, z, m | Gripper approach |
    |---|---|---|
    | all zero | -0.02, 0.23, 0.58 | straight down |
    | pick_ready | 0.45, 0.20, 1.05 | 0.6 forward, 0.8 down |
    | work_ready | 0.40, 0.20, 0.95 | straight down |
    | grasp_ready (lift -0.5) | 0.62, 0.20, 0.90 (pad centre) | nearly horizontal (75 deg) |

    Head, lift and gripper names (config layer) are in the **Config** tab.

    The head angle for `down` is 35 degrees here and 30 degrees in the profile. The config layer is the newer, taught value.
    Which way is up or down was not checked on the real robot.

    **Teach your own pose:**

    1. Arm the robot and move the arm with the dashboard buttons.
    2. Read the angles with `arm_joints::arm="left"` (degrees, the unit `ARM_CONFIGS` uses).
    3. Put them in `ARM_CONFIGS.poses.<name>` through the dashboard's Global Configs, then Save.
    4. Press the button once and watch.

    Expected: a value outside a limit makes the skill refuse with the reason, and nothing moves.

=== "Real code"

    ```python linenums="86" title="aiworker_robot/skills/arm.py, lines 86-97 (pose name or angles)"
    --8<-- "aiworker_robot/skills/arm.py:86:97"
    ```

    ??? note "Details: the config-layer arm poses as stored"
        ```json title="aiworker_robot/configs/common/skill_configs.json, lines 38-181" linenums="38"
        --8<-- "aiworker_robot/configs/common/skill_configs.json:38:181"
        ```

    ??? note "Details: the profile poses as stored (radians)"
        ```yaml title="profile/ffw_sg2.yaml, lines 450-518" linenums="450"
        --8<-- "profile/ffw_sg2.yaml:450:518"
        ```

=== "Config"

    Read, not run.

    ```json title="aiworker_robot/configs/common/skill_configs.json, lines 182-205" linenums="182"
    --8<-- "aiworker_robot/configs/common/skill_configs.json:182:205"
    ```

## Start poses of the trained policy

=== "Idea"

    <!-- no-diagram: the tables and commands are the picture -->

    **Why:** `vla_bin` refuses to run from a pose it was not trained from.

    | Accepted start | Margin |
    |---|---|
    | the pre_ready range of the older data | 0.15 rad on every arm joint |
    | the single start pose of the 12-18 data | 0.15 rad |
    | `ready_back` | 0.15 rad |

    `pick_ready` is not in this list. Move to `ready_back` before a run with a model trained on the 12-23 demos.

=== "Real code"

    ```python title="aiworker_robot/skills/vla_bin.py, lines 58-64" linenums="58"
    --8<-- "aiworker_robot/skills/vla_bin.py:58:64"
    ```

    ```python linenums="94" title="aiworker_robot/skills/vla_bin.py, lines 94-114 (start pose check)"
    --8<-- "aiworker_robot/skills/vla_bin.py:94:114"
    ```

## What is not verified

<!-- no-code: a list of gaps -->

| Gap | How to fill it |
|---|---|
| Gripper width in mm at each angle | measure with a ruler or caliper |
| Real size and rate of the `rgb` head image on the dashboard | `ros2 topic echo` one message and decode it |
| Wrist mounts against the URDF, in mm | hand-eye calibration |
| Which `/tf` frames the robot publishes | `ros2 run tf2_tools view_frames` |
| Sign of head pitch and yaw on the real robot | move `head_joint1` a little and look |
| Profile poses on the real arm | run each once, slowly, with clear space |

## Sources and status

<!-- no-code: sources list -->

| Item | Status |
|---|---|
| Files read | `profile/ffw_sg2.yaml` and the URDF copy, `aiworker_robot/configs/site_connections.yaml`, `aiworker_robot/configs/common/skill_configs.json`, `aiworker_robot/skills/{_vla_io.py,vla_bin.py,arm.py,grip.py}`, `aiworker_robot/real/plan.py`, `sim/handover/config.json`; the ROBOTIS hardware page (vendor, not checked) |
| Not run | every command on this page; see [What is not verified](#what-is-not-verified) |
