# aiworker_robot

Robot package, simulation and VLA training for the ROBOTIS AI Worker (FFW-BG2): pick, lift and place in a factory, on top of robot_agent.

## Run the tests

```bash
make test
```

## Run

`make run`, `terminate`, `status`, `logs` without `SIM` mean the real robot; there is no launcher in this repo yet, so they refuse with a message (nothing is touched).
The simulator: `make sim` (stop: `make sim-terminate`, then `sim-status`, `sim-logs`) or `make run SIM=mujoco|issac`. `ROS_DISTRO` alone no longer starts a sim. Details: `docs/commands.md`.
