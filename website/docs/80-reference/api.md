# The API for robot_agent

`make run SIM=mujoco` starts two servers in the container (`docs/api.md`): the MuJoCo **scene server** on `SCENE_PORT` (9011 humble, 9012 jazzy) and the **robot_agent API** on `PORT` (8211). The dashboard (robotapp) talks to the API; the scene server renders the cameras, answers `/scene` and moves the simulated robot. The real robot uses 8210 (`make run` without `SIM`, `docs/real_robot.md`; not run against a robot). The sim part was not run here (2026-12-03).

!!! note "Newer than GitHub"
    The motion skills, `find`, `pick`, `place`, `grasp_succeed` and the buttons are not yet on GitHub.

## What the API shows

| Endpoint | Content | Source |
|---|---|---|
| `GET /skills` | 16 skills, listed below | `aiworker_robot/configs/skills_config.py` |
| `GET /connects` | 4 cameras: `head_cam`, `wrist_l_cam`, `wrist_r_cam`, `overview` | `aiworker_robot/site.py` |
| `POST /skill/<name>` | runs one skill with the JSON body as its parameters | `docs/api.md` (example with `look`) |

## The skills {#skill-list}

`aiworker_robot/configs/manifest.yaml` describes each skill for the planner: its parameters, what must be true before it, what it changes and how to check it.

| Skills | What they do | Needs |
|---|---|---|
| `scene_info` | scene name, cameras, graspable items | scene server |
| `look` (`camera`, default `head_cam`) | renders one camera, reports the image size only; the picture comes through the camera streams | scene server |
| `find` (`inputs=cube,cylinder`) | object centres: by the head camera and the `detector` AI card (visionserve) (declared by default; without it the skill answers "not configured"); no orientation | scene server |
| `arm_joints`, `arm_pose` | read 7 joint angles, or the tool pose | motion on |
| `movej`, `movel`, `movet` | move joints; move the tool on a straight line in the base or tool frame | motion on |
| `grip`, `lift`, `dlift`, `moveh` | gripper, lift height, lift by a step, head | motion on |
| `init_arm` | everything to the `ready` pose; refused while a gripper holds something | motion on |
| `pick`, `place` | pick up one object; put it on another object or at `x,y,z` | motion on |
| `grasp_succeed` | is something held? | motion on |

Units are degrees and metres. A skill never raises; it returns `isdone` and `msg`. `speed` is a fraction (0, 1] of the profile's speed cap. Sources: `docs/motion_skills.md`, `docs/pick_place.md`.

### Limits to know before you move

- Motion is on by default for `make run SIM=mujoco` (see [Quick start](../10-quick-start/quick-start.md)).
- There is **no stop route** and **no collision check**.
- `init_arm` and `movej ready` can push over what is on the workbench; the `pick_ready` pose is clear of the benches.
- "Holding" is judged from the gripper joint only: there is no force sensor.

### What the repo measured

`docs/pick_place.md` records pick and place in MuJoCo, through the API (a repo result, not re-run here). Cube, cylinder, both red cylinders and one blue box were picked and placed. The other blue box needed a different target spot. The 0.6 kg block slides out of the fingers. `tote` and `load` are refused: wider than the gripper.

## Shortcut buttons {#buttons}

`aiworker_robot/configs/buttons.json` and `button_groups.json` are default dashboard buttons in seven groups: Ready, Head, Lift, Arm L, Arm R, Grip, Task. A button runs a fixed one or two steps, such as `moveh::front`. This is the [step by step](https://mtbui2010.github.io/robot_agent/start/body/#mode-step) way of commanding the robot.

The launcher copies the files into the run folder only when they are not there, so buttons you edit are kept. Every button except `find cube` needs motion on. There is no stop button.

## The camera path

The four cameras are `ros_topic` connections with `is_camera: true`. `robot_agent` subscribes to `/aiworker/<camera>/image_raw` (`sensor_msgs/msg/Image`, rgb8, 640x480) and the dashboard shows live streams.

<!--fig:cameras-->
<figure markdown="0"><svg class="fd" role="img" aria-label="cameras" width="613" height="110" viewBox="0 0 613 110"><defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="ah"/></marker></defs><text class="hd" x="10" y="20">SIM</text><text class="hd" x="158" y="20">ROS 2</text><text class="hd" x="332" y="20">BRAIN</text><text class="hd" x="503" y="20">PEOPLE</text><path class="edge" d="M114,68.0 C136.0,68.0 136.0,68.0 158,68.0" marker-end="url(#arr)"/><rect class="lbg" x="114.4" y="59.0" width="43.2" height="16" rx="3"/><text class="lab" x="136.0" y="71.0" text-anchor="middle">frames</text><path class="edge" d="M288,68.0 C310.0,68.0 310.0,68.0 332,68.0" marker-end="url(#arr)"/><rect class="lbg" x="291.5" y="59.0" width="37.0" height="16" rx="3"/><text class="lab" x="310.0" y="71.0" text-anchor="middle">topic</text><path class="edge" d="M459,68.0 C481.0,68.0 481.0,68.0 503,68.0" marker-end="url(#arr)"/><rect class="lbg" x="471.8" y="59.0" width="18.4" height="16" rx="3"/><text class="lab" x="481.0" y="71.0" text-anchor="middle">ws</text><a class="blk" href="#cam-render"><title>scene server: details</title><rect class="nb " x="10" y="38.5" width="104" height="59" rx="6"/><text class="t" x="62.0" y="57.5" text-anchor="middle">scene server</text><text class="s" x="62.0" y="72.5" text-anchor="middle">renders 4</text><text class="s" x="62.0" y="87.5" text-anchor="middle">cameras</text></a><a class="cb-link" href="https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/sim/scripts/scene_loader.py#L89-L120" target="_blank" rel="noopener"><title>code on GitHub</title><rect class="cb" x="86" y="30.5" width="28" height="15" rx="3"/><text class="ct" x="100" y="42.5" text-anchor="middle">&lt;/&gt;</text></a><a class="blk" href="#cam-publisher"><title>camera publisher: details</title><rect class="nb new" x="158" y="31.0" width="130" height="74" rx="6"/><text class="t" x="223.0" y="50.0" text-anchor="middle">camera</text><text class="t" x="223.0" y="65.0" text-anchor="middle">publisher</text><text class="s" x="223.0" y="80.0" text-anchor="middle">10 Hz rgb8</text><text class="s" x="223.0" y="95.0" text-anchor="middle">image_raw</text></a><a class="cb-link" href="https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/sim/scripts/camera_publisher.py#L23-L117" target="_blank" rel="noopener"><title>code on GitHub</title><rect class="cb" x="260" y="23.0" width="28" height="15" rx="3"/><text class="ct" x="274" y="35.0" text-anchor="middle">&lt;/&gt;</text></a><a class="blk" href="#cam-connections"><title>robot_agent API: details</title><rect class="nb " x="332" y="38.5" width="127" height="59" rx="6"/><text class="t" x="395.5" y="57.5" text-anchor="middle">robot_agent API</text><text class="s" x="395.5" y="72.5" text-anchor="middle">ros_topic</text><text class="s" x="395.5" y="87.5" text-anchor="middle">connections</text></a><a class="cb-link" href="https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/aiworker_robot/site.py#L17-L38" target="_blank" rel="noopener"><title>code on GitHub</title><rect class="cb" x="431" y="30.5" width="28" height="15" rx="3"/><text class="ct" x="445" y="42.5" text-anchor="middle">&lt;/&gt;</text></a><a class="blk" href="#cam-dashboard"><title>robotapp: details</title><rect class="nb " x="503" y="46.0" width="100" height="44" rx="6"/><text class="t" x="553.0" y="65.0" text-anchor="middle">robotapp</text><text class="s" x="553.0" y="80.0" text-anchor="middle">live streams</text></a></svg></figure>
<!--/fig-->

<figcaption markdown="1">The camera path from MuJoCo to the dashboard. Click a block for its section.</figcaption>

### Scene server renders {#cam-render}

One long-lived renderer (`CachedRenderer`) draws a frame in about 1 ms instead of about 200 ms for a new renderer per frame (a repo claim). The HTTP routes still make a renderer per request.

Code: [sim/scripts/scene_loader.py:L89-L120](https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/sim/scripts/scene_loader.py#L89-L120)

### Camera publisher {#cam-publisher}

The scene server publishes the four cameras at 10 Hz from its own render thread. Names, encoding and rate are data in the `camera_topics` section of `aiworker_robot/configs/site_connections.yaml`; each value has `source` and `ref`. The namespace `/aiworker`, the topic pattern and the 10 Hz rate are `assumed`; the encoding `rgb8` is `sourced` from the scene server. `AIWORKER_CAMERA_HZ` changes the rate; `AIWORKER_ROS_CAMERAS=off` keeps the scene server HTTP only.

```yaml
namespace:
  value: /aiworker
  source: assumed
  ref: our own sim namespace; the real robot's camera topics are not in our documents
```

Code: [sim/scripts/camera_publisher.py:L23-L117](https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/sim/scripts/camera_publisher.py#L23-L117)

### The API connections {#cam-connections}

`site.py` writes one connection per camera into a site folder. `ros_topic` is a live stream; `http` is one frame per request (POST to the scene server) and is the fallback when `rclpy` is missing (`--camera-kind auto`, the default).

```python
def _ros_topic_camera(name):
    return {'type': 'ros_topic', 'name': name,
            'config': {'conn_name': camera_topics.topic_for(name), 'conn_type': 'ros_topic', 'is_client': True,
                       'agent_name': name, 'data_interface': 'sensor_msgs/msg/Image', 'is_camera': True,
```

Code: [aiworker_robot/site.py:L17-L38](https://github.com/mtbui2010/aiworker_robot/blob/692cfbd/aiworker_robot/site.py#L17-L38)

### The dashboard {#cam-dashboard}

`/ws/camera/<id>` sends frames without a capture request. Known limit: a frame is 921 KB; a RELIABLE subscriber (robot_agent's) gets all 10 Hz, a BEST_EFFORT one gets about 1-3 Hz (measured in the repo; not re-measured here).

## The scene server door

Besides ROS, the scene server answers HTTP through `robot_body`'s `HttpDoor` (`docs/http_door.md`, `docs/motion_sim.md`):

| Request | Reply |
|---|---|
| `GET /health` | `{"ok": true, "scene", "sim_time"}` |
| `GET /scene` | scene, robot, cameras, items with `mass_kg` and `pos` |
| `GET /snapshot.png?camera=<name>` | PNG, default camera `overview`; unknown camera 404 |
| `POST /camera/<name>` | `{"rgb": base64 JPEG, "width": 640, "height": 480}` |
| `GET /joint_states`, `GET /tool_pose` | joint positions, tool pose (motion on only) |
| `POST /move_joints`, `POST /move_cartesian` | move the robot (motion on only) |

The door needs `robot_body` on the path (`ROBOT_BODY_DIR`). With motion on, the scene server binds `127.0.0.1` only.

## What is not there yet

- **No real robot.** `make run` without `SIM` refuses.
- **No ROS bridge for the joints.** ROS carries the camera images only; joint states and moves go over HTTP. `GET /scene` says `"ros_bridge": false`.
- **Vision is MuJoCo only.** `find` needs the `detector` AI card and depth; it does not read the simulator's positions.
- **Isaac has no API**: [Containers and Isaac](../40-simulation/containers.md).
- The names of the camera topics are `assumed`; the real robot's topics are not in the repo's documents.
