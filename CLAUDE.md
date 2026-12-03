# aiworker_robot

- Purpose: Robot package, simulation and VLA training for the ROBOTIS AI Worker (FFW-BG2): pick, lift and place in a factory, on top of robot_agent.
- Tests: `make test` (must be green before any change is called done)
- robot_body (its `mk/robot.mk` is the run/sim dispatch): until its `integration` branch is merged, set `ROBOT_BODY_DIR=<its folder>`; without it the Makefile/door tests skip with a note, `make ci` fails (REQUIRE_ROBOT_BODY=1).
- Code: `aiworker_robot/`; tests: `tests/`
- Do not edit an existing test to make it pass; ask first.
- Run convention: `make run|status|logs` without SIM = the real robot (refused: no launcher yet); the sim needs `SIM=mujoco|issac` or `make sim|sim-status|sim-logs`; `ROS_DISTRO` no longer implies a sim; `make terminate <port>` stops ANY listener on that port (real 8210, mujoco 8211, scene 9011 humble / 9012 jazzy; `SIM=issac` is a live service, API 8212, stop with `make terminate-issac`; no default, ignores SIM) (`docs/commands.md`).
