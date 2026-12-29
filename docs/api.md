# The robot_agent API of the AI Worker sim

`make run SIM=mujoco` starts two servers in the container: the MuJoCo **scene server** (`SCENE_PORT`, 22021 mujoco / 22022 issac) and the
**robot_agent API** (`PORT`, 21021 for SIM=mujoco, both distros; SIM=issac 21022; the real robot 21020). The API is what the dashboard (robotapp) talks to; the scene server
renders the cameras and answers `/scene`.

```
dashboard --> API :21021 (python -m aiworker_robot.serve)  --skills (docs below)--> scene server :22021
dashboard <-- /ws/camera  <-- API <-- ROS 2 topics of the real robot's names (compressed, 10 Hz) <-- scene server :22021
                                      (fallback without rclpy: API --POST /camera/<name> (connection type http)--> scene server)
```

## Connect the dashboard

In robotapp add the robot `http://localhost:21021` (SIM=mujoco, humble or jazzy). It then shows:

- 16 skills (`GET /skills`; `configs/manifest.yaml` declares each one):

  | Skills | Needs |
  |---|---|
  | `scene_info`, `look` (parameter `camera`, default `head_cam`) | the scene server |
  | `find` (by camera and the `detector` AI card; without the card "not configured"; docs/pick_place.md) | the scene server, the `detector` AI card's server |
  | `arm_joints`, `arm_pose`, `movej`, `movel`, `movet`, `grip`, `lift`, `dlift`, `moveh`, `init_arm` (docs/motion_skills.md) | `MOTION=1` (docs/motion_sim.md) |
  | `pick`, `place`, `grasp_succeed` (docs/pick_place.md) | `MOTION=1` |
  | `robot_disarm`, `robot_stop`, `robot_safety`, and the operator-only `robot_arm` (docs/real_robot.md) | the real robot service only; the sim's scene server has no such routes |
- 7 connections (`GET /connects`, job AB): the four cameras `head_cam`, `wrist_l_cam`, `wrist_r_cam`, `overview` (the robot seen from outside), the two
  wrist depth tiles `wrist_l_depth`, `wrist_r_depth` and `joint_states`. They are `ros_topic` connections (the same shape as the SG2 sim's) on the REAL-LIKE
  topic names, not the old `/aiworker/<camera>/image_raw` (removed): `/zed/zed_node/rgb/image_rect_color/compressed`,
  `/camera_left|right/camera_left|right/color/image_rect_raw/compressed`, `/camera_left|right/.../depth/image_rect_raw/compressed`, `/joint_states`, and the
  sim-only `/sim_overview/color/image_rect_raw/compressed` (`sensor_msgs/msg/CompressedImage`, JPEG; depth a 16-bit PNG in millimetres). The BG2 has no
  measured topic list, so these are the SG2's names (same ROBOTIS stack), every one `assumed` ("not measured on a BG2"); it has no base, so no `/odom`, `/scan`
  or `/tf`. The scene server publishes them through robot_body's `simros` bridge on its own RobotAPI (`aiworker_robot/sim_ros.py`), only while
  somebody subscribes; the names are declared once in `profile/ffw_bg2.yaml` (`cameras`, `contract`), the dashboard list in the `bg2_sim` location of
  `aiworker_robot/configs/site_connections.yaml`, and `tests/test_bg2_ros_contract.py` keeps the two equal. It also takes the four controllers'
  `/<controller>/joint_trajectory` (the joint targets, with `MOTION=1` only: a background scene refuses them) and sends `/estop/state`.
  Details, switch and isolation: docs/real_robot.md "The BG2 sim publishes ROS".
- Both sides need ROS: the scene server and the API run with `/opt/ros/<ROS_DISTRO>/setup.bash` sourced and the release's
  `ROS_DOMAIN_ID` (humble 51) and `RMW_IMPLEMENTATION` from `sim/docker/ros/<ROS_DISTRO>.env`; `run_scene.sh` does that for both
  (`ROS_SETUP` names another setup file; the caller's `ROS_DOMAIN_ID` wins). Without rclpy the scene server starts as before
  (HTTP routes only, the line `ROS: off (rclpy missing)`) and the API falls back to the `http` cameras (the four scene cameras, polled)
  (`--camera-kind auto`, the default; `ros_topic` without rclpy is an error; `http` forces the old shape: one POST to
  `http://127.0.0.1:<SCENE_PORT>/camera/<name>` per capture, `rgb` base64 JPEG in the answer, needs the `http-camera` branch of
  robot_agent for `is_camera`).
- Frames: a colour frame is a JPEG (some tens of KB), no longer the 921 KB raw Image of the old topic, so a BEST_EFFORT reader (`ros2 topic hz`) now gets the
  full rate too (numbers in docs/real_robot.md "The BG2 sim publishes ROS"). The HTTP routes still make a renderer per request, exactly as before.

Connections you add or edit in the dashboard (AI cards, other AI servers) and `ai_cards.json` stay across API starts: only the seven entries above are written anew
(`aiworker_robot/site.py`). A damaged `connections.json` stops the start and is left as it is.

## RGB-D: `GET /rgbd?camera=<name>` (scene server)

Colour, depth and camera model of **one** simulation instant (default `head_cam`; every camera of `/scene`):

```
{"camera": "head_cam", "width": 640, "height": 480, "sim_time": 12.34, "frame": "base_link",
 "rgb": "<base64 JPEG>",
 "depth": {"encoding": "zlib+float32le", "unit": "m", "data": "<base64>"},
 "intrinsics": {"fx": 415.69, "fy": 415.69, "cx": 319.5, "cy": 239.5},
 "camera_pose": {"pos": [x, y, z], "rot": [[..], [..], [..]]}}
```

- depth: row-major, top row first, metres along the optical axis (not along the ray); 0 = nothing there (sky).
- pixel: u right, v down, whole numbers are pixel centres.
- `camera_pose`: the camera in the base frame; the columns of `rot` are picture-right, picture-down and forward.
- base frame: the one of tool poses, `movel` and `find`. `robot.yaml` names no base body, so it is the scene's world
  (origin on the floor under the robot), the frame of `GET /scene` positions; `frame` is only its name.
- errors, `{"error": ...}`: 404 unknown camera, 503 no frame (lost camera, renderer), 501 backend without depth.
- skills: `scene.rgbd_shot(camera=...)`, then `_rgbd.depth_at(shot, u, v)` and
  `_rgbd.back_project(u, v, depth_m, shot['intrinsics'], shot['camera_pose'])`.
- a back-projected pixel is a point on the **visible surface**, not the object's centre that `/scene` and today's
  `find` report (measured on `workbench_pick_place`: within 0.9 mm of the surface, 20 to 66 mm from the centre).
- the wrist cameras (`wrist_l_cam`, `wrist_r_cam`) answer the same JSON, also on the SG2 sim link (`--link mujoco`): their `camera_pose` is
  taken at the instant of the picture, so it moves with the arm and the lift (tests/test_rgbd_wrist.py). On the real robot the route is 501
  for every camera (docs/real_robot.md, "`GET /rgbd` on the real robot: NOT done").
- not for `SIM=issac` (501): its pictures come from RTX, and robot_body's Isaac world reads colour only. Support needs
  a depth reader per render product in robot_body (`robot_body/unified/isaac/world.py`) and a live check.

## Config layers (common and site)

`configs/tasks.py` has `CONFIG_LAYERS` on (robot_agent `docs/common_config.md`). The tracked files are (and `site.write_site` creates when absent)
`configs/common/skill_configs.json` (the groups every site shares: `FIND_CONFIGS`, the values of `tasks.py`) and the site's own
`configs/locations/aiworker_sim/skill_configs_override.json` (`ENV`, the scene's places: site-only, `required`). A site lists only
the keys that differ; `null` removes a common key. Sim and real share the same common file. Files already there are never
rewritten. `GET /skill-configs/layers` shows both layers. The effective config equals the old one (`tests/test_config_layers.py`).

## The config folder (`aiworker_robot/configs/`)

Everything the API reads and writes as configuration is here, tracked in git (robot_body rule R17): `common/` (buttons,
button groups, skills, skill configs, poses, active location), shared by the real robot and every sim, and
`locations/<site>/` (`sg2_yujin` real, `sg2_sim`, `aiworker_sim`: connections and AI cards, the site's own config, map).
A start writes only what is absent and rewrites `connections.json` only when the site's entries change; what you edit on
the dashboard shows in `git status`. Not tracked: world state, run records, heartbeats, logs (`data/`), `.env`, `*.bak`;
a sim names its runtime files after `<host>-<site>`, never the real robot's. Put a key in `.env`, never in a connection.
`--run-dir DIR` (tests, dry runs; in the run scripts `AIWORKER_RUN_DIR`) keeps a copy under `DIR/configs` instead; the
scripts also do that when the checkout is read-only (a worktree inside the container).

## Dashboard buttons

`configs/common/buttons.json` and `button_groups.json` are the ONE set (groups Ready, Base, Head, Lift, Arm L, Arm R,
Arm, Grip) of the real robot and every sim; a sim adds no `Task` group to it (a `--run-dir` copy does). Every button
except `find cube` needs `MOTION=1`. The emergency stop reaches the scene server (`POST /estop`); a run's Stop button cancels the
running motion (`POST /cancel`). There is no collision check.
The emergency stop stays latched when the scene server restarts, until it is cleared (robot_body docs/contract.md "The
saved latch"). An API started over a latched scene server starts latched too (also when the server comes up later).

## Where things are

| What | File |
|---|---|
| skill table, manifest, adapter | `aiworker_robot/configs/` (`manifest.yaml` follows `profile/ffw_bg2.yaml`; `tests/test_robot_pack.py` keeps them equal) |
| the skills | `aiworker_robot/skills/` (table in `configs/skills_config.py`; the scene server address is `AIWORKER_SCENE_URL`, default `http://127.0.0.1:22021`; the launcher sets it from `--scene-port` when that flag is given) |
| site folder (active location, camera connections) | `aiworker_robot/site.py` |
| topic names and rates the sim publishes | `profile/ffw_bg2.yaml` (`cameras`, `contract`); the dashboard side: location `bg2_sim` of `aiworker_robot/configs/site_connections.yaml` |
| the ROS side of the scene server (robot_body's bridge on its API) | `aiworker_robot/sim_ros.py`, started by `sim/scripts/scene_server.py` |
| look at the topics from outside | `sim/scripts/ros_probe.py` |
| launcher | `python -m aiworker_robot.serve [--port 21021] [--scene-port 22021] [--run-dir DIR | --config-dir DIR] [--camera-kind auto|ros_topic|http]`; sets `ROBOT_AGENT_ROS` itself (on for ros_topic cameras, off for http) |
| API environment in the container | `sim/requirements/robot.txt`, installed by robot_body's `mk/sh/deps.sh` (`make install`): `/venv/aiworker_venv` |

**Needs `robot_body`.** The skills, the adapter, the service and the launcher import it, so whatever imports them
(robot_agent too) needs it on its python path. The skills use only `robot_body.skill` (standard library only).

## Run without docker (what was tested)

```
SCENE=workbench_pick_place PORT=19011 API_HOST=127.0.0.1 python sim/scripts/scene_server.py      # python with mujoco
python -m aiworker_robot.serve --port 18011 --scene-port 19011 --run-dir /tmp/aiworker_api      # a copy; python with robot_agent
curl 127.0.0.1:18011/skills ; curl 127.0.0.1:18011/connects
curl -X POST -H 'Content-Type: application/json' -d '{"camera":"head_cam"}' 127.0.0.1:18011/skill/look
```

In the container this is `make run SIM=mujoco` (it runs `make install SIM=mujoco` steps first when something is missing; docs/containers.md); the scene server uses `mujoco_venv`, the API `aiworker_venv`. Needs
a machine with docker.
