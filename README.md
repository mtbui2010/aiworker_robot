# aiworker_robot

Robot package, simulation and VLA training for the ROBOTIS AI Worker (FFW-SG2 by default, FFW-BG2 with `ROBOT=ffw_bg2`): pick, lift and place in a factory, on top of robot_agent.

## Run the tests

```bash
make test
```

## Run

Needs docker (your user in the `docker` group), and robot_body, robot_agent and embodiplan next to this repo (or
`*_DIR=` words).

```bash
make install            # image aiworker:humble, container aiworker_humble, aiworker_venv
make run SIM=mujoco     # the SG2 sim; ends with RUNNING aiworker mujoco: ... stop: make terminate-mujoco  (or FAILED ...)
make run SIM=mujoco ROBOT=ffw_bg2   # the BG2 sim (same ports: never both at once)
make terminate-mujoco   # stops only what we started
```

The SG2 is the default robot; the BG2 shares its ports (API 21021, scene 22021/22022) and ROS domains (sim rclpy nodes 41; container/scene 51 humble / 52 jazzy), so only one runs at a time. Table of ports and domains, how to start the real robot, the sims, SLAM and Nav2: `docs/commands.md` ("The two robots"); results and what is not verified: `docs/MAP.md`.

`make run`, `status`, `logs` without `SIM` mean the real robot; the container `aiworker_jazzy` runs the real motion service (22020, starts DISARMED) and the API (21020) for the FFW-SG2 over rmw_zenoh (`docs/real_robot.md`; not verified against a robot).
`make terminate <port>` (PORT=<n> also works) stops whatever listens on that TCP port, real or sim, and ignores `SIM`: real 21020 (+ service 22020), mujoco 21021, issac 21022 (or `make terminate-issac`); the scene server of `make run SIM=mujoco|issac` is a second listener (22021 mujoco, 22022 issac). It stops any process on that port, not only ours (owner's decision), also another user's sim: to stop your own sim use `make terminate-<mode>`.
The simulator: `make sim` (stop: `make terminate-mujoco`; also `sim-status`, `sim-logs`) or `make run SIM=mujoco|issac`. `ROS_DISTRO` alone no longer starts a sim. Details: `docs/commands.md`.
Recording real two-arm training data for pi0.5 on the FFW-SG2: `docs/real_data_pi05.md` (variant `variants/ffw_sg2_pi05.yaml`).

## Sim rate

The SG2 sim (`--link mujoco`) runs `SIM_RATE` sim seconds per wall second (robot_body's common `sim_rate`; `make run SIM_RATE=2` reaches the service as `ROBOT_BODY_SIM_RATE`; unset = 2, `1` = the old pace, at most 10). Physics, sensors, cameras and arm goals run faster; `--sim-speed` (speed limits) is a different thing and is untouched. Design choice: the base velocity is scaled by 1/rate in the sim (the distance stays correct, the base is not sped up), because its commands are planned in wall seconds. `GET /health` shows `sim_rate` and `sim_rate_achieved` (measured over 5 s; lower on a slow machine, which runs flat out and never pretends). A real link (`--link ros2`) never gets a factor: `ROBOT_BODY_SIM_RATE` set to anything but 1 stops the start with one line. Declared `override` in `robot.yaml` (own `MujocoLink`, hooks `set_rate`/`rate`/`achieved`). Tests: `tests/test_sim_rate.py`.

## Shadow

A second SG2 sim can follow the first one (the real robot, or the stand-in on scene port 22021) and check what it does: robot_body's common shadow, joined through `aiworker_robot/real/shadow_hooks.py`. By hand (the ports are examples; pick free ones):

```bash
# shadow SG2: its own port, NO ROS topics (--ros 0), shadow routes on
ROBOT_BODY_SHADOW=1 PYTHONPATH=<aiworker_robot>:<robot_body>:<robot_agent> MUJOCO_GL=egl \
  python -m aiworker_robot.real --link mujoco --profile ffw_sg2 --ros 0 --port 22041 --latch-dir /tmp/sg2_shadow_latch
# follower: reads GET /state of the first, POSTs it to /shadow/state of the shadow
python -m robot_body.shadow.follow start --real http://127.0.0.1:22021 --shadow http://127.0.0.1:22041 --run-dir run/shadow
```

Command guard (default off): start the REAL / stand-in service with `ROBOT_BODY_SHADOW_URL=http://127.0.0.1:<shadow port>` (here 22041) and it asks the shadow before it sends a joint move or a straight line; a target that self-collides there is refused (`rejected` / `unreachable`, the colliding bodies named). `ROBOT_BODY_SHADOW_GUARD=0` only logs a warning; a shadow that does not answer never blocks. Not set = nothing changes. Tests: `tests/test_sg2_command_guard.py`. Not run live.

Shadow cameras on one dashboard (default off): start the API (`python -m aiworker_robot.serve --camera-kind http`) of the REAL / stand-in with `AIWORKER_SHADOW_CAMERAS_URL=http://127.0.0.1:<shadow scene port>` and it also lists the shadow's four cameras as `head_cam_shadow`, `wrist_l_cam_shadow`, `wrist_r_cam_shadow`, `overview_shadow` after the real ones (`site.shadow_camera_connections`). Unset = nothing changes; only with `--camera-kind http`.

Without `ROBOT_BODY_SHADOW=1` the service has no `/shadow/*` routes and nothing changes. Declared `partial` (`assumed`) in `variants/ffw_sg2.yaml`; the BG2 declares nothing. Supported: follow of the joints (arms, lift, head) and the grippers (widths); self-collision in the shadow (`POST /shadow/state`, `/shadow/check`); the surroundings check with `ROBOT_BODY_RECON=1` and a posted cloud (`POST /shadow/cloud`; no sim camera is used as a cloud source). Not supported: a map (`map_contains` is None, a pose is never refused) and a base pose (the SG2 `/state` gives `base: null`). Tests: `tests/test_shadow_hooks.py`. Not run live against a real robot.
