# HttpDoor: the scene server as a robot_body door (design note)

Status: the scene server is now the unified robot service (`aiworker_robot/service.py`, docs/motion_sim.md); the routes below are kept, `/health` has
more keys. History (round 3): `sim/scripts/scene_server.py` loads the scene, steps the physics and serves through robot_body's `HttpDoor` (robot_body docs/http_door.md); routes, URLs and JSON are unchanged. Set `ROBOT_BODY_DIR=<robot_body checkout>` (or PYTHONPATH) so it can import robot_body. The only difference: the per-request log line on stderr is no longer written.

Later addition: the scene server also publishes the four cameras as ROS 2 image topics (docs/api.md); the HTTP routes and the parity recordings are unchanged.

Parity evidence: `tests/data/http_door_real_replies.json` (real scene, container run on port 9111, domain 61, by `sim/scripts/record_replies.py`) and `tests/data/http_door_replies.json` (stub scene) were recorded BEFORE the change; the same recorder against the door-based server gave 14 identical replies (sim_time ignored; images by magic bytes and PNG size 640x480). `python -m unittest tests.test_http_door_parity` replays both against `scene_server.build_door()`.

## Why
robot_body's service core (`robot_body/service/core.py`, docs/service.md) serves a robot through "doors": today the ROS door
(`RosPort`). The scene server is the second door of this sim: an HTTP door that answers the dashboard and robot_agent's
http camera connection. Both doors should read the same backend, so a joint state or a camera frame has one source.

## What the scene server does now (the contract to keep)
Recorded in `tests/data/http_door_replies.json`; `tests/test_http_door_parity.py` replays it against the real handler with a
stub scene (no mujoco). Replies are JSON unless noted; every error is `{"error": "..."}` with status 404.

| Request | Reply |
|---|---|
| `GET /health` | `{"ok": true, "scene", "sim_time"}` (sim_time rounded to 3 decimals) |
| `GET /scene` | `{"scene", "robot", "cameras": [...], "items": {name: {"mass_kg", "pos"}}, "ros_bridge": false}` |
| `GET /snapshot.png?camera=<name>` | PNG; default camera `overview`; unknown camera -> 404 |
| `POST /camera/<name>` | `{"rgb": base64 JPEG, "width": 640, "height": 480}`; unknown camera -> 404 |
| anything else | 404 `{"error": "not found"}` |

## Mapping to robot_body
| Scene server part | robot_body part |
|---|---|
| model, data, `scene_loader.step` | a `SimBackend` (MuJoCo backend of R2): `step(dt)`, `sim_time()`, `reset()` |
| camera names, `render(...)` | `backend.camera_frame(name)`; names and size from `profile.cameras` (`head_cam`, `wrist_l_cam`, `wrist_r_cam`) |
| `/health` sim_time | `backend.sim_time()` |
| `/scene` items and masses | NOT in `SimBackend` (world content, not robot state): stays a scene-loader function behind the door |
| HTTP routing, JSON, base64 JPEG | the door itself: `HttpDoor` (stdlib `http.server`, no engine import) |
| physics thread + lock | the service timer that calls `ServiceCore.tick(dt)`; one lock shared by all doors |

## Plan (later rounds, each step keeps the parity test green)
1. `HttpDoor(core_or_backend, scene_info)` in robot_body: routes above, same bytes. The scene server becomes a small main that
   builds the backend and the door. The parity test runs unchanged against the door (the stub backend replaces the stub scene).
2. The door listens on `127.0.0.1` by default (robot_body rule for robot-commanding services); the container sets `API_HOST` as today.
3. Ports come from the registry (slot 1: scene 22021 mujoco / 22022 issac, see profile `ports.slot`); no new port numbers.
4. `/joint_states` and the move routes over HTTP exist only with `MOTION=1` (docs/motion_sim.md); without it these paths are 404 as before.

## Open points
- `/scene` item list is scene data; whether robot_body owns a `SceneInfo` protocol or the robot repo keeps it is for the owner.
- The camera frame size is fixed at 640x480 in the server (sourced in the profile); a per-request size is a feature, not parity.
