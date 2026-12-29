# Changelog

## 2026-12-29: ports 21000
- SG2/BG2 (slot 1): real API 21020, motion service 22020, sim API 21021 (mujoco) / 21022 (issac), scene 22021 / 22022
  by sim mode (no longer by ROS release). Needs the robot_body with the same table. A service still running on the old
  ports must be stopped and started again.

## 2026-12-28: `vla_bin` / `vla_bin_mix` `hold_right=True` (untested on the robot)
- Real motion service: leaves at most 3 s after SIGTERM and logs its closing steps.
- `make run` on the real robot: the old API closes open connections after 2 s, stop times are printed, and a running episode save is waited for.
- `to_train`: "No" deletes the episode instead of moving it to `trash/`.
- Default off: the right arm waits at a high pose until the left gripper has grasped. See docs/vla_bin.md.

## 2026-12-28: `make bin-data-clean`
- A cleaned copy `<name>_clean` of raw bin episodes: pauses, dithering, dips and low right hand, light smoothing, optional
  speed-up, cameras at 15 Hz; the source is only read. See docs/vla_bin.md. No unit tests yet.

## 2026-12-28: `vla_bin` / `vla_bin_mix` `to_train=True`, `vla_review`, start from `ready_back` (untested on the robot)
- `to_train=True` (default off) records the run as a raw training episode (the demos' format, written by robot_teleop's
  `EpisodeWriter`) under `aiworker_data/vla_train/<task>_<yymmdd>_policy_<model>/`. No `DONE` until reviewed.
- New skill `vla_review` and three buttons: "Dùng (tốt)", "Dùng (lượt sửa)", "Bỏ" (moves to `trash/`).
- `ready_back` is now an accepted start pose of `vla_bin` / `vla_bin_mix` (same 0.15 rad margin).
- Needs robot_teleop with `EpisodeWriter.finish(done=False)` (its branch `no-done`) next to this repo.
- `docs/vla_lessons.md` section 11: the first real-robot runs.
- The episode is saved in the background (the run answers at once), the run's result offers the review `choices`, and the folder
  name passes the Data tab's dataset-name rule.

## vla-mix (2026-12-28): skill `vla_bin_mix`, untested on the robot
- `vla_bin_mix` is `vla_bin` with two served SmolVLA policies switched by phase (absolute `sg2-smolvla-1223`, relative
  `sg2-smolvla-rel` for the grasp and the handover; `relative=` chooses). See docs/vla_bin.md. **Not tried on the real robot.**
- `vla_bin` is unchanged in behaviour: its run moved into `drive()`, which both skills call.

## vla-timeout (2026-12-24): a run that hits the time limit is a failure
- `vla_bin` `require_done` is True by default: a real run that reaches the time limit without being seen done fails with
  "time limit reached, not confirmed done". `require_done=False` keeps the old success. Untested on the robot.

## ai-cards-common (2026-12-24): the AI cards come from robot_agent
- `AI_CARDS` is `{}`: `vlm`, `stt`, `detector`, `vla` are robot_agent's common cards. A saved `vla_bin` card becomes `vla`
  (url and model kept, `vla_bin` still answers). Needs the robot_agent with the common cards: update it first, else this
  robot has no card at all.
- `find`, `pick`, `place` (card `detector`) and `vla_bin` (card `vla`) take `model='default'` or a name added on the
  dashboard. `vla_bin` tries a named model's lines in order before the run and keeps that server.

## configs-home (2026-12-23): `aiworker_robot/configs/` is the only config home
- The real robot and every sim read and write `configs/common/` and `configs/locations/<site>/` (tracked), no longer
  `sim/out/*/configs`; old run folders are not read. Needs robot_body with `config_dir(package_dir=)`.
- ONE button file `configs/common/buttons.json` (the latest shared set); the root copies, `sim/out/shared_buttons` linking
  and the sims' `Task` group are gone. A sim writes its runtime files under `<host>-<site>`.

## data-dirs (2026-12-22)
- The recorder writes to `../aiworker_data/vla_train`, `vla_bin log=True` to `../aiworker_data/vla_runs` (were `/nas/vla_data` and
  `../vla_bin_runs`; nothing was moved). Two tests pin the old paths and are red.

## shared-buttons-10cm (2026-12-22)
- Arm L, Arm R and Arm buttons move 10 cm a press (were 5 cm, labelled 5mm).
- Run folders under sim/out share `sim/out/shared_buttons` (the real robot and the sims edit one file); the old files are kept as
  `*.before-shared`.

## common-buttons-75 (2026-12-22): the lab's edited buttons are the shipped set
- `configs/buttons.json` holds the 75 buttons of the lab dashboard (real and sim start from it; a sim also gets the scene tasks). A run
  folder whose copy was never edited takes it at the next start; an edited one keeps its own. Tests that pin the old set are red.

## vla-bin-any-start (2026-12-22): `vla_bin` option `any_start`
- `any_start=True` runs from a pose outside the training start poses (default off: refused). end.txt names the joints. Untested on the robot.

## box-offline-deps (2026-12-22): make run installs what the robot's image lacks
- On the robot PC `websockets` (camera tiles were all 'connection error') and `mujoco` (movel, movet refused) are installed into
  our container from `../aiworker_data/wheels`. `make wheels` fetches them.

## real API open by default (2026-12-22)
- `make run` of the real robot listens on 0.0.0.0 (robot_body's `REAL_API_HOST`); `API_HOST=127.0.0.1` closes it. The motion service stays on
  loopback. There is no login.

## use-shared-guard (2026-12-22): the getter and the `joint_trajectory` guard are robot_body's
- `motion(node)` and the guard of user-added connections now come from robot_body (`skill/motion_agent.motion`,
  `skill/trajectory_guard.py`); same behaviour, same names here. `vla_arm` stays here. Needs the robot_body that has them:
  merge robot_body first.

## node.agents merge (2026-12-22): http stays the default; the vla_arm guard caps the speed
- `AIWORKER_MOTION` is `http` unless said (`make run AIWORKER_MOTION=inproc` for one process): inproc has not run on the robot.
- The `vla_arm` guard cuts a target to 0.1 rad from the arm per goal (vla_bin's 1 rad/s over 0.1 s) and raises a shorter time to 0.1 s.

## skills-node-agents (2026-12-22): skills use `node.agents`; the real motion service runs inside the API
- New switch `AIWORKER_MOTION=inproc|http`: inproc is the DEFAULT on the real robot (no port 9010; same safety layer, DISARMED at start,
  same latch file), http elsewhere (two processes as before). `make status|logs`, the run verdict and `make terminate` follow it. Without
  one python for both, `make run` says so and uses http. `GET /motion/safety` (inproc) is new.
- The skills, adapter hooks and name map reach the robot through `node.agents['safe_motion']` (else a client of the process).
- `vla_bin` in the agent uses the node's connections; new real-site publishers `vla_arm_l_cmd` / `vla_arm_r_cmd` (guard `vla_arm`). The
  head camera and a terminal run keep the own rclpy node; `AIWORKER_VLA_IO=rosio` restores it for everything.
- New guard `joint_trajectory` for connections the user adds (`docs/real_robot.md`).
- Fix: an API started over a latched REAL service now starts latched too (the service says `estop`, only `estopped` was read).
- Tests on fakes only. Not run: rclpy, the robot, the robot PC, the containers, rates.

## real-box-root (2026-12-22): the robot PC's container runs as root
- The API died there with `PermissionError ... cython.py`: the image's python has files only root may read. Measured on the robot PC
  as root: the API answers 5.2 s after start. A container made before this needs `docker rm -f aiworker_jazzy` once.

## real-run-robot-box (2026-12-22): make run on the robot PC uses its own container from the robot's image
- New runner `robot` (the robot PC: the container `ai_worker` is there): `make run` makes `aiworker_jazzy` from that image and runs
  both servers in it; the router default there is `tcp/127.0.0.1:7447`, pid files and logs in `sim/out/robot_pc`. Not run on the robot.

## real-run-on-robot-pc (2026-12-22): `make run|status|logs` of the real robot also run directly on the robot PC
- New `sim/scripts/real_runner.sh` picks the runner by facts: container `aiworker_jazzy` exists -> container (unchanged); else ROS 2 on this host (`$ROS_SETUP` file or `python3` imports `rclpy`) -> host; else docker present -> container ("not running" as before); else a clear error. No new switch variable.
- `mk/real.mk`: first line of run|status|logs is `aiworker real: runner=... (why); domain, rmw, router`; host mode calls `run_real.sh` with `env ...` instead of `docker exec`; `run_real.sh` takes `REAL_RUNNER=host` (no `/venv`, python3 or `PY`).
- On the robot PC the owner sets `REAL_ZENOH_ENDPOINT`. New tests `tests/test_real_run_host.py` (14, fakes only). Nothing was run on the robot PC. Docs: `docs/real_robot.md`, "Running on the robot PC".

## vla-bin-release-stop (2026-12-21): `vla_bin` smooths by default (0.5) and ends 1 s after the right gripper dropped the bottle
- `vla_bin` default `smooth` is 0.5 (was off; `smooth=1` turns it off). Runs of 2026-12-21 with 0.5 jittered 0.031-0.040 (SmolVLA without: 0.066-0.106; demos 0.010).
- New option `release=S` (default 1 s, 0 = off): the right gripper closed for 0.5 s after the left one let go, then opened (the bottle is dropped); the run ends S seconds later even while the arms move. Replayed on the 20 runs of 2026-12-21: it ends 13 of them at 22-28 s (3-6 s before the stillness rule, and before the second grasp of 2 runs, 08:12 and 07:26); none of the 7 runs that never dropped the bottle ended. The old stillness rule stays as the fallback; `stop=False` turns both off.
- `end.txt` ends with `; steps N|all; smooth A|off; release S|off`. New tests `tests/test_vla_done_release.py` (8); `test_vla_bin_smooth` expects the new default. Untested on the real robot.

## arm-r-copy-and-both-arms (2026-12-21): Arm R is a copy of Arm L, the group Arm moves both arms
- `configs/buttons.json`: the group `arm_r` has the labels, the order and the plans of `arm_l` for the right arm (13 buttons; new `x-5mm`, `x+5mm`; `up`, `down`, `to left`, `to right` are now `z+5mm`, `z-5mm`, `y+5mm`, `y-5mm`; the ids stay). The group `Arm` (id a3bb33c0) gets `forward`, `backward`, `tool-30`, `tool+30`, `ready`: each is the left plan and the right plan joined by `&&` (the plan engine runs them in parallel). Untested on the real robot: with both arms moving at once nothing checks the distance between the hands.
- New test `tests/test_arm_buttons_both.py` (5). The real robot's run folder (8210) was changed the same way by hand; backup `buttons.json.before-arm-copy-20261221`.

## vla-bin-smooth (2026-12-21): `vla_bin` option `smooth`, and `steps` and `smooth` named in end.txt
- `vla_bin(..., smooth=A)`: each ARM target sent is A times the new policy target plus (1 - A) times the one sent before (A above 0, at most 1; the grippers are not smoothed; default None = off, 1 = off). Reason: on 2026-12-21 the SmolVLA runs jittered 7-10 times the demos (second difference 0.066-0.106 against 0.010; pi0.5 0.016-0.019) and the early end never came because the arms never stood still (smallest 2 s range 0.14-0.19 rad against the 0.10 tolerance); on the recorded targets A=0.3 gave jitter 0.019 and a 2 s range of 0.09-0.10.
- `end.txt` ends with `; steps N|all; smooth A|off`, so a run says which options it had.
- New tests `tests/test_vla_bin_smooth.py` (7). Untested on the real robot.

## safety-buttons-in-ready (2026-12-21): the Safety group is gone, its four buttons open the Ready group
- `configs/button_groups.json`, `configs/buttons.json`: Disarm, STOP, Safety status and Arm are in group `ready` (first four); the group `safety` is dropped; `ready` is named "Ready · Physical AI Manager or this UI, one at a time" so the warning stays on screen.
- A run folder of an earlier start keeps what it has (its own `safety` group); the dashboard files of the real robot's run folder (8210) were changed by hand, backups `*.before-ready-merge-20261221`.
- Tests changed with it: `test_real_run`, `test_sg2_buttons`, `test_group_rename`, `test_site_no_repeated_buttons` (now on the group `base`). `test_site_seed_golden`'s golden file is NOT regenerated (it was red before).

## vla-lessons-2 (2026-12-21): the seed, hiding-level, auxiliary-task, learning-curve and centimetre-ruler rounds
- `docs/vla_lessons.md`: a plain-words summary on top; tables for the SmolVLA seeds (hidden 50% 0.057-0.062 against not hidden 0.087-0.095), the hiding levels, the auxiliary task (no gain), the learning curve and the centimetre ruler (grasp and handover); lessons 13-17; next steps rewritten (real-robot trial, the last approach, more demos per position). Docs only; nothing tried on the real robot.

## vla-bin-steps (2026-12-20): `vla_bin` option `steps`
- `vla_bin(..., steps=N)` passes `execute_steps=N` to vlaserve's `ChunkExecutor`: only the first N actions (1 to 100) of each chunk run before a new chunk replaces the rest. Default None = the whole chunk, as before. Tests: `tests/test_vla_bin_steps.py`. Not tried on the real robot; the idea is to see whether a policy that looks at the cameras more often follows the bottle better.

## vla-lessons (2026-12-20): what the VLA rounds of 12-20 December taught
- New `docs/vla_lessons.md`: the data facts (left arm grasps, grasp pose follows the bottle with R2 0.77), the result table of ACT, SmolVLA and pi0.5 on the grasp-time probe, 12 lessons (measure at the grasp moment, hide the joint state during training helps SmolVLA and not pi0.5, coordinates and masking do not help, eval loss is a weak guide), the mistakes of the analysis and the next steps. Documentation only: no code changed, no tests run; every number is offline, one seed, 8 validation episodes.

## sim-rate (2026-12-20): the SG2 sim runs SIM_RATE sim seconds per wall second
- `MujocoLink` (`real/mujoco_link.py`): constructor `rate` (default 1); the physics thread's wall period is `TICK_S / rate` (the "far behind: do not catch up" rule is unchanged, in wall seconds); hooks `set_rate` / `rate` / `achieved` (robot_body `SimRateHooks`, a `RateMeter` fed with sim time per tick under a lock). `real/__main__.py`: `resolve_link_rate` (`resolve_rate(os.environ, 'sim')` for `--link mujoco`: default 2; `'real'` otherwise: `ROBOT_BODY_SIM_RATE` != 1 stops the start with one `FAILED` line). `real/service.py` `/health` adds `health_fields(link)`: `sim_rate` and `sim_rate_achieved` for the sim link, nothing for a real or fake link.
- Timers: goals and physics are in sim seconds (a goal's deadline is `data.time`-based); the service waits, `stale_s`, the goal deadline, `settle_s`, base duration and watchdog are wall seconds against wall stamps (`link.now()`), so unchanged. One fix: `send_base_velocity` scales the velocity by `1/rate` (the base driver plans distance in wall seconds, so the base would go `rate` times too far). `--sim-speed` is untouched.
- Design choice: in the sim the base velocity is scaled by 1/rate (the distance stays correct, the base is not sped up).
- `mk/mujoco.mk`: `SCENE_CALL` forwards `SIM_RATE` as `ROBOT_BODY_SIM_RATE` (only when set); before, `make run SIM=mujoco SIM_RATE=2` did not reach the service. Test: `tests/test_box_wiring.py`.
- `robot.yaml` `behaviours.sim_rate: override` (`source: assumed`, our design decision; ref `tests/test_sim_rate.py`); golden dumps `tests/data/declarations/*.json` rewritten ON PURPOSE (`tools/dump_declarations.py --write`): all four gain `behaviours.sim_rate`, additions only. New `tests/test_sim_rate.py`. README "Sim rate".

## shadow-camera-suffix (2026-12-20): the shadow's cameras named `<camera>_shadow` on the real robot's dashboard
- New env `AIWORKER_SHADOW_CAMERAS_URL` (the shadow's scene service) on the API process (`serve --camera-kind http`): `site.shadow_camera_connections` adds `head_cam_shadow`, `wrist_l_cam_shadow`, `wrist_r_cam_shadow`, `overview_shadow`, polled from the shadow, after the real cameras (which keep their names). Unset = byte-identical connections. Tests: none (owner skipped them); checked live on a stand-in plus a shadow.

## behaviours-declared (2026-12-19): robot.yaml says what the service does with robot_body's common behaviours
- New `behaviours:` block in `robot.yaml` (all variants; `source: assumed`): `command_guard: partial` (joint commands are asked through `guard_from_env`, gripper commands are not, the SG2 shadow's surroundings check only warns) and `estop_latch: override` (`RealApi` keeps its own `LatchFile`, proven by `tests/test_real_safety.py`, not robot_body's latch). `shadow:` stays in `variants/ffw_sg2.yaml`; BG2, pi05 and SH5 declare no shadow on purpose, so the card item `behaviours.declared` stays MANUAL for them (it names `shadow`); for the SG2 it is PASS.
- `check_service_wiring` cannot see this wiring in one module (`real/__main__.py` calls `guard_from_env`, the routes come from `shadow_service_class` in `real/shadow_hooks.py`); the test runs it on both and pins the one-module result.
- Golden dumps `tests/data/declarations/*.json` rewritten ON PURPOSE (`tools/dump_declarations.py --write`): all four gain the `behaviours` key, additions only. New `tests/test_behaviours_declared.py`. No existing test edited. Not run: a live service, a real robot, a shadow with `RECON_MODE=block`.

## sg2-command-guard (2026-12-19): the SG2 service refuses a lead command that self-collides in the shadow
- `RealApi.command_guard` (default None) is asked with the planned joint target (`plan.expected`, after the clip; a gripper move is not asked) before anything is sent; a reason becomes `rejected` / `unreachable` with robot_body's text `self-collision in the shadow sim: A vs B`. `real/__main__.py build` sets it from `robot_body.shadow.hooks.guard_from_env(os.environ)`: only with `ROBOT_BODY_SHADOW_URL` (the shadow's address); `ROBOT_BODY_SHADOW_GUARD=0` warns only; a silent shadow lets the command go on with a warning. Without the variable nothing changes. Needs the robot_body commit that adds `guard_from_env` (merge robot_body first).
- Tests: `tests/test_sg2_command_guard.py` (SG2 scene, in-process shadow on a loopback port: `lift_joint` -0.25 refused naming both pairs, -0.20 accepted, guard off, silent shadow, no variable; skips without the models). No existing test edited. NOT run: a live service.

## sg2-collision-golden (2026-12-19): golden self-collision and surroundings poses of the SG2 shadow
- `tests/test_shadow_hooks.py` `Sg2GoldenCollision` (skips without the ROBOTIS models): `lift_joint` -0.25 (inside its range [-0.5, 0]) gives `base_link` vs `gripper_l_l2` and `gripper_r_r2`; -0.20 and 0.0 are clear. With RECON, a cloud point 0.17 m (+y) from `arm_l_link4` at the all-zero pose is a hit named `arm_l_link4` (-0.0117 m in the live run); 0.25 m and 5 m away are clear. Found on a live SG2 stand-in + shadow (ports 9031 / 9021); the old crossed-arm pose (16 pairs) needs `arm_l_joint2` < 0, which is outside the model's range, so it is not used.
- Finding, not fixed: the SG2 service (`RealApi`, not robot_body's `RobotAPI`) has no `command_guard`, and `real/__main__.py` never calls `robot_body.shadow.routes.attach`: a colliding lead command is not refused by the shadow check (the lift was only stopped at -0.237 by the sim's own contact: `blocked`).

## shadow-hooks-sg2 (2026-12-19): the SG2 sim can be a shadow, through robot_body's common hooks
- New `aiworker_robot/real/shadow_hooks.py`: `Sg2ShadowHooks` (robot_body's `ShadowHooks` over a `MujocoWorld`; follow by joint name and gripper width, self-collision on a COPY of the data via `robot_body.shadow.guard`, surroundings via `robot_body.shadow.recon` with `ROBOT_BODY_RECON=1`, no map) and `shadow_service_class`. `MujocoLink.hold(positions)` lets the servos keep a pose that was taken.
- `python -m aiworker_robot.real --link mujoco` with `ROBOT_BODY_SHADOW=1` adds `/shadow/state|check|cloud|status`; without the variable nothing is imported or changed. `variants/ffw_sg2.yaml` declares `shadow: {support: partial, source: assumed}`; the BG2 stays undeclared. Existing tests changed ON PURPOSE (owner said yes): `tests/test_declaration.py` lets a variant file carry `shadow`; the golden files `tests/data/declarations/*.json` were rewritten (`tools/dump_declarations.py --write`) for robot_body's new `shadow` key (`{}` for BG2, pi05, SH5). README "Shadow": how to start one by hand.
- Tests: `tests/test_shadow_hooks.py` (robot_body's contract suite on a tiny model and on the SG2 scene when the models exist; no routes without the variable; status with it). NOT run: a live shadow, a container, a real robot.

## powerful-machine-plan (2026-12-19): proposal for a 192 GB GPU machine
- New `docs/powerful_machine_plan.md`: what the 24 GB runs (pi0.5 v5 and v6, ACT, SmolVLA) showed, the calibrated head-image, all-camera and joint-state swap numbers, the bottle position spread of the 59 episodes, and the runs worth doing on a larger machine. Documentation only: no code changed, no tests run; the memory numbers for the larger machine are estimates.

## use-body-shared (2026-12-18): the shared run-folder behaviour and the sim speed factor live in robot_body (rule R16)
- `site.py` no longer carries its own `write_shipped_copy`, `sim_button_file` and the skill-registry code: it calls `robot_body.launch.site` (`write_shipped_copy`, `shipped_buttons`, `add_missing_skills`) and passes `extra_buttons` (the scene tasks) to `write_folder` for every sim. Needs the robot_body of the same date (branch shared-run-folder).
- `python -m aiworker_robot.real --sim-speed F` (sim only; `run_scene.sh` passes `${SIM_SPEED:-3}`): speed limits x F, minimum command time / F, profile caps x F. This replaces the `SIM_MAX_SPEED_*`, `SIM_STEP_*`, `SIM_MIN_DURATION_S`, `SIM_PROFILE_CAP_SCALE` variables of sim-3x (same numbers at the default 3). `SIM_SPEED=1` gives the robot's own pace.
- Tested: syntax and a seeding smoke against the new robot_body (real 64 buttons, SG2 and BG2 sim 67 with `task`; a 16-skill registry becomes 27). The aiworker test suite was NOT run; tests that pin the earlier shared set still fail.

## sim-3x (2026-12-18): the SG2 sim moves 3x as fast as the robot
- `sim/scripts/run_scene.sh` defaults: step 0.1 rad / 0.02 m (as the robot), minimum command time 0.167 s (robot 0.5 s), speed 0.9 rad/s / 0.09 m/s (robot 0.3 / 0.03), profile caps x3. Effective speed: 0.1 rad per 0.167 s = 0.6 rad/s against the robot's 0.2; lift 0.09 against 0.03 m/s (from the formulas in `real/safety.py`).
- NOT tested (/no-test-merge): `bash -n`; speed not measured in a live sim.

## sim-2x (2026-12-18): the SG2 sim moves 2x as fast as the robot, no more
- `sim/scripts/run_scene.sh` defaults: step 0.1 rad / 0.02 m (as the robot), minimum command time 0.25 s (robot 0.5 s), speed 0.6 rad/s / 0.06 m/s (robot 0.3 / 0.03), profile caps x2 (so 0.5 and 0.05 do not bind). Effective speed: 0.1 rad per 0.25 s = 0.4 rad/s against the robot's 0.2 rad/s; lift 0.06 against 0.03 m/s. (sim-fast had set 1.8 rad/s, step 0.5, minimum 0.1 s: too fast.)
- NOT tested (/no-test-merge): `bash -n`; the speed is computed from the formulas in `real/safety.py`, not measured in a live sim.

## sim-fast (2026-12-18): the SG2 sim really moves fast (the speed cap alone did nothing)
- Why the earlier raise of `--max-speed-*` changed little: the time of a move is `min(cap, profile max_velocity)` (0.5 rad/s, 0.05 m/s in `profile/ffw_sg2.yaml`), each command moves at most `step_rad` (0.1) and lasts at least `min_duration_s` (0.5 s), so about 0.2 rad/s at best.
- `SafetyConfig.profile_cap_scale` (default 1: no change) multiplies the profile's `max_step` and `max_velocity`; new flags `--profile-cap-scale` and `--min-duration-s` of `python -m aiworker_robot.real`.
- `sim/scripts/run_scene.sh` (SG2 sim only): step 0.5 rad / 0.1 m, minimum 0.1 s, profile caps x40, speed 1.8 rad/s / 0.18 m/s (env `SIM_STEP_RAD`, `SIM_STEP_M`, `SIM_MIN_DURATION_S`, `SIM_PROFILE_CAP_SCALE`, `SIM_MAX_SPEED_*`). The real robot's start line is not changed.
- NOT tested (/no-test): syntax and a smoke of the caps. Not measured: whether the servos follow without overshoot at these speeds.

## sim-faster-x2 (2026-12-18): the SG2 sim limits are doubled again
- `sim/scripts/run_scene.sh`: default `SIM_MAX_SPEED_RAD_S` 1.8 and `SIM_MAX_SPEED_M_S` 0.18 (6x the robot's 0.3 and 0.03; they were 0.9 and 0.09). The step limit stays 0.1 rad per command.
- NOT tested (/no-test-merge): `bash -n` and a live sim start; whether the servos follow 1.8 rad/s without overshoot is not measured.

## sim-faster-limits (2026-12-18): the SG2 sim moves 3x faster than the robot's limit
- `sim/scripts/run_scene.sh` starts the SG2 sim service with `--max-speed-rad-s 0.9 --max-speed-m-s 0.09` (env `SIM_MAX_SPEED_RAD_S`, `SIM_MAX_SPEED_M_S` change them). The step limit (0.1 rad, 0.02 m per command) and the real robot's 0.3 / 0.03 stay. Times measured in the sim are therefore shorter than on the robot.
- NOT tested (/no-test): `bash -n` only; not run in a live sim until the next start.

## buttons-from-8210 (2026-12-18): the shared button set is the real robot's own
- `configs/buttons.json` / `button_groups.json` are now the set the real robot's run folder (`sim/out/real_api_8210/configs/common`) holds: 64 buttons, 9 groups, including the owner's own (group `Arm`, `pre_ready`, `home`, state buttons). The four Safety buttons that stood there three times were kept once (first id wins). Every site (real, SG2 sim, BG2 sim) starts from it; a sim adds the group `task`.
- NOT tested (/no-test-merge): syntax plus the seeding smoke. Tests that pin the earlier shipped set (button counts, ids, groups) are NOT updated and will fail. A run folder whose files were edited keeps them; an unedited copy is refreshed at the next start.

## skills-overview-fix (2026-12-18): the run folder's skill registry follows the shared table; the SG2 sim publishes the overview camera
- `site.add_missing_skills`: every start adds the skills of `configs/skills_config.py` that the run folder's `common/skills.json` lacks (the agent reads that file, so an older folder had no `robot_arm`, `robot_safety`, `move_base`, `vla_bin`, `navigate_to`, so the Arm button failed with "No skill robot_arm"). Existing entries and the user's additions stay.
- `sim_ros_backend.with_overview_camera`: the bridge of a sim publishes `/sim_overview/color/image_rect_raw` (the dashboard's overview tile) from a COPY of the profile body with the sim-only camera; `profile/ffw_sg2.yaml` stays the real robot's facts, so no test about the profile changed.
- NOT tested (/no-test): syntax plus a smoke (the stale 16-skill file becomes 27 and a second run adds none; the SG2 body gets the fourth camera). Not seen yet: the overview tile in a running sim.

## sim-view-common-refresh (2026-12-18): the 3D window of VIEW=1, and run-folder copies of the shared files follow the shipped ones
- `MujocoLink` (the SG2 sim, `--link mujoco`) opens robot_body's MuJoCo viewer when `VIEW=1` (before, nothing in this service read VIEW). A window that cannot open is logged and the sim runs on.
- `site.write_shipped_copy`: `buttons.json`, `button_groups.json` and `skill_configs.json` of a run folder are replaced by the new shipped text at every start while they still equal the copy written last (recorded in `<name>.shipped`); an edited file, or one written by an older start (no record), stays. The agent still reads the run folder's copy, not the repo file.
- NOT tested (/no-test): syntax plus two smokes (refresh logic, seeding for real, SG2 sim, BG2 sim). The window itself was not seen opening.

## common-from-real (2026-12-18): the real robot's buttons, skills, cards and taught values are the common part
- ONE button set for every site: `buttons.json` / `button_groups.json` are the former `*_real.json` (the BG2 sim's own set is gone). A sim site adds the group `task` (find, pick, place) from `scene_task_buttons.json`; the real robot has none.
- ONE skill table and manifest for every site (`service_skills_wanted` removed): robot_arm/disarm/stop/safety, move_base, vla_bin, navigate_to are listed everywhere and answer with their own error where the route or hardware is missing. The `detector` AI card is declared everywhere.
- Common values read (GET) from the running real agent: `ARM_CONFIGS` poses ready, pick_ready, pre_ready, home and `HEAD_CONFIGS` pitch down 35. The SG2 gate (`AIWORKER_PROFILE`) stays: the BG2 profile keeps empty groups.
- NOT tested (/no-test-merge): only syntax and a seeding smoke ran. Tests that pinned the old split (41 sim buttons, no safety group in the sim, skills only in real mode, no detector card on the real robot) are NOT updated and will fail until they are.

## vla-green-prompt (2026-12-18): `vla_bin` defaults to "bin the green bottle" and accepts the 12-18 start pose
- Default prompt `bin the green bottle` (the task of `sg2_bin_v5_green`); `bin the bottle` (v3 / v4 models) is still accepted when typed, any other prompt is refused. Run the old aliases with the old prompt and the new alias with the new one: the skill does not check that the model matches the prompt.
- `start_pose_problems` accepts any of the start ranges: the old one (pre_ready) and `CONFIG['start_extra']` (the single start pose of the 59 episodes of 2026-12-18, joint1 about 18 deg).

## vla-model-name (2026-12-18): `vla_bin` names the served model
- The answer (`msg` ends with `model <name>`, field `model`) and `end.txt` of the run folder name the model that ran. A run on 2026-12-18 used `sg2-bin` while `sg2-bin-v4` was meant; the AI card `vla_bin` (Connections -> AI) decides the name. Fakes only.

## box-member (2026-12-17): `make test` / `ci` can run in the shared sim box
- `make test` (and `ci`) can run in robot_body's shared sim box (`IN=auto|box|host`, makekit part `container`). `auto` uses the box only when `robot_body.box check` is green, else the host as before (one `IN=auto:` line on stderr).

## vla-missoff (2026-12-16): the missed-grasp stop is off unless `miss=True`
- A real run holding the bottle by the neck (1.02 rad) was stopped as a miss: the gripper position alone cannot tell.

## vla-miss (2026-12-16): a missed grasp ends the run
- The gripper closed on nothing -> stop, "missed grasp". Replayed on 9 real logs: 5 misses caught, 3 successes untouched, 1 slip after a hold not caught. Not on the robot yet.

## vla-endlog (2026-12-16): the run log says why the run ended
- `end.txt` in the run folder: the done reason, the time limit, or the error (E-STOP, silent camera, jump) and the actions sent. Fakes only.

## vla-done2 (2026-12-16): the early end waits for the hand that still holds
- Done = no gripper still closed (handover), stillness tolerance 0.05 -> 0.10 rad. From a real run (bottle binned at ~36 s, ran to 70 s): replayed, it stops at 38 s. Not on the robot yet.

## vla-args (2026-12-16): `vla_bin` arguments `still=` and `log=`
- `still=N` (seconds of stillness for the early end, default 2, 0 < N <= 30); `log=True | <folder> | False` (default off; True writes under VLA_BIN_LOG_DIR or `../vla_bin_runs`; an unwritable folder refuses the run before the robot moves). Fakes only; not on the robot.

## vla-donestop (2026-12-16): `vla_bin` runs 70 s and ends when the task is done
- Default `seconds` 30 -> 70 (the episodes last 29-61 s). New `_vla_done.py`: the run ends when a gripper closed and opened again and the arms stood still 2 s; params `stop=False` (off) and `require_done=True` (the cap is a failure). Tried only with fakes; not on the robot.

## vla-register (2026-12-16): `vla_bin` is in the skill table of the real robot
- `real_pack.VLA_SKILL_CONFIGS`, added to `SKILL_CONFIGS` only when AIWORKER_REAL_ROBOT is set; in no manifest (no existing test changed). `tests/test_vla_register.py`. Not tried through the agent or the dashboard yet.

## vla-rosio (2026-12-16): `vla_bin` robot side: cameras, joint state, commands at 15 Hz
- New `aiworker_robot/skills/_vla_io.py` (+ `tests/test_vla_io.py`, `tools/run_vla_bin.py`): frames prepared as the export did, state read through the motion service, commands published as one-point `JointTrajectory` per arm on the leader-broadcaster topics the arm controllers listen to. This bypasses the motion service's speed cap; the checks that stay are in `docs/vla_bin.md`.
- `vla_bin` commands the arms to hold where they are at every end of a real run.
- Tried on the real robot 2026-12-16 with the first (service per tick) send path: it moved but at 1.6 commands a second. The topic path of this entry has NOT been run on the robot yet.

## vla-bin (2026-12-16): `vla_bin` skill, the served pi0.5 policy on both SG2 arms (not on the robot yet)
- New `aiworker_robot/skills/vla_bin.py` + `tests/test_vla_bin.py` (20 tests, fake server and fake robot) + `docs/vla_bin.md`: trained prompt only, start-pose check, speed and jump limits, Stop; `execute=True` by default (owner's choice, as kcare).
- Robot side (`RosIO`: cameras, controller topics) is not written: it refuses until `CONFIG` names them. The skill is not registered in the real pack or manifest, so nothing can call it yet.
- Not tried on the robot. Offline: chunk shape and round trip checked against a served `010000` checkpoint (docs/vla_bin.md).

## box_member.yaml: per-release apt, two venvs, Isaac on jazzy only
- Uses robot_body's member contract v2: `apt` lists `common.apt` and `@ROS_DISTRO@.apt` (humble.apt / jazzy.apt), `venvs: [aiworker_venv, mujoco_venv]`, `issac: [jazzy]` (mk/container.mk:23-25). Needs a robot_body with the v2 reader; the test fails with an older reader. The mounts of the box change (a second venv volume, Isaac only on jazzy, the per-release apt union), so an existing shared box must be recreated (stop its sims, `docker rm -f sim_<distro>`, then `up`; robot_body docs/shared_box.md, refusal rule).

## family-profile (2026-12-14): BG2 and SG2 are one type; every variant names its profile; goldens guard the layers
- Every `variants/*.yaml` now names its joints profile (`ffw_bg2`, `ffw_sg2`, and the skeletons `ffw_sg2_pi05`, `ffw_sh5` name the BG2 one they always inherited). Effective values unchanged.
- New guards written BEFORE the change: `tools/dump_declarations.py` + `tests/test_declaration_golden.py` (golden `tests/data/declarations/<variant>.json`, 4 variants x 4 backend choices) and `tools/dump_site_seed.py` + `tests/test_site_seed_golden.py` (golden `tests/data/site_seed_golden.json`: what BG2 sim, SG2 sim and real SG2 write and read). Both byte-identical after the change.
- `robot.yaml` is now neutral: the BG2 profile line, the tool POSITION and the cameras moved into `variants/ffw_bg2.yaml`; `ffw_sg2_pi05` and `ffw_sh5` repeat the BG2 values they used to inherit (robot_body accepts only `robot.yaml` as `extends:`, so pi05 cannot extend `ffw_sg2`). Goldens byte-identical. One assertion edited: `tests/test_one_profile.py` (robot.yaml names no profile; each variant names its own).
- Not moved: `buttons_real.json` / `button_groups_real.json` stay whole files (ordered lists, read by name by seven tests). Reasons and the layers: `docs/layers.md`.

## joints-mirror (2026-12-11): `make joints-mirror J="..." [FROM=left|right] [UNIT=deg|rad]`
- Prints the 7 joints of the other arm from one arm's (sign rule `+,-,-,+,-,+,-`, the one of the taught poses), both arms, a line ready to paste into `ARM_CONFIGS`, and the other unit. Code: `aiworker_robot/joints_mirror.py`; test `tests/test_joints_mirror.py` (6, NOT run: /no-test).
- Checked by hand: the taught `ready` pose of the left arm gives the taught right arm, and the other way round.

## head-lift-grip-configs: HEAD_CONFIGS, LIFT_CONFIGS, GRIP_CONFIGS in the common layer; SG2-only seeding
- New common groups (`site.SHARED_GROUPS`): `HEAD_CONFIGS` {pitch, yaw names in degrees}, `LIFT_CONFIGS` {positions in metres}, `GRIP_CONFIGS` {positions_mm}. `moveh`, `lift`, `grip` read them through `_robot_data.configured()` and add the names to the profile's (`grip` open/close stay the profile's widths); an older common file gets the groups added at start.
- All four groups (with ARM_CONFIGS) are seeded only when the profile is ffw_sg2; ffw_bg2 gets empty groups and keeps its profile values (before, BG2 `ready` would have been the SG2's). Fixes the BG2 finding of the pose audit.
- Hand check only (real robot_agent proxy, both profiles). Tests NOT run (`/no-test`). Not tried on the robot. The sim still starts in the profile's `ready` (mujoco_link, mujoco_driver).

## arm-pose-lists: ARM_CONFIGS poses as left/right lists (7 degrees each), easier to read in the dashboard
- `tasks.ARM_CONFIGS.poses.<name>` = `{'left': [7], 'right': [7], 'lift': m, 'head': [2]}` (the last two optional), like kcare's lists. `skills/_robot_data.pose()` opens them (wrong length refused); per-joint names still work.
- `site.arm_poses_to_lists`: a common file with the per-joint poses is rewritten to lists at start, values kept.
- Checked by a hand smoke script only (shipped lists equal the profile within 0.1 degree, lift/head, wrong length refused, migration). Tests NOT run or added (`/no-test`). Not tried on the robot.

## arm-configs: taught arm poses live in the common/site config layers (group ARM_CONFIGS, degrees)
- `configs/tasks.py` `ARM_CONFIGS = {'poses': {}}`, shared by every site (`site.SHARED_GROUPS`); the site's keys win per key.
- `skills/_robot_data.pose(name)`: the profile pose (radians), then the joints of the taught pose of the same name (degrees; the lift in metres) on top; a value outside the joint limits or an unknown joint is refused. A new pose name works too.
- Docs: `docs/arm_poses.md`. The profile is unchanged, so with no taught pose nothing moves differently.
- NOT done: slimming `manifest.yaml` (which skills stay as primary needs the owner's list), a one-line `save_pose`. Tests NOT run or added (owner's order: no test for the SG2 merge); `tests/test_config_layers.py` may need `ARM_CONFIGS` added to its group list. Not tried on the robot.

## stop-token (S3a): a Stop between a skill's /safety read and its next step cancels that step
- Gap (found by the S2 study; `tests/test_goto_steps_stop_race.py` showed it): the stepper compared `/safety.stops` between two steps, but a Stop landing after that read and before the next step started let ONE more step run (now up to 1.5 rad / 0.2 m).
- `skills/_stepper.py`: after the first cut step the move's stop count is handed to the client (`client.after_stops`) and taken back when the move ends; `skills/_motion_client.py`: a move carries `params.after_stops` when set; `real/api.py` `_stopped_since`: under the lock that stamps the step the service answers `canceled` (code `cancelled`, nothing sent) when its count differs; a non-integer token is `rejected`.
- The between-step `/safety` read stays (a service without the token, such as the BG2 sim's, ignores it). No old test edited.
- New `tests/test_stop_token.py` (5 tests) pass; with `test_goto_steps` and `test_goto_steps_stop_race` 28 tests OK. Wider suites NOT run (owner's `/no-test`). Not tried on the robot.

## movet-z-out: on the SG2 +dz of movet goes OUT along the fingers
- Why: the SG2 tool link's URDF z points back to the wrist (fingers at -z, `end_effector_*_joint` 0,0,-0.215; computed from the URDF, same for both arms), so the dashboard's "forward" button (`dz=0.05`) moved the tool toward the body (seen on the right arm of the real robot).
- `skills/arm.py`: `TOOL_Z_SIGN = {'ffw_sg2': -1.0}`; `movet` mirrors `dz` and `rz` for a listed profile (`dx`, `dy`, `rx`, `ry` unchanged). The buttons (`dz=0.05` = forward) are unchanged and now match their labels. BG2 and other profiles keep the URDF frame (the BG2's direction was not checked).
- New `tests/test_movet_tool_z.py` (5 tests, pass). No old test edited. Wider suites NOT run (owner's `/no-test`); not verified on the robot or on the sim.

## step cap 3.2 rad / 0.5 m in the profile (phase B: keep `_stepper`, raise the one-goal cap)
- `profile/ffw_sg2.yaml`: `max_step` 1.5 -> 3.2 rad for the 18 non-lift joints, lift 0.2 -> 0.5 m (still `assumed`). The profile is where a step cap is lowered, per joint.
- `sim/scripts/run_real.sh`: `--step-limit-rad 3.2 --step-limit-m 0.5` as a fixed ceiling; the `REAL_STEP_RAD` and `REAL_STEP_M` variables are removed. `_stepper` is kept (a move above the cap is still split).
- Tests: `test_sg2_profile` expects 3.2 / 0.5 (plus the fixes cherry-picked from `fix-red-tests`). Not verified on the robot: try a large move with a hand on the emergency stop.

## one-goal-move: a move is one goal (up to 1.5 rad), speed 0.5 rad/s
- `profile/ffw_sg2.yaml`: `max_step` 0.1 -> 1.5 rad (lift 0.02 -> 0.2 m) and `max_velocity` 0.3 -> 0.5 rad/s for the 18 non-lift joints (still `assumed`); lift speed 0.05 m/s through the flag.
- `sim/scripts/run_real.sh`: the service starts with `--step-limit-rad 1.5 --step-limit-m 0.2 --max-speed-rad-s 0.5 --max-speed-m-s 0.05` (env `REAL_STEP_RAD`, `REAL_STEP_M`, `REAL_SPEED_RAD_S`, `REAL_SPEED_M_S`). The code defaults are unchanged.
- Why: the stepper split every move into 0.1 rad hops, one goal each with end velocity 0, so the robot stopped between hops (robot_body `docs/vendor_first.md`; the maker's own startup move is one multi-point goal).
- Old test that now fails and is NOT edited (needs the owner's word): `tests/test_real_integration.py:166` expects `max_velocity` 0.3 for `arm_l_joint1` (now 0.5).
- Tests NOT run (owner's `/no-test`). Not verified on the robot.

## sg2-rv1: fixes of the confirmed findings of the safety review of sg2-sim (job RV1)
- `real/ros2_link.py`: ONE lock (`_base_lock`) covers the command AND every `/cmd_vel` publish (send, the 20 Hz repeat thread, stop), and `stop_base` publishes a zero Twist ALWAYS (the
  `was_driving` gate is gone). Before, a halt between the lock release and the publish gave the wire order move, zero, move with a non-zero last Twist (the base ran on up to the controller's 1 s `cmd_vel_timeout`, about 10 cm). New `tests/test_base_ros2_race.py` (200 runs of each of the two races).
- `skills/_stepper.py`: the baseline of the service's stop count is the stamp of the FIRST step of the move, kept for the whole move (it was the latest step's stamp, so a Stop between the `/safety` read and the next accepted step was lost and the move went on up to 120 s). New `tests/test_goto_steps_stop_race.py`.
- `real/base_drive.py`: `GET /base/state` before the first `/odom` answers 503 `the base cannot be read: no odometry has arrived yet ...` (it was 503 with the text `'NoneType' object has no attribute 'x'`). New `tests/test_base_state_no_odometry.py`.
- `profile.py` `require_fact_tree_dict`, called first by `real/__main__.py`: robot_body main (no `fact_tree_dict`) stops the start with `robot_body is too old: needs robot_body.profile.schema.fact_tree_dict (merge robot_body ros-all)` and exit 1 (before: `profile ... needs robot_body ... cannot import name 'ProfileError'`). New `tests/test_real_main_old_robot_body.py`.
- robot_agent (branch trigger-route): the follow-disarm hook now fails closed after 50 unreadable `/safety` polls (see its CHANGELOG).
- OLD TEST EDITED (1, the owner asked for the behaviour): `tests/test_base_ros2.py` `test_stop_base_when_nothing_was_sent_stays_silent...` -> `..._still_publishes_one_zero_a_halt_is_never_silent` (it pinned the `was_driving` gate). A stop with nothing sent now puts one zero on `/cmd_vel`: if another node (Nav2) drives the base, a Stop at this service cuts it.
- NEEDS THE OWNER'S OK (behaviour changes the reviewer flagged, NOT changed here): (a) the real dashboard steps grew (1 cm to 5 cm, 5 deg to 30 deg, lift 1.5 cm to 5 cm: each press is a larger move; the service still clips to 0.1 rad / 0.02 m per command and the stepper repeats); (b) the new `init`, `pick_ready` and `work_ready` buttons go to poses found by kinematics on the URDF, never measured on the arm, and there is no collision check on the way.
- Open, in `docs/real_robot.md` "What is NOT verified": `/cmd_vel` may be `TwistStamped`; then `move_base` may say `succeeded` while nothing moves, because `BaseDrive` does not check odometry progress.
- Not verified: nothing here ran on a robot or against rclpy (stand-in rclpy, fake service, `FakeLink`).

## sg2-fx: a Disarm or a Stop at the service ends the Leader follow (job FX)
- `configs/adapter.py`: new hook `safety_status(node=None)` -> `{armed, stops}` from GET `/safety` (1 s timeout; `{}` = not known, e.g. a scene server without the route). robot_agent's teleop bridge reads it while a function marked `needs_armed` is on and switches that function off on a Disarm or a Stop.
- `configs/tasks.py`: the `leader_follow` TELEOP entry has `needs_armed: True` (robot_agent refuses its Start while disarmed; the key is new in robot_agent, older ones ignore it).
- New `tests/test_safety_status_hook.py` (the hook on the real-service fake, 404 = not known, the TELEOP mark and robot_agent's reading of it). Sim run and numbers: robot_teleop `docs/follow_sim.md` "Disarm and Stop". No old test edited.

## sg2-ts1: the Leader follow function on the dashboard, tried on the SG2 sim (job TS1)
- `configs/tasks.py`: TELEOP lists `leader_follow` ('Leader follow') after `leader`. New `tests/test_teleop_follow_entry.py` (the list, robot_agent's reading of it, the name robot_teleop publishes, the follow command topics against the sim's contract).
- `docs/real_robot.md` "Leader follow on the sim". Measured numbers are in robot_teleop `docs/follow_sim.md`.
- Old test NOT edited: `tests/test_teleop_entry.py` still asserts the group has only `leader`, so 2 of its tests now fail; the proposed change is waiting for the owner's approval.

## sg2-d1: the SG2 is the default robot of this repo, the BG2 stays selectable (job D1)
- Defaults now `ffw_sg2`: `robot.yaml` `default_variant` (so `site.site_name` gives `sg2_sim`), `mk/common.mk` `ROBOT ?=` (with `SIM=issac` it stays `ffw_bg2`: the Isaac driver is the BG2's),
  `sim/scripts/run_scene.sh` `ROBOT=${ROBOT:-ffw_sg2}`, `skills/_robot_data.py` `DEFAULT_PROFILE`. The real run was already the SG2 (`mk/real.mk`, `run_real.sh`, `real/__main__.py`).
  `run_scene.sh` gives the API `AIWORKER_PROFILE=$ROBOT` for `ffw_sg2` and `ffw_bg2` (the BG2 asked for no profile before, because it was the fallback); other variants get none.
- `variants/ffw_sg2.yaml` is `status: supported` and has a `base` block (0.1 m/s, 0.2 rad/s as `real/base.py`, tolerances and timeout; every value `assumed`, "not measured on the robot"): robot_body's
  declaration check of `make run SIM=mujoco` refused a skeleton, so the default could not start. `ffw_sg2_pi05` and `ffw_sh5` stay skeletons. The SG2 sim itself is still the ONE motion service on `--link mujoco`, not robot_body's driver.
- Ports and domains are unchanged: the SG2 and the BG2 share slot 1 (8210/9010 real, 8211 sim API, 9011/9012 scene, sim ROS domain 41), so they never run together.
- `make help` names the defaults. Docs: `docs/commands.md` ("The two robots": ports/domains table, how to start the real robot, the SG2 sim, the BG2 sim, SLAM, Nav2), `README.md`, `CLAUDE.md`, `docs/real_robot.md`
  pointer, `docs/MAP.md` (results table with the commit of every finished job, and what is NOT verified).
- New tests: `tests/test_sg2_default.py` (a bare `make -n run SIM=mujoco` gives `-e ROBOT=ffw_sg2`, `ROBOT=ffw_bg2` gives the BG2, same ports, the declaration of the default passes, Isaac keeps the BG2, help text, `default_variant`, site, profile, script).
- OLD TESTS EDITED (they pinned the old default; the owner allowed it):
  `test_declaration.py` (`DefaultVariant`: 4 tests now name `ffw_bg2`, the first renamed `test_ffw_bg2_has_arms_grippers_and_cameras_but_no_base`; `Skeletons.test_sg2_adds_a_base_and_is_refused` -> `..._is_supported_since_d1`),
  `test_sg2_profile.py` (`Variant`: skeleton test -> supported, default variant -> `ffw_sg2`; `Selection`: `test_default_is_ffw_bg2` -> `test_default_is_ffw_sg2`, `test_an_empty_value_is_the_default` expects the SG2 limits, new `test_ffw_bg2_by_environment` keeps the old assertions),
  `test_pi05_variant.py` (2: default variant `ffw_sg2`), `test_one_profile.py` (1: default variant `ffw_sg2`), `test_run_verdict.py` (the skeleton list is `ffw_sg2_pi05`, `ffw_sh5`),
  `test_sg2_sim_profile_env.py` (1: the new `case "$ROBOT"` line), `test_sg2_grasp_facts.py` (1: names `ffw_bg2`),
  `test_run_scripts.py` (3 env dicts) and `test_issac_live.py` (1 env dict, 3 loads): `ROBOT=ffw_bg2` added, the scripts' default is the SG2 now;
  `test_motion_provider.py`, `test_http_door_parity.py`, `test_lift_contact.py`, `test_unified_driver.py`, `test_rgbd_sim.py`, `test_sim_objects_mujoco.py` (one `load_declaration` each): the variant `ffw_bg2` is named.
  `test_real_site.py` (2: the BG2 site is chosen with `ROBOT=ffw_bg2`), `test_real_run.py` (1: the sim run folder names `ROBOT=ffw_bg2`),
  `test_real_sim_service.py`, `test_rgbd_wrist.py`, `test_sim_ros_start.py` (`--profile ffw_sg2` named: the suite's `AIWORKER_PROFILE` is the BG2's now), `test_start_clearance.py` (the BG2 scenes are not run for the SG2, whose scenes are in `sim/scenes/sg2/`).
  Helper (not a test): `tests/offline_guard.py` sets `ROBOT=ffw_bg2` and `AIWORKER_PROFILE=ffw_bg2` for the whole suite, so the older skill, site and run-script tests (written for the BG2 default) run as the BG2; `test_sg2_default.py` tests the defaults themselves.
- Not verified: no `make run` was started (dry runs and tests only; no restart, no robot); `make check SIM=mujoco` is still the BG2's one-shot (`tests/live_smoke.py`).

## sg2-blk: the 0.6 kg block is picked and placed on the SG2 sim (job BLK); the mass was NOT the cause and is unchanged
- Asked: lighten the block until the B2 pick lifts it. Tried at (0.74, 0.30), pad centre 20 mm as in B2, one run each: 0.2, 0.1, 0.08, 0.05, 0.02 kg all fail (0.2 and 0.1 stay on
  the bench, 0.2 also made the block's state unstable; 0.08, 0.05, 0.02 tip it over, 2.0 cm lower); 0.05 kg with grasp depth 0.04, 0.05, 0.06 and pitch 90 tip it over too.
  The finger meshes sit about 5 cm toward the robot of the block's middle and touch only its near top edge, whatever it weighs.
- Fix that works: `profile/ffw_sg2.yaml` `hardware_facts.grasp.grip_centre_in_tool_m` [0, 0, 0.02] -> [0, 0, 0.0] (`assumed`, sim only). The scene file, the block's 0.6 kg and its spawn
  (0.82, 0.30) are untouched: the new pad centre also moves the left arm's reach past 0.82 (picked there; `pick` still refuses at 0.90).
  Measured at (0.74, 0.30): 0.6 kg block lifted 14.0 cm and held 4 s (0.2 kg 14.7, 0.05 kg 14.9), cube 14.9 cm, cylinder 14.5 cm with the new value; table in `docs/sg2_buttons.md`.
- Tests: `test_sg2_pick_place` gains the block's pick (lift >= 5 cm, held 4 s) and place (within 4 cm); `test_sg2_scene` pins the block's 0.6 kg and spawn so nobody lightens it by habit.
- OLD TESTS EDITED: `test_sg2_pick_place.py::test_the_heavy_block_put_where_the_left_arm_reaches_is_not_lifted_and_pick_says_so` (the known limit; replaced by
  `test_pick_lifts_the_0_6_kg_block_from_where_the_scene_spawns_it`), `::test_the_block_at_its_spawn_place_is_out_of_reach_and_pick_says_so` (now
  `test_the_block_put_past_the_reach_of_the_left_arm_is_refused_and_pick_says_so`: puts the block at 0.90 first, because 0.82 is inside the reach now),
  `test_sg2_grasp_facts.py::test_the_sg2_states_its_own_tool_frame_pads_stance_and_pitches` (pad centre 0.0). `tests/sg2_tasks_table.py` CASES: the block rows are 0.82 and 0.90.
- Not verified: the robot; every number is the sim's finger model, one run per row.

## sg2-nav2: the detour round the box works, the north corridor is passable (job NV2, follow-up of NV1); 3 values of `navigation_mppi.yaml`, no new scene
- Causes found with evidence (docs/slam_navigation.md "NV2"): the north corridor is 1.4 m wide, passable for the 0.88 m circle (centre cell 52 of 100, not occupied), so no wide-corridor scene was added; MPPI stood at its mouth because
  `CostCritic` `cost_weight` 4.0 outweighed the goal/path critics by about 460 to 1 at the 0.1 m/s cap (base command 0.0017 m/s); and the global costmap's scan layer had `marking: False`, so the planner drew the path straight through a box the saved map does not know.
- `navigation_mppi.yaml` (header items 7 to 9): global costmap scan `marking` True; `CostCritic` `cost_weight` 4.0 -> 0.3 (0.72, the speed ratio, was not enough: 3 of 5 runs stood at the mouth); AMCL `transform_tolerance` 1.0 -> 3.0
  (a 0.4 to 1.8 s late `map -> odom` aborted about 6 of 30 runs on the shared host: "Lookup would require extrapolation into the future"). The batch, steps and iterations of MPPI are unchanged: it held 20 Hz in all 12 final runs (0 slow-cycle lines); NV1's 9.2 Hz was host load.
- `sim/scripts/run_nav.sh`: `ros2 lifecycle get` gets a 10 s timeout (one hung for 8 minutes on a lost reply). `aiworker_robot/nav/nav_check.py`: a Stop/disarm run reads the base every 0.1 s (`sample_period`, `--sample-every`; was 0.5 s).
- Measured (domain 46 in the container, scene `mapping_room_box`, goal (2.6, -1.1, 0)): 4 of 4 detours reached the goal (path 4.33 to 4.40 m, 96 to 103 s, true error 0.067 to 0.094 m and 0.005 to 0.011 rad, nearest lidar return 0.464 to 0.510 m,
  0 lidar stops, 0 collisions); Stop twice and disarm twice in the middle of the detour: still within 0.019 to 0.095 s, 0.000 m moved after; the north corridor goals (2.6, 1.0, 0) twice and (2.6, 1.0, -1.57) once reached (70 to 80 s, error 0.02 to 0.105 m); 1 run of 12 aborted at 5 s on a DDS "acknowledge goal request" timeout (not fixed).
- New tests: `tests/test_nav_detour.py` (17 tests, red with the NV1 yaml or code: marking, cost weight, AMCL tolerance, header, docs; the corridor numbers from the scene files; the 0.1 s sampling; the lifecycle timeout). OLD TESTS EDITED: none.

## sg2-nv1: Nav2 + AMCL on the saved map in the SG2 sim (job NV1), the base service stays the one writer
- Installed in `aiworker_jazzy` (12 Nav2 packages by name, NOT nav2-bringup): 55 new packages, 45.7 MB download, about 256 MB on the container's disk; listed in `sim/docker/ros/jazzy.apt` (and `humble.apt`, not run).
- New `sim/scripts/run_nav.sh start|stop|status|goal X Y YAW|check reach|stop|obstacle ...`: the sim's isolated ROS environment first (as `run_slam.sh`), the package/topic checks, no other `/cmd_vel` writer, then
  `sim/config/nav/navigation_launch.py` (map_server, AMCL, planner, MPPI controller, smoother, behaviors, bt_navigator, `use_sim_time` false) with `sim/config/nav/navigation_mppi.yaml` (ROBOTIS's omni MPPI values; speeds
  lowered to the service's 0.1 m/s / 0.2 rad/s; every change is in its header) and the bridge. Nav2's controller and behaviors publish `/nav_cmd_vel`, never `/cmd_vel`.
- New `aiworker_robot/nav/cmd_bridge.py`: `/nav_cmd_vel` -> short `POST /base/move` steps (0.25 s), clipped to the service's caps with every cut counted and reported, refused when disarmed, idle when Nav2 goes quiet (0.5 s),
  halted on Stop / disarm / e-stop / cancelled move / busy base (and then Nav2's goals are cancelled); never arms, never publishes; refuses the real robot's ports, other hosts, domain 30, Zenoh.
- New `aiworker_robot/nav/goal.py` (NavigateToPose client, `python -m aiworker_robot.nav.goal x y yaw`), `nav/nav_check.py` (the measured runs), skill `navigate_to` (`skills/navigate.py`, `configs/nav_pack.py`: what the Map tab's goal action
  runs; SG2 sim only, in no manifest; hook: 3 lines in `configs/skills_config.py`), scene `sim/scenes/sg2/mapping_room_box.xml` (the room plus one box the saved map does not know).
- Measured (docs/slam_navigation.md "Navigation in the sim"): four goals reached, true error 0.03 to 0.10 m and 0.001 to 0.04 rad; Stop and disarm in the middle: the base stood still within 0.24 s; a box on the way: the base stopped
  0.66 m from it by Nav2's costmap (the lidar stop did not act; forced by hand it stopped the base at 0.394 m). NOT working: the north corridor (no progress), so no detour around the box.
- New tests: `test_nav_bridge.py`, `test_nav_goal.py`, `test_nav_check.py`, `test_nav_skill.py`, `test_nav_files.py`.

## sg2-sl1: slam_toolbox in the SG2 sim (job SL1), a closed-loop map within 6 cm, the map in the dashboard
- `/odom`, `/scan` (960 rays, `base_link`, 30 Hz) and `/tf` odom -> base_link were checked in `aiworker_jazzy` (domain 41): they flow, stamps from the wall clock, no fix was needed.
  slam_toolbox 2.8.5 and nav2_map_server installed there (291 packages, 178 MB download, about 1.6 GB installed) and listed in `sim/docker/ros/jazzy.apt` (and `humble.apt`, not run).
- New `sim/scripts/run_slam.sh start|stop|status|save NAME|check NAME`: the sim's isolated ROS environment first (`aiworker_robot/slam_env.py`, robot_body's `assert_isolated`: domain 41,
  loopback, no Zenoh, never the real robot's), then `ros2 launch slam_toolbox online_sync_launch.py` with ROBOTIS's `mapper_params_online_sync.yaml`
  (`sim/config/slam/`, byte for byte below a header) and `use_sim_time:=false`; `status` checks that SLAM publishes no `cmd_vel` (one writer).
- New scene `sim/scenes/sg2/mapping_room.xml` (5 m x 4 m, four walls, three boxes), the drive plan and client `aiworker_robot/slam_drive.py` (loop of 38 moves through `POST /base/move`,
  refuses the real ports and any non-loopback host), the map check `aiworker_robot/slam_map.py` (precision, coverage and error against the scene's true boxes, `python -m` exit code), the saved map `sim/maps/mapping_room.yaml/.pgm`.
- Hook: `--odom-bias LINEAR ANGULAR` (`mujoco_base.py`, `mujoco_link.py`, `__main__.py`, `ODOM_BIAS` in `run_scene.sh`): a systematic odometry error. BA1's white `--odom-noise` averages out (first run: the loop closed to about 1 mm); default 0 = unchanged. `ODOM_NOISE` also reaches the service from `run_scene.sh`.
- `/map` connection `map` (`nav_msgs/msg/OccupancyGrid`) in `configs/site_connections.yaml` `sim_only` (the sg2_sim site; the real site is unchanged), decoder `aiworker_robot/map_codecs.py`; robot_agent needed nothing new
  (`POST /map/snapshot`, the Map tab's "Update map").
- Measured (one run, odometry +3 % / +4 %, noise 1 %): odometry 0.30 m and 14 degrees off at the end of the loop, saved map precision 1.000, coverage 0.998, error median 0.041 m, max 0.062 m. `docs/slam_navigation.md` "Done in the sim".
- New tests: `test_slam_map.py`, `test_slam_drive.py`, `test_slam_files.py`, `test_slam_saved_map.py`, `test_odom_bias.py`.
- OLD TESTS EDITED: `tests/test_site_connections_data.py` (3 tests) and `tests/test_wrist_depth_connections.py` (1 test) that pinned the sim-only list to `overview`: now `overview, map`.

## sg2-ab: the BG2 sim publishes the robot's ROS topics (robot_body rule R14); the old `/aiworker/<cam>/image_raw` is gone
- `profile/ffw_bg2.yaml`: `cameras` (head_cam, wrist_l_cam, wrist_r_cam, and the sim-only `overview`) and the `contract` keys of robot_body's simros
  (`joint_states_topic`, rates 100/10 Hz, `depth_topics` of the two wrist cameras, `estop_topic`, the four controllers with the gripper joints). The names are the
  SG2's measured ones, all `assumed` ("same ROBOTIS stack as the SG2; not measured on a BG2"); no `/odom`, `/scan`, `/tf` (the BG2 has no base). `hardware_facts.cameras`
  topics were `null`, now the same names.
- `robot.yaml`: the `poses` block is removed (robot_body fills the poses from the profile when robot.yaml has none); `variants/ffw_sg2.yaml` comment updated, so
  the SG2 variant now gets its own poses from its profile instead of the BG2's. `mujoco_driver.py` raises `DriverError` if no `ready` pose arrives.
- `aiworker_robot/sim_ros.py` (new): `make_backend` and `start_scene_ros`/`stop_scene_ros`, robot_body's `MujocoSimBackend` on the scene server's ONE RobotAPI
  (the HTTP and the ROS e-stop are one latch). `sim/scripts/scene_server.py` starts it, `SceneWorld.info()` has `ros_bridge`. `aiworker_robot/real/sim_ros_backend.py`
  shares `start_bridge` with it. Isaac: `ROS: off (Isaac backend ...)`.
- `sim/scripts/run_scene.sh`, `mk/mujoco.mk`: the BG2 scene server and the API run in the sim's own isolated ROS domain (41, localhost, no Zenoh); `ROS=0` gives
  `ROS: off` and the API's `http` cameras; the words reach the RUNNING line through `ros_status_<scene port>.txt`.
- Data-file driven site: location `bg2_sim` in `configs/site_connections.yaml` (the SG2 sim's list with `leaves_out: [odom, scan]` and the `overview`);
  `site_connections.py` and `site.py` take the location by key; `camera_topics` section removed. `sim/scripts/ros_probe.py` (new) checks a running sim from outside.
- Removed: `aiworker_robot/camera_topics.py`, `sim/scripts/camera_publisher.py`, `tests/test_camera_topics.py` (they tested only the removed publisher/topics).
- New tests: `test_bg2_ros_contract.py`, `test_bg2_ros_bridge.py` (FakeTransport, `r14_problems == []`, a trajectory moves the real BG2 MuJoCo, e-stop shared, MOTION=0),
  `test_bg2_ros_start.py` (words, isolation, domain, ROS off, HTTP still works, old topic gone).
- Old tests edited (each because the old name or the unchanged-BG2 promise it pinned is what this job removes): `test_site.py` (the camera name list is now the 7 names;
  the "live ROS topics like kcare" test checks the compressed real-like topics; new "no connection reads the old topic"), `test_site_connections_data.py` (overview
  topic from the profile + `/compressed`; `camera_topics` import and `test_camera_topics_keeps_the_bg2_names` removed; `Bg2SiteUnchangedTest` is now `Bg2SiteIsTheGoldenOneTest`
  plus a migration test), `test_sim_ros_run.py` (`test_the_bg2_start_is_unchanged` and `test_the_bg2_spec_has_no_ros_words_so_its_line_is_unchanged` replaced by the new BG2
  start/spec tests), `test_run_scripts.py` (2 tests of `RunSceneRosEnvTest` pinned the release-file domain 77 / an explicit 88 for the BG2 start; now the isolated 41 of the profile), `tests/data/sim_site_golden.json` (only the `ros_topic.connections` part regenerated; the http part is untouched).
- Docs: `docs/real_robot.md` (new section with the container proof), `docs/api.md`, `docs/MAP.md`, `docs/slam_navigation.md`, `docs/explain/32_mujoco_driver_and_cameras.md`
  and its demo `docs/explain/tools/mujoco_cameras_demo.py` (re-run). `website/docs/api.md` is a snapshot pinned to commit 692cfbd and is left as it is.
- Known: the BG2 and the SG2 sim share slot 1, so both use domain 41 and must not run together. `/joint_states` falls to 69-82 Hz while all picture topics are read
  (robot_body's single-thread executor, same as the SG2).

## sg2-b2: find, pick and place on the SG2 sim, through the one motion service
- `find` looks down itself (head tilt 35 deg) and gives each item's base-frame pose from the HEAD camera's RGB-D shot (`GET /rgbd`; the real robot
  has depth only at the wrists, so a wrist camera is the way there). `pick` and `place` move only through the service (Arm, 0.1 rad / 0.02 m
  clip, limits, straight lines by the URDF kinematics). Measured numbers: `docs/sg2_buttons.md` ("The scene tasks on the SG2 sim").
- Defect found and fixed: the MJCF torso sat 25.4 mm off the URDF in x, so every pose the service computed missed by that much;
  `sim/scripts/scene_loader.py` aligns it (`tests/test_sg2_scene_urdf.py`: links 1, 4 and 7 within 2 mm of the URDF at every named pose).
- `profile/ffw_sg2.yaml`: pose `grasp_ready` and `hardware_facts.grasp` (tool frame down angles, pad centre in the tool frame, pitches, stance,
  per-object grasp depth), all `assumed`, "not measured on the robot". `skills/_grasp.py` overlays them on `configs/grasp.json` (BG2 defaults
  unchanged: `tool_down_deg` [180,0,0], `grip_centre_in_tool_m` null); `skills/pick.py` uses `_grasp.tool_point`/`grip_rise`.
- `site.py`: the `sg2_sim` folder gets the BG2 sim's three task buttons (`find_cube`, `pick_cube`, `place_left`) and the `Task` group exactly;
  `sg2_yujin` (real) is unchanged. `skills/scene.py`: a 501 from the service is `unsupported`, so the real service refuses find, pick and place
  clearly and no trajectory is sent. `sim/scripts/run_scene.sh`: the SG2 sim's API gets `AIWORKER_PROFILE=ffw_sg2` (the BG2's command is unchanged).
- New tests: `test_sg2_scene_urdf`, `test_sg2_grasp_facts`, `test_sg2_task_buttons`, `test_sg2_sim_profile_env`, `test_sg2_pick_place` (the world: find
  within 3 cm, pick lifts more than 5 cm, place within 4 cm, Stop / disarm / e-stop in the middle end cleanly, a missing item, the block's limits);
  helpers `tests/sg2_vision.py`, `tests/sg2_tasks_table.py`.
- Old tests edited (a new pose is pinned): `test_one_profile.py::test_the_poses_exist_inside_the_limits`, `test_sg2_profile.py::
  test_ready_is_all_zero_and_the_found_poses_are_flagged_assumed` (the pose set now includes `grasp_ready`), `test_sg2_buttons.py::
  test_the_sg2_in_the_sim_gets_the_sg2_set_and_the_scene_tasks` (the sim folder now also has the task buttons).
- Not done: the 0.6 kg block is not lifted in the sim (see the doc); the block at its spawn place (x 0.82 m) is out of the left arm's reach; nothing
  was run on the robot, and every grasp number is the sim's.

## sg2-c2: the SG2 sim publishes the robot's ROS topics (robot_body rule R14), isolated from the real robot
- `profile/ffw_sg2.yaml`: a `cameras` section (head_cam, wrist_l_cam, wrist_r_cam: the colour topics read from the robot on 2026-12-08, size 640x480
  `assumed`, "not measured") and the `contract` keys of robot_body's simros (`joint_states_hz`, `odom_topic/_hz`, `scan_topic/_hz`, `camera_hz`,
  `depth_topics` of the two wrist cameras, `estop_topic`; the controllers were already there). The rates 100/100/30/10 Hz are the owner's (`assumed`).
- `aiworker_robot/real/sim_ros_backend.py` (new): `MujocoSimBackend`, robot_body's SimBackend over MujocoLink: joint states from the link's sample, a
  trajectory goes to `MujocoLink.send_trajectory` (sim time, returns at once), rgb and uint16-mm depth from the world's render (one render serves the
  colour and depth tick of a camera), the e-stop is the service's latch (unreadable = latched), `odom()`/`scan()` read BA1's base link through
  `base_odom`/`base_scan` and give `None` until it exists. `start_sim_ros` starts the bridge in a thread, never raises, prints and writes the line
  `ROS: on domain N` / `ROS: off (reason)`.
- `python -m aiworker_robot.real --link mujoco` starts it by default (`--ros 0|1`, `ROS=0`, `--ros-status-file`); the process environment is
  isolated (domain 40 + slot = 41, loopback, no Zenoh) before rclpy starts and `assert_isolated` refuses domain 30 or any Zenoh setting.
  `python -m aiworker_robot.real.sim_ros_backend domain` prints the domain for scripts.
- `sim/scripts/run_scene.sh`: with `ROBOT=ffw_sg2` the "scene server" is the motion service on the mujoco link (`sg2/<SCENE>`, its own e-stop latch
  folder, `--ros-status-file`) and both servers get the isolated ROS environment; any other ROBOT (the BG2) starts exactly as before.
  `mk/mujoco.mk`: `ROS=` is handed to the container when given, and the SG2's RUNNING line carries the ROS words (`ros_cmd` reads the status file).
- New tests: `test_sim_ros_contract.py` (profile topics == dashboard connections), `test_sim_ros_backend.py` (backend on FakeLink, FakeTransport and
  MuJoCo; rejected trajectories; `r14_problems == []`), `test_sim_ros_start.py` (isolation of the process, ROS off words, HTTP still works),
  `test_sim_ros_run.py` (run_scene.sh for the SG2 and the BG2, the verdict spec). No old test edited.
- Proven in the container `aiworker_jazzy` (rclpy 7.1.13): the topics and types in domain 41, rates, a trajectory over ROS moves the sim, a bad one
  and one under e-stop do not, robot_agent's `sg2_sim` connections for the cameras, the depth and `joint_states` come up. `docs/real_robot.md`.
- Not done: `/odom`, `/scan`, `/tf` carry no data until BA1; the `overview` entry of `sg2_sim` stays red; `/joint_states` falls to 74 Hz while all five image
  topics are subscribed (robot_body's single-thread executor).

## sg2-b1: every SG2 button and motion skill on the SG2 sim; a far target in several clipped steps
- `skills/_stepper.py`: movej, movel, movet, moveh, lift, dlift, grip and init_arm ask the service again until the target is reached. Every
  request still goes through the service and its safety layer (clip 0.1 rad / 0.02 m, limits, Arm, e-stop); the loop ends at a refusal (the
  service's reason is the answer), a Stop / Disarm / e-stop, a step that gains nothing (`blocked`), or after 120 s as `in progress`
  (`status: in_progress`, `partial: true`, `fraction`, code `timeout`: not an error). A close stopped on an object after moving is done with
  `blocked: true`. `_motion_client._reply` carries the service's `clipped` flag (only when set).
- ONE SG2 button set (`buttons_real.json`, `button_groups_real.json`) for the real robot and the SG2 sim: the BG2 sim's motion buttons with the
  same labels and sizes, plus `init`, `pick ready`, `work ready`, the four grip buttons, the `Ready` and `Grip` groups and the Safety group.
  `site.py` seeds it for every SG2 site (`sg2_yujin`, `sg2_sim`); the BG2 sim keeps `buttons.json`. `real_pack.service_skills_wanted`: the SG2
  sim (`ROBOT=ffw_sg2*`) lists Arm, Disarm, Stop and Status like the robot, and is not the real robot.
- Gripper safety: `RosLink.HARDWARE` (true for `Ros2Link` only), `RealProfile.gripper_assumed` / `allow_assumed_limits`. On the robot's own link an
  assumed finger angle is refused with the reason unless the profile sets `allow_assumed_limits: true`; the sim links move the grippers.
- Defect found by the button table and fixed: the SG2 lift stopped 1 cm short of its target in MuJoCo (dry friction 100 N / gain 10000 N/m),
  so every lift step aborted; `MujocoLink._trim_friction` lowers the friction of a joint whose dead band is wider than a quarter of the tolerance
  (lift 100 N -> 7.5 N; the servo gains stay the model's, so an obstacle is pushed with the same force as before).
- `docs/sg2_buttons.md`: every button from four states on the SG2 sim; `tests/sg2_sim_buttons.py` (runner) and `tests/sg2_buttons_table.py`.
- Old tests edited (contract: tests that pin the old split): `tests/test_real_protocol.py` (1), `tests/test_real_run.py` (1),
  `tests/test_real_button_set.py` (2 + the GOTO_IDS exclusion), `tests/test_real_buttons.py` (3), `tests/test_mujoco_link.py` (1),
  `tests/test_real_sim_service.py` (2), see the commits. New: `test_goto_steps.py`,
  `test_goto_skills.py`, `test_real_gripper_safety.py`, `test_sg2_buttons.py`, `test_sg2_sim_pack.py`, `test_mujoco_servos.py`,
  `test_sg2_sim_buttons.py`.

## sg2-p2: one profile file per robot, one reader (robot_body's), the SG2 finger angles and two poses
- `profile/ffw_sg2.yaml` and `profile/ffw_bg2.yaml` are plain robot_body `RobotProfile` files: `hardware_facts` and the SG2's kinematics
  (`urdf`, `base_frame`, `tool_link`, was `hardware_facts.kinematics`) are the schema fields `hardware_facts` and `tool` (robot_body branch
  profile-ext, commit 046b8b2). Every value, source and ref kept. The BG2 has no `tool` (no model names a tool link).
- One reader: `aiworker_robot/profile.py` no longer parses yaml or merges `extends`; `load_body` calls robot_body's `load_profile`, `load`
  gives its `hardware_facts` as the same dict tree as before (`value`, `has`, `get_fact`, `check` unchanged). `real/profile.py`,
  `skills/_robot_data.py` and `real/sg2_kinematics.py` read through it (one `load_profile` call per load, no second read of the file).
- `robot.yaml` and `variants/ffw_sg2.yaml` stop repeating the joints: `capabilities.joints.profile` points at the profile (the variant names
  the SG2 one), the SG2 variant also drops its gripper override. The declared joints are now the 19 of the profile (the finger joints too).
  The named `poses` of `robot.yaml` still stand twice (robot_body fills only joints from a profile; the MuJoCo driver reads them).
- SG2, all `assumed`, ref "not measured on the robot": finger angles open 0.0 / closed 1.1 rad (the URDF limits of `gripper_*_joint1`), so the
  real service now drives the SG2 grippers; poses `pick_ready` and `work_ready` found by kinematics on the URDF (elbows bent, tool points
  in front of the base at table height, right arm = mirror of the left, Jacobian sigma_min 0.178 and 0.150). `ready` stays all zero.
  `allow_assumed_limits` stays false.
- Old tests edited (owner approved): `tests/test_declaration.py` (2), `tests/test_sg2_profile.py` (5), `tests/test_profile.py` (7),
  `tests/test_real_integration.py` (1), `tests/test_real_button_set.py` (1), `tests/test_real_buttons.py` (2, plus a `profile_dir` hook in
  `tests/real_buttons.py`). New: `tests/test_one_profile.py` (25 tests), `DrivenGrippers` in `tests/test_real_buttons.py`.
- Not done: the real buttons `init`, `pick ready`, grip stay out of `buttons_real.json` (job B1); `default_variant` stays `ffw_bg2` (job D1).

## sg2-de1: wrist depth connections and /rgbd of the wrist cameras
- `site_connections.yaml`: `wrist_l_depth` and `wrist_r_depth` (`/camera_left|right/camera_left|right/depth/image_rect_raw/compressed`,
  `CompressedImage`, `camera: true` so they are dashboard tiles, `depth: true`; source `sourced`, ref the topic list read from the robot on
  2026-12-08). The head ZED has no depth topic, so there is none for it. No camera_info entry (the dashboard does not need one). Real and
  sim sites stay equal except the names and `overview`. Without ROS the sim does not poll the depth tiles (they are read through `/rgbd`).
- `aiworker_robot/depth_codecs.py`: `decode_depth_compressed` reads the 16-bit PNG of the plain `compressed` transport (robot_agent's
  `decode_imgmsg` would read it as colour) and returns the millimetres as a 2-D uint16 array, which the dashboard colours and offers raw.
  `site.DECODE_DEPTH` names it; `real_topics.load()` lists the tiles under a new key `depth` (`cameras` and `state` unchanged).
- `GET /rgbd` for `wrist_l_cam` and `wrist_r_cam` on the sim link is tested (metres, intrinsics, pose in `base_link`, an object at its true
  distance, `look`, `find` with a fake detector within 2 cm); on the real link it stays 501, and docs/real_robot.md writes down how it would be
  served from the raw depth topic and camera_info (NOT done).
- Old tests edited: `tests/test_real_site.py` (3 -> 3 cameras + 2 depth tiles, 2 tests), `tests/test_site_connections_data.py::test_the_image_decoder_is_the_one_site_py_names`
  (a depth tile has its own decoder). New: `tests/test_depth_codecs.py`, `tests/test_wrist_depth_connections.py`, `tests/test_rgbd_wrist.py`.

## sg2-ba1: the base through the real motion service (kinematic body and fake lidar in the sim, Ros2Link written, not run)
- Routes: `POST /base/move {vx, vy, wz, duration_s}` (a Result), `POST /base/stop`, `GET /base/state`, `GET /scan`. Same safety as the arms:
  needs Arm, e-stop latch refuses, stop/disarm/e-stop end a move; caps 0.1 m/s and 0.2 rad/s (profile `base.limits`, `assumed`) clipped AND
  reported (`aborted`/`software`, `data.clipped`, as the arm step clip); a command is a velocity with a duration (service renews 50 ms commands,
  none longer than the 0.3 s watchdog); lidar stop at 0.4 m in the direction of motion (whole scan for a turn), no fresh scan = no motion.
- `real/base.py` (rules, `BaseState`, `BaseScan`), `real/base_drive.py` (the move loop), `BaseLink` in `link.py` (additive to `RosLink`:
  `has_base`, `send_base_velocity`, `stop_base`, `base_pose`, `scan`), `FakeLink(base=True)` (a point model), `real/mujoco_base.py`
  (`KinematicBase`: mocap body moved each tick, new contacts with the scene stop it, odometry with optional noise, `mj_multiRay` lidar merged
  into 960 rays in `base_link`), `real/ros2_base.py` + `Ros2Link` (`/cmd_vel` Twist, `/odom`, `/scan`; NOT run on any robot).
- `sim/scripts/scene_loader.py`: the welded SG2 base is now a mocap body (same pose until a link moves it). The SG2 MJCF has no lidar bodies:
  the mounts come from the profile (`base.lidars`, from the URDF).
- Profile `ffw_sg2.yaml`: `hardware_facts.base.limits`, `base.lidars`, `base.scan`; `capabilities` keeps `base_motion` off (the real base was never driven).
  `RealProfile` has `base_limits` and `lidars`. `--link fake` has a base; `--odom-noise` for the sim.
- Skill `move_base(dx, dy, drz, speed)` (real mode, `skills/base.py`, `manifest_real.yaml`) and the button group `Base` in `buttons_real.json`
  (0.1 m and 15 deg steps, STOP base). `buttons.json` (BG2) is unchanged. `MotionClient.base_state`, `base_move` (Stop watched).
- Tests: `test_base_rules.py`, `test_base_link.py` (one base contract for FakeLink and MujocoLink), `test_base_mujoco.py` (wall, lidar distances, odometry),
  `test_base_service.py`, `test_base_skill.py`, `test_base_ros2.py` (stand-in rclpy), `tests/data/sg2_wall_scene.xml`.
- `tests/real_fixture.py` (helper, not a test): class attribute `base` (default False).

## sg2-c1: one data file for the connections of the real site and the SG2 sim site
- `configs/site_connections.yaml` (read by `aiworker_robot/site_connections.py`) replaces `real_topics.yaml` and `camera_topics.yaml`: sections
  `locations` (real `sg2_yujin`, sim `sg2_sim`, each with a note), `connections` (the common list: 3 cameras as `CompressedImage` on the real topics,
  `joint_states`, `odom`, `scan` with their decoders; a `backend` per entry), `sim_only` (the `overview` camera) and `camera_topics` (the BG2
  sim's topic naming, unchanged). Every value has `source` and `ref`. `real_topics.py` and `camera_topics.py` are thin views (same public functions).
- New location `sg2_sim` for the SG2 in the sim: the same entries as the real site (equal except the name and `overview`). `site.site_name(env)`
  picks the site by robot (`ROBOT`, else `default_variant`) and backend (`AIWORKER_REAL_ROBOT=1` -> `sg2_yujin`). BG2 stays `aiworker_sim`, pinned by the golden.
- Config layers in `site.write_site`: `write_common_layer` (shared) and `write_site_layer` (name, ENV, MAP). `run_scene.sh` passes `ROBOT` to the API.
- Old test edited: `tests/test_real_site.py::RealTopicDataTest` reads the new data file (the old yaml is gone). Tests: `tests/test_site_connections_data.py`.
- Not done here: the sim does not publish these topics yet (job C2); until then the ROS entries of `sg2_sim` are red.

## sg2-s1: the real motion service runs on the SG2 in MuJoCo (`--link mujoco`)
- `aiworker_robot/real/mujoco_link.py` (`MujocoLink`, a `RosLink`) and `mujoco_world.py`: a physics thread steps the scene in real time and
  follows each trajectory (linear between the points); goals end `succeeded` (last point reached, joints near and at rest), `aborted`
  (not there SETTLE_S later: the servos then hold), `canceled` (cancel, cancel_all, a newer goal on the same joint) or `rejected` (the controller
  does not own a joint), like `FakeLink`. The fingers are driven only when the profile states the open and closed angles, else `unsupported`.
- `sim/scenes/sg2/workbench_pick_place.xml` (own folder: the BG2 scene list and its start-clearance test stay as they are); `scene_loader.py` welds a base that has a free joint (the SG2's swerve base) and adds the cameras
  as for the BG2. `sim/models.yaml`: `ffw_sg2` is `available`, `base: fixed`.
- The service has `/scene`, `/rgbd`, `/snapshot.png`, `/camera/<name>.png` on the sim link (`SceneRoutes`, shared with `AiworkerService`); on the
  robot link they answer 501 `unsupported` (`/camera/<name>.png` answered 404 before). `RealProfile` has `poses`.
- `python -m aiworker_robot.real --link mujoco [--scene NAME]`; `make sim-sg2` (host, no docker). Not wired: `make sim ROBOT=ffw_sg2` in the container.
- Tests: `tests/test_mujoco_link.py` (one Link contract for FakeLink and MujocoLink), `test_real_sim_service.py`, `test_sg2_scene.py`,
  `test_real_scene_routes.py`, `test_make_sg2_sim.py`.

## real-buttons-set: the real button set offers only what the SG2 can do, sized to the step clip
- Removed from `buttons_real.json`: `init`, `pick ready`, the four gripper buttons (no `pick_ready` pose, no finger angles on the SG2; groups `ready`
  and `grip` go too). Head, lift, tool-roll and line buttons are nudges that fit one clipped step and now finish (before: a head, 5 cm line or 30 deg
  press could never finish). Needs one edit of `tests/test_real_run.py::test_the_motion_buttons_of_the_sim_are_all_there` (see the commit).
- Tests: `tests/test_real_button_set.py`.

## real-buttons: every button of the real dashboard run offline, and the skills say why a gripper or init button cannot work on the SG2
- Harness (`tests/real_buttons.py`, `tests/test_real_buttons.py`): the real service on a FakeLink (SG2 profile and kinematics) and every button of
  `configs/buttons_real.json` run through robot_agent's own plan reader, step runner and `SkillRegistry.execute`, disarmed and armed, from the
  startup pose and from bent elbows. Checks: disarmed refusals are clear and send nothing, no button passes a profile limit or one clipped step.
- `grip` no longer hides the service's refusal behind "joint state has no gripper_l_joint1": a gripper the service does not drive says so
  (the SG2: finger angles unknown). `init_arm` refuses before moving anything and says the grippers are not driven.
- `moveh` takes `dry` / `drz`: degrees added to where the head is now (new optional parameters, declared in the manifest; nothing else changes).
- Not verified: anything on a robot, `Ros2Link`. The change of the button set itself is on branch `real-buttons-set` (it needs one edit of an
  existing test, see its commit message).

## sg2-ui-config: the dashboard of the real SG2 comes up as location `sg2_yujin` with its own connections
- With `AIWORKER_REAL_ROBOT=1` the location is `sg2_yujin` (`site.REAL_SITE`, `site.site_name()`; used by `serve.py` too). The sim keeps
  `aiworker_sim` and its output is pinned by a golden (`tests/data/sim_site_golden.json`).
- Connections from data (`configs/real_topics.yaml`, `aiworker_robot/real_topics.py`): the three real cameras on the `/compressed` topics
  (ZED head, left and right RealSense; no overview, no sim topic) and read-only `/joint_states`, `/odom`, `/scan`, `/estop/state`, decoded by
  `aiworker_robot/state_codecs.py`. No action, command topic or `cmd_vel`: the robot moves only through the real motion service.
- `detector` AI card is not declared on the real robot (`tasks.ai_cards_for`, `AI_CARDS_ALL`; `AI_CARDS` follows the switch); vlm and stt stay.
- A real start with `--camera-kind auto` asks for `ros_topic` (`serve.requested_camera_kind`): no http fallback to a missing scene server.
- Known limit, in robot_agent: a connection cannot set QoS (always reliable, volatile), so `/estop/state` (published on a change only) stays
  without data until the first e-stop event. `docs/real_robot.md` "Dashboard connections of the real robot".
- Tests: `tests/test_real_site.py` (FakeLink-free, pure data and temp folders). Not run: anything on the robot.

## real-int: the real robot streams (real-ros, sg2-profile, real-run) merged and joined
- One switch, `AIWORKER_REAL_ROBOT=1` (was `AIWORKER_REAL` for the skills and `AIWORKER_REAL_ROBOT` for the buttons): the four safety skills, the
  manifest and the dashboard buttons follow it (`configs/real_pack.py`, `site.py`).
- The real service starts on `profile/ffw_sg2.yaml`: limits, step caps (`max_step`, the smaller of it and the command line) and speeds. The SG2's
  gripper angles are unknown, so the grippers are not driven (rejected, no gripper in `/state`) instead of the service failing to start.
- `--kinematics aiworker_robot.real.sg2_kinematics:build` (passed by `sim/scripts/run_real.sh`): `GET /tool_pose`, `movel`, `movet` on the SG2 from its URDF.
- Review fixes: `run_real.sh` passes `--latch-dir "$OUT"`; `robot_arm` is an operator action (not in the manifest, button plan `robot_arm::by="operator"`);
  the gripper step is clipped like the joints; a profile whose `name` is not the controllers' robot (`ffw_sg2`) is refused.
- `docs/real_robot.md` is one page. Tests: `tests/test_real_integration.py` (a FakeLink only). Not run: anything on the robot, `Ros2Link`.

## real-ros: the real robot motion service `aiworker_robot/real/` (ROS 2, safety layer) and the skills robot_arm, robot_disarm, robot_stop, robot_safety
- Same HTTP protocol as the sim scene server (`MotionClient` and the skills run unchanged); starts DISARMED; step clip, speed limit,
  watchdog (stale state or lost link disarms and cancels), stop, e-stop latch. `docs/real_robot.md`.
- Tests: `tests/test_real_link.py`, `test_real_safety.py`, `test_real_protocol.py`, `test_real_skills.py` (a FakeLink only; protocol
  parity with the sim). NOT verified: anything on a robot, `Ros2Link` against rclpy.
- The four skills are listed and declared only with `AIWORKER_REAL_ROBOT=1` (`configs/real_pack.py`, `configs/manifest_real.yaml`, merged by the adapter): five existing test modules pin the exact skill set of the sim, so the sim's pack is unchanged.

## sg2-profile: the FFW-SG2 as data, a URDF kinematic model, and profile selection by `AIWORKER_PROFILE`
- `profile/ffw_sg2.yaml` (19 joints, limits `sourced` from the robot's URDF copied to `profile/ffw_sg2/`, speed/step caps and the
  all-zero `ready` pose `assumed`; gripper open/close angles null and no `pick_ready`, because they are not known),
  `variants/ffw_sg2.yaml` (SG2 joints and tool point; still a skeleton, the sim refuses it).
- `aiworker_robot/urdf_kinematics.py`: forward kinematics from a URDF and a kinematics-only MJCF for robot_body's `Chain`.
- `skills/_robot_data.py`: the profile is `AIWORKER_PROFILE` (default `ffw_bg2`, so the sim is unchanged).
- Tests: `tests/test_sg2_profile.py`, `tests/test_urdf_kinematics.py`. Not run: anything on the real robot. See `docs/profiles.md`.

## teleop-entry: the TELEOP config group lists the `leader` function (Leader arms card)
- `aiworker_robot/configs/tasks.py`: `TELEOP = {'functions': [{'name': 'leader', 'label': 'Leader arms'}]}` (topics default to
  `/teleop/leader/state` and `/command`). Without it the dashboard lists no teleop function. `docs/real_data_pi05.md` no longer says "not added yet".
- Tests: `tests/test_teleop_entry.py` (group exists; robot_agent's own `_functions` parses it; name equals robot_teleop's `leader_core.NAME`).
  Not run: the card on a real UI or with the real `leader` node.

## pi05-guide: user guide for recording real two-arm data for pi0.5 (docs only)
- New `docs/real_data_pi05.md` (Vietnamese first, English small): hardware, leader, bring-up, safety, recording, daily checklist,
  export to LeRobot v3, sanity check, 10-step `lerobot-train` smoke run, hand-off, and the open hardware questions.
  Nothing in it has been run on the real robot or with the real LeRobot; each step says so. Photos in `docs/img/`.

## sim-bar-map-group: the MAP group is served by GET /skill-configs, so the dashboard shows the Map tab and the Sim bar (owner found live 2026-12-07)
- Bug: the agents attached and the picture was copied, but `GET /skill-configs` had no `MAP`: robot_agent lists only its known groups
  and the groups the site file or the common file holds, and `tasks.MAP` was written to neither (`GET /skill-configs/MAP` alone found it).
- Fix: `MAP` is a site-only group (`CONFIG_LAYERS['required']` = ENV, MAP, as kcare; the picture and the frame are the site's) and
  `site.write_layers` writes it into the site's `skill_configs_override.json`. A site that already exists gets it by a one-time,
  key-level, idempotent migration (`site.add_missing_site_groups`): only an absent `MAP` is added, every other key and a `MAP` the owner
  edited stay, one line is printed when it adds.
- Tests: `tests/test_site_map_group.py` (fresh start, old site with edits, kept MAP, second start, unreadable file, robot_agent's
  ConfigManager merge, `GET /skill-configs` of a real robot_agent app, the picture URL). Changed: `test_config_layers.py`
  `test_the_site_file_keeps_only_what_differs` pinned the site file to `{'ENV'}`; it now expects `{'ENV', 'MAP'}`.
  Frontend check (robotapp MapConfig, read only): see docs/sim_bar.md; no mismatch found. Docs: `docs/sim_bar.md`.

## sim-bar-ros-attach: the Sim bar agents are attached also when robot_agent's ROS node is made after serve.py (owner found live 2026-12-07)
- Bug: with ROS on (`ros_topic` cameras) `sim_agent.attach` returned silently when `dm._ros_node` was still None; robot_agent makes
  that node lazily (the saved connections load in a thread), so `sim_command` / `sim_pose` were never registered:
  `GET /agent/sim_command/get` -> `No device agent "sim_command"`, the dashboard had no map and no reset buttons.
- Fix: `attach` wraps `dm._get_ros_node` once; right after the real node is made the two agents join `node.agents` (never replacing
  existing ones); a node that is already there, or made while the wrapper is set, gets them at once. The no-ROS path (SimNode) and
  `AIWORKER_SIM_BAR=off` are as before (off now wraps nothing and says so).
- No path is silent now: every case that does not attach prints one line saying why, and the late attach prints the same
  `Sim bar agents sim_command, sim_pose -> <scene>/sim/command` line as the early one (`serve.py` uses `sim_agent.attached_line`).
- Tests: `tests/test_sim_agent.py` `LateAttachTest`, `NotAttachedSaysWhyTest` (a fake manager with a lazy `_get_ros_node`). Not
  verified: a real ROS node. Docs: `docs/sim_bar.md`.

## sim-bar: the Map tab's picture and Sim bar (`↺ objects`, `↺ everything`) for the workbench (owner request 2026-12-07, phase G1)
- Why: kcare's Map tab has a top-down map and a Sim bar; the AI Worker's sim had neither, and the owner put the items back by hand
  with a script of skill calls. Scene: `workbench_pick_place` only; scenes and object editing are G2 / G3 (refused by name).
- New: `POST /sim/command` of the scene server (MOTION=1, loopback; `aiworker_robot/sim_command.py`): `state` (objects, spots, robot,
  `caps` all false) and `reset` objects | scene | all. A reset is refused while a motion runs or the e-stop is latched. The driver
  puts free bodies back from the model's `qpos0` under its physics lock; `all` also takes the robot to the ready pose, hands open, and
  keeps the sim clock.
- New: device agents `sim_command` and `sim_pose` (`aiworker_robot/sim_agent.py`, attached by `serve.py`) so that robot_agent's
  `POST /agent/sim_command/send` reaches the scene server; `AIWORKER_SIM_BAR=off` skips them. Without ROS a small stand-in node holds
  them (the agent then has a node where it had none: a behaviour change of the no-ROS http mode, not of the skills).
- New: `tasks.py` `MAP` (picture `map/topdown.png`, frame, bench and place surfaces, pose, `sim: {agent: sim_command}`), the picture
  (`sim/scripts/render_topdown.py`, copied into the site folder at every start) and `aiworker_robot/map_frame.py` (pixel <-> world).
- Tests: `test_sim_command.py`, `test_sim_agent.py` (through a real robot_agent app), `test_sim_map.py` (the three item starts land on
  the table in the picture), `test_sim_objects_mujoco.py` (real MuJoCo, skips without it). `reset objects` supersedes the old
  put-the-items-back script. Docs: `docs/sim_bar.md`.

## find-log-image: `find` shows its camera picture on the dashboard like kcare_robot's `find` (owner request 2026-12-07)
- Why: the dashboard's camera/log panel stayed empty during an aiworker `find`; kcare_robot's `find` blanks it and then
  shows the detections.
- `find` (vision): `log_data({'log_image': black frame})` at the start; after each look `log_data({'log_image': frame})`
  with every detector box (orange, label + score), the located ones green with the asked name, and a header with what was
  asked / found. A look that found nothing shows the raw frame and the header. New `skills/_log_image.py`; `_vision.look`
  keeps the detections (`_seen(..., record)`).
- Never raises, never changes the result and puts no image in it. A drawing failure pushes the raw JPEG with `viz_error`
  (the path taken where Pillow is missing and cv2 too); without cv2 the boxes are drawn and the labels left out.
- Not changed: the skill's parameters and result, so the manifest version of `find` stays 1.4 (its pin is in
  `tests/test_find_vision.py`). No existing test changed. New: `tests/test_find_log_image.py`.
- Not verified: no live run (the dashboard was not looked at); a real JPEG from the sim camera went through the cv2 decode
  only in a unit test.

## find-kcare-like: `find` takes free-text names like kcare_robot's `find` (owner request 2026-12-07; skill `find` 1.4)
- Why: the plan step `find::yellow` failed with `find: unknown object yellow (known: cube, cylinder, block, red cylinder,
  blue box)` (code `unsupported`): `_vision.known()` refused every name outside the five of `sage_namemap.OBJECTS`.
- `find` (and so `pick` / `place`): any text is a name and goes to the detector as it is (`yellow.`). The five names stay
  as **aliases** (`cube` = `red cube`, `block` = `yellow block`, `pick_cube` ...; also their words), with their declared
  facts and the same checks and prompt as before. `_vision.known()` is now `resolve()`.
- Inputs as kcare_robot: `names[@place][|N]` (comma list, a site place checked by `move_to`, N runs), `views` (head
  positions in turn until found; default the one look from `look_head_ry`), `once=false` (every place of the site after
  the runs fail; the robot has no base, so this repeats the looks). The head only moves; stop and e-stop checks, never
  raising, `ok` / `code` / `msg` and `found()` (done only when every name is located) are as before.
- Several matches of one word (`red` = cube and red cylinder): kcare_robot's selector rule, score 0.8 + distance to
  `target_distance` 0.1 + picture centre 0.1 (`skills/_select.py`, checked against visionserve's `select_target_object`).
  New `FIND_CONFIGS select` and `free_text` (both `assumed: True`; the numbers are kcare_robot's, not measured here:
  with `distance_sigma` 0.01 the distance term is about 0 until `target_distance` is measured for this head camera).
  Aliases keep taking the most confident one.
- A found thing that fits a declared object takes its facts (`yellow` is the block, gripped as declared). Any other is
  measured from the depth (`_locate3d.seen_free`): entry `body: None` + `facts` {width_m, depth_m, top_m, bottom_m,
  measured}. `pick` grasps from them (new fact `measured_min_height_m` 0.03 in `grasp.json`, assumed; a wider-than-gripper
  object is refused as before) and `place` sizes the release from what pick measured or from a free-text target.
- Not mirrored from kcare_robot: the `grasp` network and wrist camera (find_grasp), `islying` / approach poses, base
  moves, `find_once`'s two cameras, `others` / `verify` / products, `max_instances`; aiworker has one head camera.
- Existing tests changed because the owner asked for this behaviour (each says so in its comment): the refusal of
  `banana` in `tests/test_find_vision.py` and `tests/test_find_head.py`, the key list of `FIND_CONFIGS` and the find
  version pin in `tests/test_find_vision.py`, and the golden case `find_vision_unknown_name` (replaced by
  `find_vision_free_text`, recorded anew). No other check was changed. New: `tests/test_find_freetext.py`.

## layers: common / site config layers (no contract change, effective config unchanged)
- `configs/tasks.py` declares `CONFIG_LAYERS` (`ENV` site-only, the rest common). `site.write_site` creates
  `configs/common/skill_configs.json` (`FIND_CONFIGS`, from `tasks.py`) and the site's `skill_configs_override.json` (`ENV`)
  when they are absent, so `GET /skill-configs/layers` answers 200 with nothing missing. The AI cards are as before.
  Test: `tests/test_config_layers.py` (merged `ENV` and `FIND_CONFIGS` equal the `tasks.py` values).

## cards-vlm: the AI card `llm` is now `vlm`
- `configs/tasks.py` declares the mandatory card as `vlm` (same Ollama server and model) with `aliases: ['llm']`, so
  older connection ids and code that asks for `llm` still resolve. No other behaviour change. Test: `tests/test_vlm_card.py`.

## places: named places for the workbench (declared data, no core change)
- `configs/tasks.py` declares `ENV`: `green mat`, `left bench spot`, `centre bench spot`, each with a `point` {x, y, z}
  (z = the height of the surface), `loc` at the origin (the robot has no base), and its `source` (file:line) or
  `assumed: True`, plus `reach` (which hand reaches it, from an offline kinematic check).
- The manifest now lists them (`places`), so the plan gate no longer refuses `on <object> -> <place>` as "not a place".
- `place` accepts a declared place name (`place::cube>>left bench spot`): the held object stands on that surface
  (`skills/_places.py`). Object names and `x,y,z` work as before. Tests first: `tests/test_places.py`.
- New skill `move_to` (action `MoveTo`, `skills/goto.py`): the planner puts a MoveTo before every Place at a place and
  robot_agent's run guard wants the robot AT it. The robot has no base, so the skill names a declared place and moves
  nothing (`isdone`, `arrived` = the place); an unknown name is `absent`. A declared no-op was tried first: the guard
  refused the Place ("the robot is at None"). Direct plans: `move_to::left bench spot` then `place::left bench spot` is
  judged ok; `place::<object or place>` alone is now judged "needs a MoveTo" (it was "unchecked"); `place::x,y,z` (the
  button) is judged as before.
- `centre bench spot` is at y 0.05, not 0.00: `pick` takes the hand by the sign of y, so an item put at y 0.00 was picked
  again with the right hand, which cannot reach the left spot (found by a skill-level walk of the two tasks).
- The places stay in the search (no `search: false`): with it the planner dropped the Find and Pick of the first item.
- Three existing tests list the skill set (`test_robot_pack.py` twice, `test_manipulation_pack.py`, `test_serve.py`): `move_to`
  was added to each list.

## share-make: shared make plumbing and script verbs (needs robot_body `share-make`)
- Release file, port question, card lines and `run_scene.sh` verbs come from robot_body; same dry runs and cards
  as before. An older robot_body is refused (no `mk/repo.mk`).

## share-make: the same refusal as the other robots (needs robot_body `share-make`)
- `make run|status|logs` without `SIM` print one line, which names the real robot API port (8210); the warning
  line before it is gone.

## share-skill: shared test tools, `find` answer and stop checks (no behaviour change; needs robot_body `share-skill`)
- `find` / `pick` take the asked names, the answer shape and the stop checks from `robot_body.skill`.
- `skill_golden.py`, `live_smoke.py` and `test_stop_flags_record.py` use `robot_body.testing`; the recorded golden
  file and the comparison tests are unchanged.

## fix3: the e-stop latch survives a restart of the scene server (needs robot_body `fix3`)
- `sim/scripts/scene_server.py` keeps robot_body's saved latch (`sim/out/estop_latched.<robot>-<backend>.<distro>`):
  only `/estop/clear` removes it. The tests and `live_smoke.py` keep theirs in a temporary folder (`ROBOT_LATCH_DIR`).
- `aiworker_robot.serve`: an API started over a latched scene server starts latched too, also when the server comes
  up later (before: `GET /robot/estop` said `estopped: false`).

## fix2-int: the first `make check SIM=issac` records the view's pid
- The whole `mkdir && cd && start &` chain went to the background, so `view.pid` was written before its folder existed:
  the check said FAILED while Isaac still started, and `make terminate-issac` could not find it. Now only the view is
  backgrounded. Test first: `test_issac_check.py` (found by the live run).

## fix2-safety: pick and place command nothing after an unhealthy move on the way down (behaviour change)
- A move above or down to the object / target that fails with any code but `blocked` or `unreachable` ends the skill
  with that code and says where the arm was left: no way back up, no next tilt, no move to rest. This covers `hw_fault`,
  `timeout`, `estop`, `cancelled`, `software`, `unknown`, and also `busy` (another command uses the arm) and
  `unsupported` (moving cannot help).
- `place`: a way back up that fails is reported with its code (before: the code of the way down).
- Tests first: `test_way_down_stops.py`. No existing test changed.
- Docs only: Stop always stops at once, also for skills declared `interruptible: false`.

## fix2-ops (needs robot_body `fix2-ops`)
- `make check SIM=issac` no longer stops the live Isaac service (it did, through `terminate-issac`, and its port
  guard asked to kill the API). It restarts only its own view, then refuses a busy GPU with a `FAILED` line.
  The view is stopped with robot_body's `stop_one` (waits, SIGKILL after 30 s, never a reused pid).
- `fetch_models.sh` downloads the commit of `sim/assets.lock` (before: the newest one). A download at another
  commit is moved to the locked one; local edits there make it stop.
- The API's pid file and log are `[issac_]api_<port>_<distro>.pid|.log` (humble and jazzy share `sim/out`); `stop`
  also ends a server recorded under the old name, `status` does not see that one until it is restarted.
- Old test edited: `test_run_scripts` (`..._stop_ends_both`, `test_logs_names_both_logs`) expects the distro in
  the API's file names, and its env names `ROS_DISTRO=humble`.

## fix2-dedupe: stop flags and RGB-D code come from robot_body (needs robot_body `fix2-dedupe`)
- No behaviour change. `skills/_rgbd.py` and `mujoco_rgbd.py` only re-export; `GET /rgbd` is `door.rgbd_route`.
- Removed `refused_before_send` and `agent_modules` of `_motion_client.py` (nothing called them from outside); the
  two `robot_agent` imports stay here, as loaders for `skill.stop.agent_modules_from`.
- No old test edited; new: `test_stop_flags_record.py`, `test_rgbd_record.py` (recorded before the move).

## effects: the manifest declares action rules for the plan check
- New `pack:` section (schema 2, on the household pack): scene_info, look, arm_joints, arm_pose, movel, movet, lift
  and dlift are judged by `POST /plan/check`. No rule has a `pre` or effect: planned runs are not gated by it.
- Still unchecked: grip, movej, moveh, grasp_succeed, init_arm. No skill changed.

## cards-fixes: without a `detector` card `find` answers "not configured" (behaviour change)
- A running robot (an agent runs, or `ROBOT_SKILLS_PKG` names the robot) no longer answers `find` from the simulator's
  ground truth: `isdone: false`, code `unsupported` (as mir_robot), "create it in Connections → AI". Also when
  robot_agent cannot be imported there.
- `pick` and `place` fail with the same reason and code before anything moves; `place` also at `x,y,z`.
- The truth is left only to a bare script or test (no running agent, no `ROBOT_SKILLS_PKG`); `scene_info` is unchanged.
- `SIM=issac` has no depth, so vision `find`, and with it `pick` / `place`, cannot be done there by a running robot.
- Manifest find 1.3, pick 1.3, place 1.1 (`unsupported` added to the errors of `pick` and `place`).
- Tests first: `test_find_vision.py` (`NotDeclaredTest`, one test in `BareScriptTest`). Existing tests changed there:
  `test_without_a_detector_card_the_scene_truth_answers_as_before` (replaced by the refusal tests) and
  `RealCoreTest.test_a_location_without_the_detector_card_has_no_detector` (now `..._is_not_configured`).
- Golden traces `find`, `find_absent`, `pick_absent`: only the message changed, "no detector card" is now
  "no robot is running here" (the one case left that answers from the truth).

## fw-design: stale statements
- Docs only: a live Isaac service exists (card, site index), `issac_venv` is a named volume, the make dispatch is
  robot_body's shared flow.

## fw-box: fw-int and main merged (needs robot_body `fw-box`)
- `terminate`/`status`/`logs` end 1 with Docker's own words when Docker does not answer (robot_body `sim_guard.mk`).
- Tests changed: `test_run_split.py` and `test_terminate_port.py` used `DOCKER=false` for "no container"; they now use
  `tests/docker_without_container.sh`. Dry runs `run_sim_dryrun.txt`, `sim_ctl_dryrun.txt` recorded again (guard lines).
- Golden traces: fw-int's own follow-up (its merge of main, below) is taken as it is.
- `test_container.py` (message test) names `ROBOT_BODY_DIR` (`make test` drops it and the fake `PY` cannot find it).

## fw-box: review and new-user findings
- `SIM_CONTAINER=<name>` now reaches run/status/logs/terminate and the `RUNNING` line (they used `aiworker_<distro>`).
- A robot_body without `mk/container.mk` is refused as too old; `make check` without mujoco is one line.
- Docs: stop with `make terminate-mujoco`; install step, needs and own names.

## fw-box: what was copied now comes from robot_body
- `make install USE_CURRENT=1`: robot list by robot_body's `pip_into.sh`, Isaac by `setup_issac.sh into`;
  `install_pkgs.sh` keeps `link` and `mujoco`. `check SIM=issac` uses `SIM_PORT_GUARD`.
- Old tests changed or moved to robot_body: `test_install_current_sim.py` (kinds robot and issac),
  `test_issac_auto.py` (class `Pins`), `test_install_visionserve.py` (removed),
  `data/run_sim_dryrun.txt` (port guard line).

## fw-box: left-overs of the old container format
- `UID1000_USER` and the Dockerfile wording are gone from `sim/docker/ros/*.env`; the site page
  `website/docs/containers.md` describes the shared format; `run_scene.sh` comments say the Isaac run folder is shared.
- `tests/test_run_scripts.py`: the scripts no longer inherit an exported `ROBOT_BODY_DIR` (one test failed with it).

## fw-box (a): robot_body's one container format (needs robot_body `fw-box`)
- Removed `sim/docker/Dockerfile`, `sim/docker-compose*.yml`, `sim/scripts/aiworker_container.sh`: robot_body owns
  them. `mk/container.mk` is now a declaration (`BOX_*`).
- Mounts: `/workdir` (read only) and `/workdir/aiworker_robot` (main checkout); `/sim` and `/aiworker_parent` are gone.
  Existing containers are refused until `make install RECREATE=1`.
- `AIWORKER_PARENT` is now `BOX_WORKDIR`; `AIWORKER_GPU` is now `BOX_GPU`; MuJoCo's API runs `ROBOT_AGENT_DIR`.
- Isaac's run folder is `$SIM_OUT/issac` for every checkout (was one per checkout): a second checkout now stops or
  replaces the service of the first.
- New: `make check-deps`.
- Tests edited (each described the removed script, compose files or paths): test_container (replaced by a declaration
  test), test_sim_docker (compose name tests removed), test_issac_auto and test_isaac_shared (by-hand script tests
  removed), test_integration, test_makefile (removed `UID1000_USER` and `COMPOSE_PROJECT`), test_install_env,
  test_issac_hooks (folder refusal tests removed: robot_body's script refuses), test_issac_live (one run folder; "another
  checkout stops only what it started" removed), test_run_api (MuJoCo's agent is `ROBOT_AGENT_DIR`), test_run_verdict
  (fake docker, `BOX_FOLDERS=` because its fake parent folder does not hold the checkout), test_run_split and
  test_sim_ctl_shared (paths; both dry-run records recorded again), ready_docker.sh.

## fw-box-b: requirement files (needs robot_body `fw-box`)
- `sim/requirements/{robot,mujoco}.txt` replace the lists of `install_pkgs.sh`; `setup_api.sh` and `setup_mujoco.sh`
  are removed (robot_body `mk/sh/deps.sh`).

## fw-int: fw-run and fw-api together, on top of today's main (needs robot_body `fw-int`)
- The API's venv links `robot_body` too (`setup_api.sh`, `install_pkgs.sh`), `run_scene.sh` puts
  `ROBOT_BODY_DIR` first on the API's path, `make test` uses `ROBOT_BODY_DIR`. Without it the API had no skills
  adapter and no e-stop hook. An existing container is relinked by the next `make run`.
- `find` and `pick` keep main's behaviour inside the shared wrapper; `find` still accepts extra parameters;
  every missed grasp carries `grasp_failed`; `pick` lists `perception_unavailable`; `find` lists no new code.
- The user's dashboard connections are kept by robot_body's `launch.site.write_folder` (the copy here is gone).
- Golden traces: seven cases changed on main (head tilt before a look, pick retries, higher block grip) were
  recorded again from MAIN's code, not from the merged tree: `find_vision`, `find_vision_absent`,
  `find_vision_bad_detection`, `find_vision_down`, `find_vision_no_depth`, `pick_empty_after_lift`, `place`.
  The recorder's made-up picture is now a real coloured one (find checks the colour).
- Old tests edited: `test_run_scripts` (four linked repos), `test_install_current_sim` (robot_body listed),
  `test_serve` (`warmup_servers` is expected, it was subtracted). New: `test_make_test_path`, `MissCodeTest`.
- Merged main again (ai-cards, no-live-sim guard): golden cases `find`, `find_absent`, `find_vision`,
  `find_vision_absent`, `pick_absent` recorded again from MAIN's code; the recorder's "server down" address is now
  a port it holds itself (the guard's refusal text would else be recorded); fw-int's test modules import the guard.

## ai-cards: `find` and `pick` use the `detector` AI card (behaviour change)
- `configs/tasks.py` declares `AI_CARDS` (`llm`, `stt`, `detector`, all on this machine); `SERVER_CONFIGS` is gone. A
  saved `visionserve` connection is no longer what `find` reads: the card has its own lines.
- `find` and `pick` results of a camera look add `detector` `{line, label, model, fallback}`; `msg` says when a reserve
  line served. No card: the simulation's truth, as without a role before (**delete the card** to get that; disabling its
  lines is an error). A card that cannot be used or whose lines all fail: `perception_unavailable`, as before.
- Decision logic and thresholds unchanged. Manifest find 1.2, pick 1.2. Needs robot_agent with AI cards.
- Tests changed for this: `fake_detector.py` (fakes `robot_agent.core.ai_cards`), `test_find_vision.py` (card instead
  of role, no model in the request, new reporting tests), `test_site_connections.py` (one test added),
  `test_serve.py` (`/connects` also lists the three cards; needs the new core).

## find-pick-fix: `find` checks what it sees, tilts the head; `pick` retries (behaviour changes)
- **`find` now moves the head** (only the head) to `FIND_CONFIGS look_head_ry` before looking through `head_cam`;
  `look_down=false` turns it off. Refused while stopped or cancelled (`estop` / `cancelled`); other failures of the
  tilt fail the find. Manifest find 1.1.
- Detector model `grounded-sam` (was `rfdetr-gdino-sam-etri`).
- One detector request names every known object; a boxed thing is given to a name only if its top size, height above
  what it stands on, shape and colour fit the declared data (`configs/grasp.json` `shape`, `colour`;
  `FIND_CONFIGS colour_hues_deg`). Wrong or absent objects are no longer reported found. `trials` fresh pictures.
- `pick`: the close is commanded again while the fingers still move (`close_tries`), a missed grasp is retried with a
  new find (`trials`, default `pick_trials`), the tall block is gripped higher (`grasp_depth_m`; `place` releases it
  2 cm higher accordingly). Manifest pick 1.1.
- Tests first: `test_find_identity.py`, `test_find_head.py`, `test_pick_grasp_retry.py`.
- Existing tests changed for these behaviours: `test_find_vision.py` (joint prompt, model, config keys, coloured shot,
  head tilt stubbed), `test_locate3d.py` and `fake_detector.py` (round tops, joint prompt), `test_find_sim.py`
  (unknown bodies, no tilt without motion, block pick, hold judged 4 s later), `test_pick_skill.py` /
  `test_place_skill.py` (block grip height), `test_pick_hold_check.py` (one trial).
## fw-run: review findings
- `SIM_CONTAINER` names the container of every step (`AIWORKER_SIM_CONTAINER` still works).
- The Isaac pip lines come from robot_body's `mk/isaac/pip_lines.sh`; sizes are said before the image build, the
  mujoco venv and the model download; `make install SIM=issac` refuses a robot_body outside the mounted folder.
- `make run` refuses a stale container before the model download.
- Old tests edited: `tests/data/run_sim_dryrun.txt` recorded again. New: `tests/test_make_review.py`, and
  `RunNeverStartsTheView` in `tests/test_issac_hooks.py` (replaces the removed run-never-starts-the-view test).

## fw-run: the Isaac copies are gone (needs robot_body `fw-run`)
- Removed `sim/isaac/setup_issac.sh`, `sim/isaac/gpu_free.sh`, the `ISSAC_*` lines of `jazzy.env`, the own
  `run|terminate|status|logs` recipes of `mk/issac.mk` and its EULA and pin code: all are robot_body's.
- `make check SIM=issac`, `build-issac` and `run SIM=issac` now use the same shared setup script (it also installs
  mujoco, pyyaml and Pillow into `issac_venv`); robot_body must lie under `AIWORKER_PARENT`.
- `install_pkgs.sh issac` run by hand (not through make) no longer has default pins.
- Tests edited: test_issac_hooks (guard for the own recipes removed), test_isaac_files (targets, setup path; setup
  script and run tests removed, covered by robot_body tests/isaac_mk and test_issac_live), test_issac_auto (pins are
  passed in by hand runs; the setup script's own default test removed), test_issac_live (GpuFree runs the shared
  script), tests/data/run_sim_dryrun.txt re-recorded.

## fw-run: integration of the three lanes
- `make run SIM=issac` stops a left-over one-shot view again (it holds the GPU); `make check SIM=issac` has its
  recipe on the shared flow.
- `make status SIM=issac` no longer prints the container state line or runs the Isaac setup check.
- Tests edited: tests/data/run_sim_dryrun.txt re-recorded (new flow); test_run_split pins robot_body and drops the
  caller's PYTHONPATH and ROS_DISTRO, and names this checkout `<REPO>`; test_run_scripts names the shared
  sim_proc.sh for scripts run with made-up container paths.

## fw-run-a: make run|terminate|status|logs|check come from robot_body's shared run flow
- Behaviour: `SIM=issac` picks jazzy; `make check` without SIM runs the MuJoCo one-shot; the stop sentence is
  `make terminate-<mode>`; `AUTO_INSTALL=0` only looks (a stopped container is not started); our previous sim is
  stopped after the container step, before the port guard. `make install` is robot_body's recipe.
- The target `ensure-mujoco` is gone (`make run` calls the container script).
- Old tests edited: test_makefile (AUTO_INSTALL=0 looks with check-mujoco; the missing-container sentence is the
  container script's; install verbs install[-mode]), test_install_env (same verb), test_integration (no
  ensure-mujoco; setup script names are in mk/container.mk), test_sim_ctl_shared (guarded recipes moved to
  robot_body), test_terminate_port (a ready fake docker tests/ready_docker.sh instead of echo; the view-pid fake
  answers inspect), test_run_verdict (fake docker answers image and mounts; stop sentence).
- Not updated yet: tests/data/run_sim_dryrun.txt (record again once the whole flow is merged).
## fw-run: SIM=issac declares the hooks of the shared run flow
- `mk/issac.mk`: setup, sim call, ports, model download, check and folder refusal for robot_body's flow. When the
  Makefile puts `issac` in `SIM_FLOW_MODES`, its own run/terminate/status/logs recipes are left out; terminate,
  status and logs still cover the one-shot view. Without it nothing changes.
## fw-run (c): the container and server scripts are robot_body's (needs robot_body `fw-run`)
- `sim/scripts/aiworker_container.sh` only sets this robot's values and calls robot_body's `mk/sh/container.sh`;
  `run_scene.sh` uses `mk/sh/sim_proc.sh`.
- Behaviour change: a container that mounts another checkout (or lacks `/aiworker_parent`) is now refused, not warned
  about; `RECREATE=1` recreates it, also when nothing is stale. A venv is judged by its setup script's `check`.
- A server that hangs at start is stopped (it stayed behind without a pid file).
## fw-api: main merged in, review findings fixed (not merged)
- Main's `GET /rgbd` and vision `find` are in. `/rgbd` is a `routes()` entry; `scene.rgbd_shot()` uses the shared
  client (so: no environment proxy, no redirects) and, like every answer, has `ok` and `code`. Its messages stay.
- Every failure of `find` has a code (api_contract.md R10): data it cannot read from the camera, detector or scene is
  `perception_unavailable` (robot_agent waits and tries again; main read many of these as "not seen"); a
  programming error is `software`. `rgbd_shot` failures: api_contract.md R11. Manifest `errors` of `pick` and
  `place` add `perception_unavailable` (they pass on `find`'s code).
- **robot_agent reads "unknown" before, "software" now**, so it ends the run instead of checking and replanning, for:
  `arm_joints_bad_arm`, `dlift_no_inputs`, `find_nothing_asked`, `grip_no_inputs`, `init_arm_full_hand`,
  `moveh_unknown_name`, `movej_misspelt`, `movej_nothing`, `pick_bad_arm` (cases of `tests/skill_golden.py`). So
  `InitArm` refused while a hand is full now ends the run (R6).
- Decided: the skills may import `robot_body` at load time, its stdlib part `robot_body.skill` only. Whatever imports
  an aiworker skill (robot_agent too) needs `robot_body` importable; the venv link is still open (blocker B1 below).
- Tests edited: `test_skill_contract.py` `Imports` (allows `robot_body.skill`; now refuses every other package
  outside the standard library, not just five names, and the rest of `robot_body`); `test_rgbd_math.py` `Client`
  (mocks the shared client; the refusal answer has `ok` and `code`); `test_skill_golden.py` ("unknown" may become
  "software" only for the cases above); `test_skill_shared.py` `FailureCodes` leaves out the `rgbd_shot` cases (not
  a manifest skill). Golden cases added for `/rgbd` and vision `find`, recorded from main.

## fw-api: make check-robot starts this service (not merged)
- `aiworker_robot.service.card_service`; `scene_info` / `look` and the service use robot_body's public
  `ServiceClient.fetch` and `loopback`. Tests added: `tests/test_card_service.py`.

## fw-api: service, launcher and site folder come from robot_body (not merged)
- **Needs robot_body in the API's python** (the same blocker B1 as below: `serve.py` and `site.py` import it).
- Repo copies removed: `HoldingGate` and the gripper holding (core), the service's own dispatcher and `POST /camera`
  code (core `routes()`), the camera-kind / ROS switch / uvicorn and site-folder code (`robot_body.launch`).
- Behaviour changes (api_contract.md): a foreign `Origin` may not POST for a picture while motion is on (S4);
  `/snapshot.png` and `POST /camera` refuse a frame older than declared (S3); `--scene-port` wins, else
  `AIWORKER_SCENE_URL`, else 9011, and the http cameras follow that address (V2); http camera connections carry
  `agent_name` (V4).
- Tests added: `tests/test_service_shared.py`. No existing test edited.

## fw-api: skill client, wrapper, result and stop hooks come from robot_body (not merged)
- **Do not merge before the venv links robot_body** (`sim/scripts/setup_api.sh`, `install_pkgs.sh`; robot_body
  docs/api_contract.md B1): without it the skills and the adapter (e-stop hook) do not load.
- Behaviour changes (api_contract.md): every result and hook answer has `ok` and `code`; `pick` / `place` refuse a
  misspelt parameter; no environment proxy, no redirects; a command that fails after it may have left is cancelled;
  a failed cancel after a timeout is said so; an empty hand in `grasp_succeed` is `grasp_failed`; the namemap has
  `health()`; manifest `errors`: `grasp_failed` (grasp_succeed, place), `hw_fault` (find).
- Tests edited: `tests/test_skill_golden.py` loses the expected-failure mark.
- `tests/test_skill_contract.py` `Imports` was red on this commit; decided in the top entry.

## vision-find: `find` looks with the camera when a detector is declared (behaviour change)
- New `configs/tasks.py`: `SERVER_CONFIGS` role `detector` (visions, connection `visionserve`, model
  `rfdetr-gdino-sam-etri`) and `FIND_CONFIGS` thresholds. **Because it is declared, `find` (and so `pick` / `place`) now
  needs a `visionserve` connection**; leave the role out (Global Configs) for the old ground-truth answers. `SIM=issac`
  has no depth: leave the role out there.
- `find` by vision: 3D object centre from `head_cam` depth and robot data, entries add `box`, `score`, `count`; names in
  `configs/sage_namemap.OBJECTS` (unknown = error); a broken detector is an error, never ground truth (docs/pick_place.md).
- Vision mode: `place` takes the held object's name from the table and does not measure its hang.
- `connections.json`: the user's connections stay across API starts (only the camera entries are rewritten; the http
  camera entries now carry `agent_name`).
- Install: `visionserve>=0.3,<0.4` in the robot packages (`make install`). Needs robot_agent with `SERVER_CONFIGS`.
- Tests first: `test_locate3d.py`, `test_find_vision.py`, `test_find_sim.py` (MuJoCo, fake detector),
  `test_site_connections.py`, `test_install_visionserve.py`.
- Existing test changed: `tests/test_serve.py` skill list leaves out the core's `warmup_servers` (robot_agent now lists
  it on every robot).

## vision-find: RGB-D shot of a sim camera (new route; `find` is unchanged)
- Scene server `GET /rgbd?camera=`: colour, depth (m), intrinsics and camera pose in the base frame, all from one copy
  of the world (docs/api.md). MuJoCo only; Isaac answers 501. The existing routes reply as before.
- Skills: `scene.rgbd_shot()` (client, not a plan step), `_rgbd.depth_at()` and `_rgbd.back_project()`.
- Test first: `tests/test_rgbd_math.py` (stdlib), `tests/test_rgbd_sim.py` (MuJoCo, EGL).

## unify: no command is sent while stopped (safety)
- `MotionClient` sends no `POST /command` while robot_agent's emergency stop is latched (reply `estopped` / `estop`)
  or its run is cancelled (`canceled` / `cancelled`); before, the command went out and was cancelled after.

## unify: the ready pose no longer starts in the bench (behaviour change, MuJoCo and Isaac)
- `ready` lift_joint -0.3 -> **-0.1** (robot.yaml, profile/ffw_bg2.yaml, sim/scripts/scene_loader.py). At -0.3 the
  gripper bases were 23.8 mm and the finger links 15.4 mm inside the bench of `workbench_pick_place` and `bin_sorting`.
  From -0.11 up every scene is clear (bin_sorting is the one that needs the most).
- Test first: `tests/test_start_clearance.py`; `make check-robot` item `environment.start_clear` (robot_body).
- Everything that goes to `ready` (service start, `init_arm`, `moveh`/`movej ready`, `pick` without a readable lift)
  now ends 0.2 m higher; the head camera looks from 0.2 m higher. docs/img re-rendered.
- Expected value changed: `tests/test_skill_body.py` init_arm lift and head targets, lift -0.3 -> -0.1.
- The behaviour suites (MuJoCo test and `sim/isaac/live_suite.py`) start in the real ready pose (no lift to 0 first).
- Tests restored (audit): stop() keeps a squeezing gripper's command (MuJoCo); a blocked straight line is a failure;
  the fake service records every POST and the "nothing moved" skill tests check that nothing was even asked for.

## unify: `SIM=issac` and who may command
- `make run SIM=issac` takes the remembered `api-set HOST=0.0.0.0` (API only) and `API_FILE`, and prints the same
  who-may-command lines as `SIM=mujoco`. The agent that must be able to enforce the list is the one that runs:
  `ROBOT_AGENT_DIR` for Isaac, the mounted one for MuJoCo.
- Test edited: `test_run_issac_is_running_once_the_api_and_the_scene_server_answer` finds the RUNNING line instead of
  taking the last line (the who-may-command lines now follow it), and also refuses a FAILED line.

## unify branch: who may command (security behaviour change, not merged)

- `make api-*` and `make run` take the robot_agent checkout by the rule of `ROBOT_BODY_DIR` (`ROBOT_AGENT_DIR` /
  `API_AGENT_DIR`, else where `import robot_agent` finds it, else the sibling of `AIWORKER_PARENT`). A file of
  another checkout under `AIWORKER_PARENT` is named to the container (`ROBOT_API_FILE`); one it cannot read is
  warned about, and a remembered `0.0.0.0` opens nothing the container cannot enforce. The container still runs
  the code of the mounted `robot_agent`.
- With robot_agent `unify`, commands and the e-stop clear need a local-network caller that is a program, a trusted
  dashboard or a page of the same address. `make api-list|add|delete|set`; `api-set HOST=0.0.0.0` is remembered and opens
  the API only; default stays 127.0.0.1; `make run` prints who may command; the API ignores `X-Forwarded-*`.
- Not changed: the scene server and its service routes keep their own checks.

## card branch: robot card (not merged)

New `docs/ROBOT_CARD.md`: what a robot must have, answered for this one; `make check-robot` / `compare-robot` judge it
(robot_body `card` branch). Gaps it finds are listed by the check and are not fixed here. Its evidence is in
`docs/evidence/` (real dashboard, services on the host: before / during / after the emergency stop, one short video).

## isaac branch: `make run SIM=issac` is the live service (not merged)

New: backend `issac` in `robot.yaml`, `aiworker_robot/isaac_driver.py`, `scene_server.py` with `BACKEND=issac` (the main
thread steps Isaac), `sim/isaac/gpu_free.sh`, `live_suite.py`, `evidence.py`; `tests/live_smoke.py --url/--agent` and an
emergency-stop check. Needs robot_body `isaac` branch.

Fixed: a failure on Isaac no longer exits 0. Closing Kit ends the process, so `scene_server.py` and `live_suite.py`
print their `FAILED` line first and hand the status to the world (`driver.exit_code`).

Fixed: `run|terminate SIM=issac` no longer touches another checkout's runs. `ISSAC_RUN_OUT` is now one folder per
checkout and holds the one-shot view's pid, log and `view.json` too (they were in the shared `/sim/out/issac`, the
owner's main checkout). A view started before this change is not seen by the new `terminate-issac`.

Behaviour changes:
- `make run SIM=issac` no longer fails with "not built yet": it starts the robot service on Isaac and the robot_agent API
  (RUNNING/FAILED); `status`, `logs`, `terminate-issac` cover it; `check SIM=issac` stops it before the view.
- `make run SIM=issac` refuses to start beside another GPU compute process (`GPU_SHARE=1` overrides).
- `run_scene.sh` puts `AIWORKER_REPO` (new, default as before) on the scene server's path.
- Tests changed on purpose (they asserted the old refusal): `test_isaac_files.py`, `test_run_verdict.py`,
  `tests/data/run_sim_dryrun.txt` (the `SIM=issac` blocks only).

Measured live (aiworker_jazzy, 2026-12-03): parity 100/0, 3.0 frames/s on 4 cameras, real-time factor 1.0, shared
behaviour suite 10/10, emergency stop and a skill through the robot_agent API.

## unify branch: the MuJoCo sim is a robot_body unified robot service (not merged)

New: `robot.yaml` + `variants/` (what the robot can do), `aiworker_robot/mujoco_driver.py`, `service.py`, `scene_manifest.py`,
the unified routes (`/health`, `/capabilities`, `/state`, `/command`, `/cancel`, `/estop`, `/estop/clear`, `/camera/<name>.png`),
robot pack hooks `estop`, `estop_clear`, `body_capabilities`, `make check SIM=mujoco|issac`, `tests/behaviour`, `tests/live_smoke.py`.
Needs robot_body with `robot_body.unified` (its `unify` branch).
Integration: the agent's Stop button cancels the running service command; the old routes refuse a foreign `Host` name;
`scene_files.py` is now robot_body's own scene reading; without ROS the dashboard's cameras are polled
(`stream_hz`, needs robot_agent `unify`).

Behaviour changes:
- Over a limit is REJECTED (`rejected`, code `unreachable`; slack 0.002), never clipped: `lift`, `dlift`, `moveh` and `grip` used
  to clip and say so in `msg`; `movej` and the arm refused already.
- Motion skills return `code` on failure (`unreachable`, `blocked`, `timeout`, `cancelled`, `estop`, `busy`, `unsupported`,
  `hw_fault`); the manifest lists them. A straight line with no solution is `status: rejected` there.
- A gripper close that stops on something is judged by the service: success with `blocked: true` (the old routes too).
- Old routes (`/move_joints`, `/move_cartesian`) are adapters: the arm joints move first, then each gripper, the first failure ends;
  replies gain `code` and `blocked`; new statuses `timeout`, `canceled`, `estopped`, `unsupported`; bad input stays 400.
- Success is judged from the measured state; tolerances, timeouts (2 x planned + 15 s, 12 s without progress) and speeds come from
  `robot.yaml` for every joint. A move is a constant-speed ramp (before: a smoothstep curve). A timeout or cancel stops the motion.
- Emergency stop: `POST /estop` stops and latches until `POST /estop/clear`; `POST /cancel` ends a running move.
- `GET /health` adds `ok` from the state's age, `state_age_s`, `camera_age_s`, `estopped`, `mode`, `unsupported`.
- Motion off (`MOTION=0`): the old motion routes are 404 as before, `/state` and `/capabilities` answer, commands are `unsupported`.
- Motion off also binds 127.0.0.1 now (before: `0.0.0.0`): `scene_server.py`, `run_scene.sh` (scene server and API) and
  `make run SIM=mujoco MOTION=0`. Another machine needs `API_HOST=<address>`; the verdict then says `also on the network`
  for `0.0.0.0`.
- Motion on: a non-loopback `API_HOST` is refused; a POST naming a foreign `Origin` is refused (except `/estop`).
- ROS topics and snapshots serve only the cameras `robot.yaml` declares. A physics thread that stops for 10 s is reported as lost
  state. SIGTERM stops the robot before the process ends.
- The skills' HTTP client waits 600 s for a move (before 180 s) and then sends a cancel.
- `ROBOT` names `variants/<ROBOT>.yaml`; `ffw_sg2` and `ffw_sh5` are skeletons and `make run` refuses them with a `FAILED` line.
- `make run SIM=issac` now FAILS ("live Isaac service not built yet"); the old view (also `ISSAC_ARGS=--gui`) is `make check SIM=issac`.
- The scene server writes `sim/out/manifest/<scene>.json` from the compiled model and rebuilds it when the scene, an include or
  asset, `scene_loader.py` or `assets.lock` changed; a missing one stops the start and is named.
- `profile/ffw_bg2.yaml` lost `hardware_facts.tool_frame` and `.sim_motion` (now in `robot.yaml`).
- Tests changed on purpose: motion provider and motion command tests (adapter over the core's fake driver), skill tests (rejected
  instead of clipped, `/command` wire), `/health` in the parity recordings, `run`/`check` of Isaac in the make tests, the dry-run golden.
- Known, unchanged: in `workbench_pick_place` the `ready` pose rests the hands on the bench (a straight line from there can fail),
  and a few lift moves end up to 17 mm short (reported `aborted` / `blocked`).

## run-summary branch: motion on by default, `make run` ends with a verdict (not merged)

- `make run SIM=mujoco` now has motion ON by default (owner's request); `MOTION=0` turns it off. With motion the API and the scene
  server bind 127.0.0.1; `API_HOST=<address>` (now handed into the container; only from the make line or `env.local.mk`,
  an exported shell variable is ignored) opens the API only. `run_scene.sh` and `scene_server.py` called by hand keep the old
  default (off).
- `make run` ends with `RUNNING` / `FINISHED` / `FAILED` (docs/commands.md); needs robot_body's `run-summary` branch (without it:
  as before, no verdict line).
- Fix: `make run SIM=issac` printed "started" while the view died on the EULA question. The EULA is now accepted by default
  (`OMNI_KIT_ACCEPT_EULA=NO` switches it off) and the verdict waits for `view.json` and the last step (`FINISHED`), or a live `--gui` window (`RUNNING`).
- Changed on purpose: `test_run_motion.py` (motion off was the default), golden `run_sim_dryrun.txt` (`-e MOTION=1` on the two start
  lines, the EULA line of the two `run SIM=issac` blocks), two `test_terminate_port.py` cases pass `RUN_VERDICT=0` (their fake docker
  starts nothing, which is now a `FAILED` run). New `tests/test_run_verdict.py`.

## buttons branch: default dashboard buttons (not merged)

- `aiworker_robot/configs/buttons.json`, `button_groups.json` (docs/api.md); `site.write_site` copies them into a run folder that has none.
- New `tests/test_buttons.py`.

## isaac-mjcf branch: Isaac loads the same MJCF scenes as MuJoCo (not merged)

- `sim/isaac/issac_view.py` takes `--scene NAME` (= `sim/scenes/NAME.xml`) or `--mjcf FILE` next to `--urdf`: Isaac Lab's `MjcfConverter` reads the scene
  (it resolves `<include>` of the menagerie robot itself; no flatten step needed), drives come from MuJoCo's compile of the same file, the start pose is
  `READY_POSE` of `scene_loader.py`. `view.json` gets `check` (joint and item names against the MJCF) and `drift`.
- New `sim/isaac/scene_source.py` (pure python names of an MJCF scene). `mk/issac.mk`: `make run SIM=issac` passes `--scene` (`SCENE`, default
  `shelf_to_cart_box`); `ISSAC_URDF` still wins.
- Tests: new `tests/test_isaac_mjcf.py` (names equal the MuJoCo loader's and the profile's; make dry-run). Changed on purpose: `test_isaac_files.py`
  (the "no source" message now names `--scene`, `--mjcf`, `--urdf`), golden `run_sim_dryrun.txt` (only the `issac_view.py` line of the two
  `run SIM=issac` blocks: `--scene shelf_to_cart_box`).
- Real run in `aiworker_jazzy` (2026-12-03), shelf_to_cart_box: USD made, 24 articulation dofs + `lift_joint` as world joint (25 = 19 actuated + 6 passive),
  items `pick_tote`, `pick_load`, names `ok=True`, 200 steps, largest joint drift 0.018 rad. bin_sorting: names ok, 50 steps.

## manipulation branch: motion, find, pick and place in the MuJoCo sim (not merged)

- `MOTION=1` (default off): the scene server serves joint states, tool poses and moves (`sim/scripts/motion_provider.py` over
  robot_body's kinematics and MotionManager), compensates the robot's gravity and binds 127.0.0.1; `run_scene.sh` / `make run SIM=mujoco`
  pass it through (docs/motion_sim.md). Needs robot_body's `manipulation` branch (kinematics, motion routes).
- 14 new skills registered and declared in the manifest (arm_joints ... grasp_succeed); `find` reads the simulation's ground truth.
- `pick` works from a declared stance (new pose `pick_ready`, lift at the bottom) and judges the grasp 4 s after the lift;
  `place` releases at the height the held object is seen to hang at; `init_arm` refuses while a hand holds something and
  raises a low lift first. `grasp_succeed` asks both hands by default.
- `profile/ffw_bg2.yaml`: `tool_frame`, `sim_motion` (assumed). `ready` and the scenes are unchanged.
- Changed on purpose, with the owner's approval: the three assertions that listed exactly `scene_info`, `look`.
- Review fixes: "holding" needs a close command that stopped short (the sim reports the commands in `/joint_states`;
  needs robot_body's matching `manipulation` commit), so an empty parked or still settling gripper is not holding;
  `pick` goes back above after a failed way down; a stalled move cancels all its goals.
- Measured results and limits: docs/pick_place.md. Not run in the container.

## terminate-by-port branch: `make terminate <port>` (not merged)

- `make terminate` is now robot_body's one command: `make terminate 8211` (also several ports; `PORT=8211` works too) stops whatever listens on
  that TCP port, ignores `SIM` and `ROS_DISTRO`, has no default port (none = usage line, exit 2). By the owner's decision it no longer checks that the
  process is ours. Ports: real 8210 (no launcher yet), mujoco 8211, issac 8212; scene 9011 humble / 9012 jazzy are separate listeners, so
  `make run SIM=mujoco` needs two ports to stop. `run` keeps its own restart (`terminate-mujoco`, `terminate-issac`, `run_scene.sh` refusal of a foreign
  listener); those targets do not use the `terminate` goal. `REAL_TERMINATE` is unused.
- Port-busy guard: `run SIM=mujoco|issac` asks robot_body's `owner kill --ask` on the host about `SCENE_PORT`/`PORT` before the container starts a
  server (tty: asked; no tty: refuse with the block + hint; `YES=1`: stop and go on). The repo's own previous run is still restarted silently;
  `run_scene.sh`'s refusal stays. Golden `run_sim_dryrun.txt`: the guard line in the 4 run blocks (robot_body path normalised to `<ROBOT_BODY>`).
- `mk/common.mk`: the default `PORT` is not defined for a pure `make terminate` (it would have been 8210/8211, the robot's own port).
- Tests: new `tests/test_terminate_port.py` (no port -> exit 2; one, several ports, the alias, SIM/ROS_DISTRO ignored, a harmless listener stopped and a
  bystander untouched; `run` restart not a port kill). Changed on purpose: `test_run_split.py` and `test_makefile.py` (no real-robot refusal for
  terminate), `test_sim_ctl_shared.py` + golden `sim_ctl_dryrun.txt` (the two `terminate` blocks are now `terminate-mujoco`, same text), golden
  `run_sim_dryrun.txt` (only the two `stop:` hints of `run SIM=issac`: `make terminate-issac`: the view has no port).

## aiworker-issac-auto branch: `make run SIM=issac` installs what is missing (not merged)

- `make run SIM=issac` = `ensure-issac` first (new `aiworker_container.sh ensure-issac`): container `aiworker_<distro>` (made if missing),
  `aiworker_venv`, then `issac_venv`, installed only when it is missing or `import isaaclab` fails there (idempotent); one notice at the
  start of the install (about 29 GB, long, network + GPU driver, `AUTO_INSTALL=0` skips). `AUTO_INSTALL=0` keeps the old check-only run.
- The Isaac pins are DATA in `sim/docker/ros/jazzy.env` (`ISSAC_PYTHON`, `ISSAC_TORCH_SPEC`, `ISSAC_TORCH_INDEX`, `ISSAC_SPEC`, `ISSAC_LAB_SPEC`) with
  their source (verified on kcare 2026-12-02, NOT yet verified for aiworker); the command line / environment wins. `mk/issac.mk` reads them as
  `ISSAC_SPEC ?= $(ROSENV_ISSAC_SPEC)` etc.; `install_pkgs.sh issac` (now torch, then Isaac Sim, then Isaac Lab) and `setup_issac.sh` read the file
  when the variable is unset, so `make install SIM=issac` needs no spec on jazzy. humble has no default: it is still refused without `ISSAC_SPEC`.
- Tests: new `tests/test_issac_auto.py`. Changed on purpose: `test_isaac_files.py` (the old refusal test runs with `AUTO_INSTALL=0`, a new one covers the
  default), `test_container.py` (the "no spec" case uses humble). Golden `run_sim_dryrun.txt`: only the two `run SIM=issac` blocks (the `issac-spec`
  lines and the `aiworker_container.sh ensure-issac` + `[ensure-issac] ready` lines before the terminate line; the run-issac spec line; jazzy: the pins).
- Not run for real: the containers were not touched (dry runs and a fake docker only).

## aiworker-container branch: one container family `aiworker_<distro>`, venvs inside it (not merged)

- ONE image `aiworker:<distro>` (`sim/docker/Dockerfile`, from the old `Dockerfile.base` + the EGL/venv libs in `ros/common.apt`; NO mujoco,
  trimesh or coacd in the image: `Dockerfile.sim` is gone), container `aiworker_<distro>`, compose `sim/docker-compose.yml` + optional
  `sim/docker-compose.gpu.yml` (added only with the nvidia runtime or `AIWORKER_GPU=1`). Replaces `aiworker-base`, `aiworker-sim`,
  `aiworker_sim_<distro>` and `docker-compose.local.yml`.
- Venvs INSIDE the container at `/venv` (`VENV_ROOT`), no bind mount: `aiworker_venv` (was `/sim/.aiworker_venv`), `mujoco_venv`, `issac_venv`
  (was `/sim/.issac_venv`). Pip lists come only from `sim/scripts/install_pkgs.sh` (copied unchanged from the aiworker-install-current branch).
- `make install` = container (made if missing), then `aiworker_venv`; `make install SIM=mujoco|issac` = container first, then that venv
  (+ `aiworker_venv` when absent). `USE_CURRENT`/`PYTHON` still install into the current python without any container. `make run SIM=mujoco`:
  scene server with `mujoco_venv`, API with `aiworker_venv`. `make run` without SIM still refuses (port 8210). `build-mujoco` / `build-issac`
  stay as aliases of the install; `setup-api` and `data-dir` are gone (the script makes the data folder).
- New: `mk/container.mk`, `sim/scripts/aiworker_container.sh`, `sim/scripts/setup_mujoco.sh`, `docs/containers.md`; tests `tests/test_container.py`
  (fake docker). Goldens changed on purpose: `run_sim_dryrun.txt` (the mujoco blocks: names, and the image/container/venv steps become one
  `aiworker_container.sh ensure-mujoco` line; the issac blocks: container name and `/venv/issac_venv`), `sim_ctl_dryrun.txt` (the six blocks: container name only).
  `tests/test_install_env.py::test_default_...` now expects the container call instead of `.venv`.

## aiworker-install-current branch: sim installs into the current python (not merged)

- `make install SIM=mujoco|issac USE_CURRENT=1 [FORCE=1]` (also `PYTHON=<path>`) installs the robot packages plus that sim's packages
  into the python active now: no container, image, venv or docker command. Without SIM: the robot packages only. Same refusals as
  before (conda base / system python without FORCE=1, missing interpreter); an unknown SIM is refused.
- New `sim/scripts/install_pkgs.sh <robot|mujoco|issac> <python>`: the one list of pip packages per kind (robot = what `setup_api.sh`
  installs, mujoco = what `Dockerfile.sim` installs with the pins of `sim/docker/ros/<ROS_DISTRO>.env`, issac = `ISSAC_SPEC` only).
  The code folders are linked with `aiworker_code.pth` (no `pip install -e`). `DRY_RUN=1` prints the pip lines.
  Tests: `tests/test_install_current_sim.py`.

## install-env branch: `make install` into the current python (not merged)

- `make install USE_CURRENT=1` and `PYTHON=<path>` install into an existing python instead of making `.venv`, as in kcare_robot;
  `FORCE=1` is needed for the conda base env and the system python. Default (nothing set) is unchanged: own `.venv`.
  Tests: `tests/test_install_env.py`.

## aiworker-ports branch: new port scheme (slot 1; not merged)

- The API port follows robot_body's registry (`python -m robot_body.ports show --profile profile/ffw_bg2.yaml`): the real robot 8210
  (every distro; no launcher yet, `make run` without SIM still refuses, now naming 8210), the sim by MODE: `SIM=mujoco` 8211,
  `SIM=issac` 8212 (symbolic 8213 reserved, unused). Humble and jazzy of one mode share the port. Old values 8011 / 8012 are gone.
  Scene ports 9011 / 9012, proof ports 8111 / 8112 and ROS domains are unchanged.
- `mk/common.mk`: `PORT` is read from robot_body (needs `ROBOT_BODY_DIR`; a failure to read it stops loudly); `PORT=` on the command line wins.
  `RUN_PORT` is removed from `sim/docker/ros/<distro>.env` (one source). `SCENE_ENV` is now evaluated late so it sees the final SIM.
- `run_scene.sh` no longer defaults PORT (it refuses without it); `aiworker_robot.serve` default `--port` 8211.
  `SIM=issac` passes `-e PORT=8212` to `issac_view.py` (reserved; Isaac has no API server yet).
- Goldens `tests/data/run_sim_dryrun.txt` (blocks humble/jazzy mujoco: PORT 8011/8012 -> 8211; both issac blocks: new `-e PORT=8212`)
  and `sim_ctl_dryrun.txt` (the six terminate/status/logs blocks: PORT -> 8211) changed on purpose, nothing else.

## cam-overview branch: live ROS 2 camera streams (not merged)

- The scene server publishes `head_cam`, `wrist_l_cam`, `wrist_r_cam`, `overview` as `sensor_msgs/Image` (rgb8, 640x480) on
  `/aiworker/<camera>/image_raw` at 10 Hz (`AIWORKER_CAMERA_HZ`); topic names and rate are data in
  `aiworker_robot/configs/camera_topics.yaml` (source: assumed). OFF-safe: without rclpy it serves HTTP only and logs one line.
- `site.camera_connections()` declares `ros_topic` camera connections (kcare shape, decode `robot_agent.connect.ros.codecs:decode_imgmsg`);
  `kind='http'` keeps the old on-demand shape. `python -m aiworker_robot.serve --camera-kind auto|ros_topic|http`: auto = ros_topic
  when rclpy imports, else http.
- `run_scene.sh` sources the ROS release for both servers and sets `ROS_DOMAIN_ID` / `RMW_IMPLEMENTATION` from `sim/docker/ros/<distro>.env`.
- `scene_loader.CachedRenderer`: one long-lived renderer for the ROS thread (a new renderer costs ~200 ms, a frame ~1 ms; measured in
  the humble container). With a renderer per frame the topics ran at 1.5 Hz and the physics at 0.115x real time.
- Real run (container aiworker_sim_humble, domain 51, scene 9211, API 8211): reliable subscriber 10.0 Hz on all four topics (10 s);
  physics 0.92x real time (0.97x without the publisher); `/connects` four `ros_topic`, `is_camera`, `connected`; `/ws/camera/<id>`
  10.2 fps per camera over 5 s with no capture request. `ros2 topic hz` (best-effort subscriber) showed only 1-3 Hz: frames of
  921 KB are dropped as a whole on the best-effort path.
