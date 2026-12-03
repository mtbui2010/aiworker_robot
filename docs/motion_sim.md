# Motion in the MuJoCo sim (`MOTION=1`)

**On by default for `make run SIM=mujoco`** (also `make sim`); `MOTION=0` turns it off. Calling `scripts/run_scene.sh` or
`scene_server.py` yourself keeps the old default: off unless `MOTION=1`. Off = the background scene (no joint states, no commands).

**Loopback by default, motion on or off.** A dashboard or `robot_fleet` on another machine, or one configured with this host's
network address, reaches the API only when you give `API_HOST=<address>` on the make line or in `env.local.mk` (make ignores an
exported shell variable on purpose; `run_scene.sh` and `scene_server.py` called by hand take it from the environment). With
motion off `API_HOST` opens the API and the scene server; with motion on it opens the API only.

**Who may command** (`make api-list | api-add URL=... | api-delete URL=... | api-set URL="..." HOST=...`; robot_agent
`docs/safety.md`): `make api-set HOST=0.0.0.0` is remembered in the robot_agent checkout and opens the **API only** at
later runs (never the scene server); `API_HOST=` is for one run. Commands over HTTP are accepted from local-network
callers that are programs, trusted dashboards or pages of the same address; stopping is always accepted.

```
make run SIM=mujoco                          # container: motion on; MOTION=0 for the background scene only
MOTION=1 SCENE=workbench_pick_place PORT=19011 python sim/scripts/scene_server.py   # no docker (python with mujoco)
python -m aiworker_robot.serve --port 18011 --scene-port 19011                      # the API (python with robot_agent)
```

The scene server is the robot service of robot_body's unified API (`aiworker_robot/service.py` over
`aiworker_robot/mujoco_driver.py`); `robot.yaml` declares what the robot can do, `ROBOT` picks a variant.

| With `MOTION=1` | |
|---|---|
| unified routes | `GET /health /capabilities /state /camera/<name>.png /map`, `POST /command /cancel /estop /estop/clear` (robot_body docs/contract.md) |
| old routes (adapters) | `GET /joint_states` (with `commands`: what each resting joint was told), `GET /tool_pose`, `POST /move_joints`, `POST /move_cartesian` (`sim/scripts/motion_provider.py`) |
| address | the scene server binds `127.0.0.1` only (there is no authentication). `run_scene.sh` also puts the API on `127.0.0.1` unless `API_HOST` is given; that opens the API, never the scene server |
| physics | the robot's own weight is compensated (without it the arms sag and the tool ends 19-43 mm low); what a hand carries still weighs |

## What a command answers
`{ok, code, msg, status, final, device, data}`; `status` is one of:
- `succeeded`: the MEASURED joints (for a straight line also the tool, 10 mm / 0.03 rad) are within tolerance.
- `aborted` (`blocked`): the target was not reached. A gripper close that stops on something is `succeeded` with `data.blocked`.
- `rejected` (`unreachable`): over a limit (never clipped) or no solution along the whole straight line; nothing moved. The old
  routes answer 400 for a limit and `status: unreachable` for a line.
- `busy`: another running command uses one of these parts (a straight line also holds the lift still).
- `timeout`, `canceled`, `estopped`: the motion was stopped. The emergency stop latches until `/estop/clear`.
- `unsupported`: not something this robot does (a base command), or motion is off.

## Check without docker
`make check SIM=mujoco PY=<python with mujoco>` (= `tests/live_smoke.py --port N`): starts the service on a loopback port,
health, capabilities, state, one move, one rejected move, one cancel, stop.

## Scene manifest
At start the server writes `sim/out/manifest/<scene>.json` (bodies, geoms, cameras of the compiled model, for another engine) with
the hash of the scene files, `scene_loader.py` and `assets.lock`; it is rebuilt when one differs. `SCENE_MANIFEST_DIR` moves it.

## Limits
No collision checking, no velocity feedback; the lift creeps and a few lift moves end up to 17 mm short (`aborted`).
robot_agent's Stop button cancels the running service command (the skills' motion client watches it and sends `/cancel`).
