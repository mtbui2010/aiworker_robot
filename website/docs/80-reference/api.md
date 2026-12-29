# The API for robot_agent

**Level: Use.** For anyone who calls the robot or connects a dashboard. Start the sim first: [Quick start](../10-quick-start/quick-start.md).

**In one sentence:** `make run SIM=mujoco` starts a **scene server** and the **robot_agent API**; the dashboard (robotapp) talks to the API.

| Find it fast | |
|---|---|
| Endpoints | [What the API shows](#what-the-api-shows) |
| Skill names | [The skills](#the-skills) |
| Buttons | [Shortcut buttons](#shortcut-buttons) |
| Cameras | [The camera path](#the-camera-path) |
| Sim HTTP routes | [The scene server door](#the-scene-server-door) |

| Server | Port | Job |
|---|---|---|
| robot_agent API | 21021 (`SIM=mujoco`), 21020 real robot | runs skills, serves the dashboard |
| scene server | 22021 mujoco, 22022 issac | renders cameras, answers `/scene`, moves the simulated robot |

The default robot is the FFW-SG2; `ROBOT=ffw_bg2` selects the BG2. For the SG2 the scene server is the motion service on the sim link (`--link mujoco`, DISARMED); for the BG2 it is `sim/scripts/scene_server.py`. The real robot is `make run` without `SIM` (`docs/real_robot.md`; not run against a robot for this page). The sim part was not run here.

## What the API shows

| Endpoint | Content | Source |
|---|---|---|
| `GET /skills` | the skills, listed below | `aiworker_robot/configs/skills_config.py` |
| `GET /connects` | the cameras, wrist depth and joint states (BG2 sim: 7 entries); SG2 sim: the real robot's list plus `overview` | `aiworker_robot/site.py`, `docs/api.md` |
| `POST /skill/<name>` | runs one skill with the JSON body as its parameters | `docs/api.md` (example with `look`) |

## The skills

`aiworker_robot/configs/manifest.yaml` describes each planner skill: its parameters, what must be true before it, what it changes and how to check it. The skill table has 29 names at this commit; `docs/api.md` still says 16.

| Skills | What they do | Needs |
|---|---|---|
| `scene_info` | scene name, cameras, graspable items | scene server |
| `look` (`camera`, default `head_cam`) | renders one camera, reports the image size only; the picture comes through the camera streams | scene server |
| `find` (`inputs=cube,cylinder`) | object centres: by the head camera and the `detector` AI card (visionserve) (declared by default; without it the skill answers "not configured"); no orientation | scene server |
| `arm_joints`, `arm_pose` | read 7 joint angles, or the tool pose | motion on |
| `movej`, `movel`, `movet` | move joints; move the tool on a straight line in the base or tool frame | motion on |
| `grip`, `lift`, `dlift`, `moveh` | gripper, lift height, lift by a step, head | motion on |
| `grip_state`, `lift_state`, `head_state` | read only: gripper openings, lift height, head angles | motion on |
| `init_arm` | everything to the `ready` pose; refused while a gripper holds something | motion on |
| `move_to` | names a place for a robot with no base; moves nothing | - |
| `pick`, `place` | pick up one object; put it on another object or at `x,y,z` | motion on |
| `grasp_succeed` | is something held? | motion on |
| `robot_disarm`, `robot_stop`, `robot_safety`, `robot_arm` (operator only) | arm state and safety | the motion service (`docs/real_robot.md`) |
| `move_base` | small relative moves of the swerve base | the motion service |
| `vla_bin`, `vla_bin_mix`, `vla_review` | run a trained policy, mark a run; in no manifest | ROS cameras |
| `navigate_to` | the Map tab's goal through Nav2; in no manifest | SG2 sim |

Units are degrees and metres. A skill never raises; it returns `isdone` and `msg`. `speed` is a fraction (0, 1] of the profile's speed cap. Sources: `docs/motion_skills.md`, `docs/pick_place.md`.

### Limits to know before you move

| Limit | Detail |
|---|---|
| Motion | on by default for `make run SIM=mujoco` (see [Quick start](../10-quick-start/quick-start.md)) |
| Stop | `POST /estop` (emergency stop, stays latched until cleared) and `POST /cancel` (`docs/api.md`) |
| Real robot | the motion service is a process of its own: a dead or hung API does **not** stop or disarm it (no heartbeat). `make terminate 21020 22020` stops both |
| Collisions | **no collision check** |
| Ready pose | `init_arm` and `movej ready` can push over what is on the workbench; the `pick_ready` pose is clear of the benches |
| "Holding" | judged from the gripper joint only: there is no force sensor |

### What the repo measured

A repo result (`docs/pick_place.md`, MuJoCo, through the API), not re-run here.

| Item | Result |
|---|---|
| cube, cylinder, both red cylinders, one blue box | picked and placed |
| the other blue box | needed a different target spot |
| 0.6 kg block | slides out of the fingers |
| `tote`, `load` | refused: wider than the gripper |

## Shortcut buttons

Default dashboard buttons, one set for the real robot and every sim. A button runs a fixed plan, such as `moveh::front`. This is the [step by step](https://mtbui2010.github.io/robot_agent/start/body/#mode-step) way of commanding the robot.

| Fact | Value |
|---|---|
| Files | `aiworker_robot/configs/common/buttons.json`, `button_groups.json` |
| Groups | Ready, Base, Head, Lift, Arm L, Arm R, Arm, Grip (plus the `vla_review` question group) |
| Task group | a sim adds none to the tracked set; a `--run-dir` copy does |
| Editing | a start writes only what is absent, so buttons you edit are kept |
| Needs | every button except `find cube` needs `MOTION=1` |

## The camera path

The cameras are ROS 2 `sensor_msgs/msg/CompressedImage` topics with the real robot's names. Without ROS they are polled over HTTP.

| Step | Who | What happens |
|---|---|---|
| 1 | scene server | renders the cameras |
| 2 | ROS 2 | publishes compressed images, 10 Hz, only while somebody subscribes |
| 3 | robot_agent API | subscribes through its connections |
| 4 | robotapp | shows live streams on `/ws/camera/<id>` |

### Scene server renders

One long-lived renderer per frame size (`CachedRenderer`, `sim/scripts/scene_loader.py`) draws a frame in about 1 ms instead of about 200 ms for a new renderer (a repo claim). The HTTP routes still make a renderer per request.

### Camera publisher

| Fact | Value |
|---|---|
| BG2 publisher | robot_body's `simros` bridge, `aiworker_robot/sim_ros.py`, names from `profile/ffw_bg2.yaml` |
| SG2 publisher | the motion service on the sim link |
| Head camera topic | `/zed/zed_node/rgb/image_rect_color/compressed` |
| Wrist topics | `/camera_left/camera_left/color/image_rect_raw/compressed`, and `camera_right` |
| Sim-only overview | `/sim_overview/color/image_rect_raw/compressed` |
| Removed | the old `/aiworker/<camera>/image_raw` topics |
| `ROS=0` | keeps the sim HTTP only |

### The API connections

`aiworker_robot/site.py` writes one connection per entry of `configs/site_connections.yaml`.

| Kind (`--camera-kind`) | Behaviour |
|---|---|
| `ros_topic` | a live stream |
| `http` | one frame per request (POST to the scene server); colour only |
| `auto` (default) | `ros_topic` if `rclpy` imports, else `http` |

### The dashboard

`/ws/camera/<id>` sends frames without a capture request. A colour frame is a JPEG of some tens of KB, so a BEST_EFFORT reader gets the full rate (`docs/api.md`; not re-measured here).

## The scene server door

Besides ROS, the scene server answers HTTP through `robot_body`'s `HttpDoor` (`docs/http_door.md`, `docs/motion_sim.md`, `docs/api.md`).

!!! note "This table is the BG2 sim (`SIM=issac` or `ROBOT=ffw_bg2`)"
    For the default SG2 the server on that port is the motion service: read with `GET /state`, move with `POST /command`
    (from the code, not run).

| Request | Reply |
|---|---|
| `GET /health` | `{"ok": true, "scene", "sim_time"}` |
| `GET /scene` | scene, robot, cameras, items with `mass_kg` and `pos` |
| `GET /snapshot.png?camera=<name>` | PNG, default camera `overview`; unknown camera 404 |
| `GET /rgbd?camera=<name>` | colour, depth and camera model of one instant; 404, 503, 501 (Isaac and the real robot) |
| `POST /camera/<name>` | `{"rgb": base64 JPEG, "width": 640, "height": 480}` |
| `GET /joint_states`, `GET /tool_pose` | joint positions, tool pose (motion on only) |
| `POST /move_joints`, `POST /move_cartesian` | move the robot (motion on only) |
| `POST /estop`, `POST /cancel` | emergency stop, cancel the running motion |

The door needs `robot_body` on the path (`ROBOT_BODY_DIR`). With motion on, the scene server binds `127.0.0.1` only.

## What is not there yet

| Gap | Detail |
|---|---|
| Real robot proof | `docs/real_robot.md`: nothing there was run against the robot |
| Vision | `find` needs the `detector` AI card and depth; it does not read the simulator's positions; the real robot has no scene routes yet |
| Isaac | `SIM=issac` keeps the BG2 and HTTP frames: [Containers and Isaac](../40-simulation/containers.md) |
| BG2 topics | the names are `assumed`: not measured on a BG2 |

## Sources and status

<!-- no-code: sources list -->

| Read | For |
|---|---|
| `docs/api.md`, `README.md`, `docs/real_robot.md` | ports, routes, limits |
| `aiworker_robot/configs/skills_config.py`, `real_pack.py`, `nav_pack.py`, `common/button_groups.json` | skills and buttons |
| `aiworker_robot/site.py`, `sim_ros.py`, `configs/site_connections.yaml`, `sim/scripts/run_scene.sh`, `scene_loader.py` | cameras |

**Not run:** any server, sim, robot or robotapp.
