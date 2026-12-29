# aiworker_robot

- Purpose: Robot package, simulation and VLA training for the ROBOTIS AI Worker (default FFW-SG2, selectable FFW-BG2): pick, lift and place in a factory, on top of robot_agent.
- Default robot: the SG2 (`ffw_sg2`); `ROBOT=ffw_bg2` selects the BG2 (SIM=issac keeps the BG2). Both share port slot 1 (API 21020 real / 21021 mujoco / 21022 issac, service = API+1000; ROS domain 41 for the sim's rclpy nodes; container/scene domain 51 humble / 52 jazzy, see `docs/commands.md`): never run together (`docs/commands.md` "The two robots").
- Tests: `make test` (must be green before any change is called done)
- robot_body (its `mk/robot.mk` is the run/sim dispatch): found by `ROBOT_BODY_DIR`, else the importable one, else `../robot_body`; without it the Makefile/door tests skip with a note, `make ci` fails (REQUIRE_ROBOT_BODY=1).
- What is shared with the other robots and what this repo only declares: robot_body `docs/design_rules.md`.
- Code: `aiworker_robot/`; tests: `tests/`
- Do not edit an existing test to make it pass; ask first.
- Run convention: `make run|status|logs` without SIM = the real robot SG2 (`mk/real.mk`, `docs/real_robot.md`); the sim needs `SIM=mujoco|issac` or `make sim|sim-status|sim-logs`; `ROS_DISTRO` no longer implies a sim; `make terminate <port>` stops ANY listener on that port (real 21020 + service 22020, mujoco 21021, scene 22021; `SIM=issac` is a live service, API 21022, stop with `make terminate-issac`; no default, ignores SIM) (`docs/commands.md`).
- Results and what is not verified for the SG2-sim work: `docs/MAP.md`.
