# Motion in the MuJoCo sim (`MOTION=1`)

**On by default for `make run SIM=mujoco`** (also `make sim`); `MOTION=0` turns it off. Calling `scripts/run_scene.sh` or
`scene_server.py` yourself keeps the old default: off unless `MOTION=1`. Off = the background scene (no joint states, no commands,
`0.0.0.0`). On = loopback only: a dashboard or `robot_fleet` on another machine, or one configured with this host's network
address, no longer reaches the API unless you give `API_HOST=<address>` on the make line or in `env.local.mk` (an exported
shell variable is ignored on purpose), or use `MOTION=0`.

```
make run SIM=mujoco                          # container: motion on; MOTION=0 for the background scene only
MOTION=1 SCENE=workbench_pick_place PORT=19011 python sim/scripts/scene_server.py   # no docker (python with mujoco)
python -m aiworker_robot.serve --port 18011 --scene-port 19011                      # the API (python with robot_agent)
```

| With `MOTION=1` | |
|---|---|
| routes | `GET /joint_states` (with `commands`: what each resting joint was told), `GET /tool_pose`, `POST /move_joints`, `POST /move_cartesian` (robot_body docs/http_door.md) |
| address | the scene server binds `127.0.0.1` only (these routes command the robot; there is no authentication). `run_scene.sh` also puts the API on `127.0.0.1` unless `API_HOST` is given; that opens the API, never the scene server |
| physics | the robot's own weight is compensated (without it the arms sag and the tool ends 19-43 mm low); what a hand carries still weighs |
| code | `sim/scripts/motion_provider.py` over robot_body's `Chain`, `linear_path`, `MotionManager` |

## What a move answers
- `succeeded` only when the joints are within tolerance; a straight line also only when the tool is within 10 mm / 0.03 rad.
- `aborted`: the target was not reached (something in the way, or a closing gripper on an object). The command stays on the
  actuators: a gripper keeps squeezing, a blocked arm keeps pushing within its force limit.
- `unreachable`: no inverse kinematics along the whole straight line; nothing moved.
- `busy`: another running move uses one of these joints (a straight line also reserves the lift). Nothing was started.
- 400: unknown arm or joint, or a target outside the joint limits (never clipped silently).

Tool frame and tolerances are facts in `profile/ffw_bg2.yaml` (`hardware_facts.tool_frame`, `.sim_motion`), mostly `assumed`.

## Limits
No collision checking, no stop route, no velocity feedback; the lift creeps (a lift move may take 10 s after its curve).
