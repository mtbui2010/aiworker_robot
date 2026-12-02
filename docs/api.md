# The robot_agent API of the AI Worker sim

`make run SIM=mujoco` starts two servers in the container: the MuJoCo **scene server** (`SCENE_PORT`, 9011 humble / 9012 jazzy) and the
**robot_agent API** (`PORT`, 8011 humble / 8012 jazzy). The API is what the dashboard (robotapp) talks to; the scene server
renders the cameras and answers `/scene`.

```
dashboard --> API :8011 (python -m aiworker_robot.serve)  --skills scene_info, look--> scene server :9011
dashboard <-- /ws/camera  <-- API  --POST /camera/<name> (connection type http)-->     scene server :9011
```

## Connect the dashboard

In robotapp add the robot `http://localhost:8011` (humble) or `http://localhost:8012` (jazzy). It then shows:

- 2 skills (`GET /skills`): `scene_info` (reads the scene: name, cameras, graspable items) and `look` (renders one camera,
  parameter `camera`, default `head_cam`, and reports the image size).
- 4 cameras (`GET /connects`): `head_cam`, `wrist_l_cam`, `wrist_r_cam`, `overview` (the robot seen from outside). They are `http` connections with `is_camera: true`
  that POST to `http://127.0.0.1:<SCENE_PORT>/camera/<name>` and read `rgb` (base64 JPEG) from the answer. The dashboard shows
  them as cameras only with a robot_agent that honours `is_camera` for http connections (branch `http-camera` of robot_agent;
  before it, `/connects` lists them with `is_camera: false`).

## Where things are

| What | File |
|---|---|
| skill table, manifest, adapter | `aiworker_robot/configs/` (`manifest.yaml` follows `profile/ffw_bg2.yaml`; `tests/test_robot_pack.py` keeps them equal) |
| the two skills | `aiworker_robot/skills/scene.py` (stdlib only; the scene server address is `AIWORKER_SCENE_URL`, default `http://127.0.0.1:9011`) |
| site folder (active location, camera connections) | `aiworker_robot/site.py` |
| launcher | `python -m aiworker_robot.serve [--port 8011] [--scene-port 9011] [--run-dir DIR | --config-dir DIR]`; sets `ROBOT_AGENT_ROS=off` itself, no ROS needed |
| API environment in the container | `sim/scripts/setup_api.sh` (`make setup-api`) |

## Run without docker (what was tested)

```
SCENE=workbench_pick_place PORT=19011 API_HOST=127.0.0.1 python sim/scripts/scene_server.py      # python with mujoco
python -m aiworker_robot.serve --port 18011 --scene-port 19011 --run-dir /tmp/aiworker_api      # python with robot_agent
curl 127.0.0.1:18011/skills ; curl 127.0.0.1:18011/connects
curl -X POST -H 'Content-Type: application/json' -d '{"camera":"head_cam"}' 127.0.0.1:18011/skill/look
```

In the container this is `make run SIM=mujoco` (after `make build-mujoco`); not run here: docker and the container pip install need
a machine with docker.
