# aiworker_robot

Robot package, simulation and VLA training for the ROBOTIS AI Worker (FFW-BG2): pick, lift and place in a factory, on top of robot_agent.

## Run the tests

```bash
make test
```

## Run

`make run`, `status`, `logs` without `SIM` mean the real robot; there is no launcher in this repo yet, so they refuse with a message (nothing is touched).
`make terminate <port>` (PORT=<n> also works) stops whatever listens on that TCP port, real or sim, and ignores `SIM`: real 8210 (no launcher yet), mujoco 8211 (issac 8212 is reserved, nothing listens: stop the Isaac view with `make terminate-issac`); the scene server of `make run SIM=mujoco` is a second listener (9011 humble, 9012 jazzy). Stopping a whole `make run SIM=mujoco` takes two ports: `make terminate 8211 9011`. It stops any process on that port, not only ours (owner's decision).
The simulator: `make sim` (stop: `make terminate 8211 9011`; also `sim-status`, `sim-logs`) or `make run SIM=mujoco|issac`. `ROS_DISTRO` alone no longer starts a sim. Details: `docs/commands.md`.
