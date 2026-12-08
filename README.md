# aiworker_robot

Robot package, simulation and VLA training for the ROBOTIS AI Worker (FFW-BG2): pick, lift and place in a factory, on top of robot_agent.

## Run the tests

```bash
make test
```

## Run

Needs docker (your user in the `docker` group), and robot_body, robot_agent and embodiplan next to this repo (or
`*_DIR=` words).

```bash
make install            # image aiworker:humble, container aiworker_humble, aiworker_venv
make run SIM=mujoco     # ends with RUNNING aiworker mujoco: ... stop: make terminate-mujoco  (or FAILED ...)
make terminate-mujoco   # stops only what we started
```

`make run`, `status`, `logs` without `SIM` mean the real robot; the container `aiworker_jazzy` runs the real motion service (9010, starts DISARMED) and the API (8210) for the FFW-SG2 over rmw_zenoh (`docs/real_robot.md`; not verified against a robot).
`make terminate <port>` (PORT=<n> also works) stops whatever listens on that TCP port, real or sim, and ignores `SIM`: real 8210 (+ service 9010), mujoco 8211, issac 8212 (or `make terminate-issac`); the scene server of `make run SIM=mujoco|issac` is a second listener (9011 humble, 9012 jazzy). It stops any process on that port, not only ours (owner's decision), also another user's sim: to stop your own sim use `make terminate-<mode>`.
The simulator: `make sim` (stop: `make terminate-mujoco`; also `sim-status`, `sim-logs`) or `make run SIM=mujoco|issac`. `ROS_DISTRO` alone no longer starts a sim. Details: `docs/commands.md`.
Recording real two-arm training data for pi0.5 on the FFW-SG2: `docs/real_data_pi05.md` (variant `variants/ffw_sg2_pi05.yaml`).
