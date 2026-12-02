# aiworker_robot

- Purpose: Robot package, simulation and VLA training for the ROBOTIS AI Worker (FFW-BG2): pick, lift and place in a factory, on top of robot_agent.
- Tests: `make test` (must be green before any change is called done)
- robot_body (its `mk/robot.mk` is the run/sim dispatch): until its `integration` branch is merged, set `ROBOT_BODY_DIR=<its folder>`; without it the Makefile/door tests skip with a note, `make ci` fails (REQUIRE_ROBOT_BODY=1).
- Code: `aiworker_robot/`; tests: `tests/`
- Do not edit an existing test to make it pass; ask first.
- Run convention: `make run|terminate|status|logs` without SIM = the real robot (refused: no launcher yet); the sim needs `SIM=mujoco|issac` or `make sim|sim-terminate|sim-status|sim-logs`; `ROS_DISTRO` no longer implies a sim (`docs/commands.md`).
