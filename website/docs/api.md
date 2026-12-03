# The API for robot_agent

`make run SIM=mujoco` starts two servers in the container (`docs/api.md:3-5`): the MuJoCo **scene server** on `SCENE_PORT` (9011 humble, 9012 jazzy) and the **robot_agent API** on `PORT` (8211 for `SIM=mujoco`, 8212 for `SIM=issac`, 8210 for the real robot). The dashboard (robotapp) talks to the API; the scene server renders the cameras and answers `/scene`. Not run here (no docker, 2026-12-03); the repo's own doc says the pieces were tested outside the container on temporary ports (`docs/api.md:50`).

## What the API shows

| Endpoint | Content | Source |
|---|---|---|
| `GET /skills` | 2 skills: `scene_info`, `look` | `aiworker_robot/configs/skills_config.py:3-6` |
| `GET /connects` | 4 cameras: `head_cam`, `wrist_l_cam`, `wrist_r_cam`, `overview` | `aiworker_robot/site.py:9`, `docs/api.md:19` |
| `POST /skill/look` | renders one camera (`camera`, default `head_cam`), returns the image size | `aiworker_robot/skills/scene.py:42-51`, `docs/api.md:56` |

The `look` skill reports the size only; the picture itself comes through the camera streams (`aiworker_robot/skills/scene.py:43`).

## The camera path

The four cameras are `ros_topic` connections with `is_camera: true`, the same shape as kcare_robot's. `robot_agent` subscribes to `/aiworker/<camera>/image_raw` (`sensor_msgs/msg/Image`, rgb8, 640x480) and the dashboard shows live streams (`docs/api.md:19-22`).

<!--fig:cameras-->
<figure markdown="0"><svg class="fd" role="img" aria-label="cameras" width="613" height="110" viewBox="0 0 613 110"><defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="ah"/></marker></defs><text class="hd" x="10" y="20">SIM</text><text class="hd" x="158" y="20">ROS 2</text><text class="hd" x="332" y="20">BRAIN</text><text class="hd" x="503" y="20">PEOPLE</text><path class="edge" d="M114,68.0 C136.0,68.0 136.0,68.0 158,68.0" marker-end="url(#arr)"/><rect class="lbg" x="114.4" y="59.0" width="43.2" height="16" rx="3"/><text class="lab" x="136.0" y="71.0" text-anchor="middle">frames</text><path class="edge" d="M288,68.0 C310.0,68.0 310.0,68.0 332,68.0" marker-end="url(#arr)"/><rect class="lbg" x="291.5" y="59.0" width="37.0" height="16" rx="3"/><text class="lab" x="310.0" y="71.0" text-anchor="middle">topic</text><path class="edge" d="M459,68.0 C481.0,68.0 481.0,68.0 503,68.0" marker-end="url(#arr)"/><rect class="lbg" x="471.8" y="59.0" width="18.4" height="16" rx="3"/><text class="lab" x="481.0" y="71.0" text-anchor="middle">ws</text><a class="blk" href="#cam-render"><title>scene server: details</title><rect class="nb " x="10" y="38.5" width="104" height="59" rx="6"/><text class="t" x="62.0" y="57.5" text-anchor="middle">scene server</text><text class="s" x="62.0" y="72.5" text-anchor="middle">renders 4</text><text class="s" x="62.0" y="87.5" text-anchor="middle">cameras</text></a><a class="cb-link" href="https://github.com/mtbui2010/aiworker_robot/blob/main/sim/scripts/scene_loader.py#L89-L120" target="_blank" rel="noopener"><title>code on GitHub</title><rect class="cb" x="86" y="30.5" width="28" height="15" rx="3"/><text class="ct" x="100" y="42.5" text-anchor="middle">&lt;/&gt;</text></a><a class="blk" href="#cam-publisher"><title>camera publisher: details</title><rect class="nb new" x="158" y="31.0" width="130" height="74" rx="6"/><text class="t" x="223.0" y="50.0" text-anchor="middle">camera</text><text class="t" x="223.0" y="65.0" text-anchor="middle">publisher</text><text class="s" x="223.0" y="80.0" text-anchor="middle">10 Hz rgb8</text><text class="s" x="223.0" y="95.0" text-anchor="middle">image_raw</text></a><a class="cb-link" href="https://github.com/mtbui2010/aiworker_robot/blob/main/sim/scripts/camera_publisher.py#L23-L117" target="_blank" rel="noopener"><title>code on GitHub</title><rect class="cb" x="260" y="23.0" width="28" height="15" rx="3"/><text class="ct" x="274" y="35.0" text-anchor="middle">&lt;/&gt;</text></a><a class="blk" href="#cam-connections"><title>robot_agent API: details</title><rect class="nb " x="332" y="38.5" width="127" height="59" rx="6"/><text class="t" x="395.5" y="57.5" text-anchor="middle">robot_agent API</text><text class="s" x="395.5" y="72.5" text-anchor="middle">ros_topic</text><text class="s" x="395.5" y="87.5" text-anchor="middle">connections</text></a><a class="cb-link" href="https://github.com/mtbui2010/aiworker_robot/blob/main/aiworker_robot/site.py#L17-L38" target="_blank" rel="noopener"><title>code on GitHub</title><rect class="cb" x="431" y="30.5" width="28" height="15" rx="3"/><text class="ct" x="445" y="42.5" text-anchor="middle">&lt;/&gt;</text></a><a class="blk" href="#cam-dashboard"><title>robotapp: details</title><rect class="nb " x="503" y="46.0" width="100" height="44" rx="6"/><text class="t" x="553.0" y="65.0" text-anchor="middle">robotapp</text><text class="s" x="553.0" y="80.0" text-anchor="middle">live streams</text></a></svg></figure>
<!--/fig-->

<figcaption markdown="1">The camera path from MuJoCo to the dashboard. Click a block for its section.</figcaption>

### Scene server renders {#cam-render}

One long-lived renderer (`CachedRenderer`) draws a frame in about 1 ms instead of about 200 ms for a new renderer per frame (`docs/api.md:34-35`, a repo claim). The HTTP routes still make a renderer per request.

Code: [sim/scripts/scene_loader.py:L89-L120](https://github.com/mtbui2010/aiworker_robot/blob/main/sim/scripts/scene_loader.py#L89-L120)

### Camera publisher {#cam-publisher}

The scene server publishes the four cameras at 10 Hz from its own render thread. Names, encoding and rate are data in `aiworker_robot/configs/camera_topics.yaml`; each value has `source` and `ref`. The namespace `/aiworker`, the topic pattern and the 10 Hz rate are `assumed`; the encoding `rgb8` is `sourced` from the scene server (`camera_topics.yaml:4-23`). `AIWORKER_CAMERA_HZ` changes the rate; `AIWORKER_ROS_CAMERAS=off` keeps the scene server HTTP only (`docs/api.md:25`).

```yaml
namespace:
  value: /aiworker
  source: assumed
  ref: our own sim namespace; the real robot's camera topics are not in our documents
```

Code: [sim/scripts/camera_publisher.py:L23-L117](https://github.com/mtbui2010/aiworker_robot/blob/main/sim/scripts/camera_publisher.py#L23-L117)

### The API connections {#cam-connections}

`site.py` writes one connection per camera into a site folder. `ros_topic` is a live stream; `http` is one frame per request (POST to the scene server) and is the fallback when `rclpy` is missing (`--camera-kind auto`, the default; `docs/api.md:28-32`).

```python
def _ros_topic_camera(name):
    return {'type': 'ros_topic', 'name': name,
            'config': {'conn_name': camera_topics.topic_for(name), 'conn_type': 'ros_topic', 'is_client': True,
                       'agent_name': name, 'data_interface': 'sensor_msgs/msg/Image', 'is_camera': True,
```

Code: [aiworker_robot/site.py:L17-L38](https://github.com/mtbui2010/aiworker_robot/blob/main/aiworker_robot/site.py#L17-L38)

### The dashboard {#cam-dashboard}

`/ws/camera/<id>` sends frames without a capture request (`docs/api.md:20-21`). Known limit: a frame is 921 KB; a RELIABLE subscriber (robot_agent's) gets all 10 Hz, a BEST_EFFORT one gets about 1-3 Hz (measured in the repo, `docs/api.md:33-34`; not re-measured here).

## The scene server door

Besides ROS, the scene server answers HTTP through `robot_body`'s `HttpDoor` (`docs/http_door.md`):

| Request | Reply |
|---|---|
| `GET /health` | `{"ok": true, "scene", "sim_time"}` |
| `GET /scene` | scene, robot, cameras, items with `mass_kg` and `pos`, `"ros_bridge": false` |
| `GET /snapshot.png?camera=<name>` | PNG, default camera `overview`; unknown camera 404 |
| `POST /camera/<name>` | `{"rgb": base64 JPEG, "width": 640, "height": 480}` |

Source: `docs/http_door.md:14-22`. The door needs `robot_body` on the path (`ROBOT_BODY_DIR`).

## What is not there yet

- **No joint or gripper control.** The scene server has no joint states and no commands (`docs/scenes.md:68-69`); the 2 skills only read. A joint-states topic name is `null` in the profile (`profile/ffw_bg2.yaml:414-417`).
- **No ROS bridge for the robot itself.** Only camera images are published. `GET /scene` says `"ros_bridge": false`.
- **No real robot.** `make run` without `SIM` refuses; the port would be 8210.
- **Isaac is not checked**: [Containers and Isaac](containers.md).
- The names of the camera topics are `assumed`; the real robot's topics are not in the repo's documents.
