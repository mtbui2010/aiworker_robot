# MAP: SG2 on one profile, one service, two backends (sim MuJoCo, real ROS)

## Goal and how it is checked
- ONE RobotProfile per robot (robot_body format) read by sim and real; `make new-robot` writes one too.
- ONE motion service (`aiworker_robot/real/`, HTTP, Arm, step clip, limits): `--link mujoco` (new MujocoLink) or `--link ros2`.
  Buttons and skills behave the same on both; only the link differs.
- SG2 is the default robot of this repo; `ROBOT=ffw_bg2` still works.
- Dashboard connections: the same data file for both sites, same topics and decoders, only the backend differs. Locations: real `sg2_yujin`,
  sim `sg2_sim`. Config has a common part and a site part (like robot_agent).
- Every SG2 button and skill (motion, grip, init, pick_ready, find, pick, place) runs green on the SG2 sim BEFORE anything goes to the real robot.
- Check: the suites of robot_body, aiworker_robot, kcare_robot, mir_robot (baselines below) + a per-button table on sim + screenshots.

## Cover table (9 items)
| # | Item | State |
|---|---|---|
| 1 | Scope | answered: robot_body (profile schema, new-robot template), aiworker_robot (profile, service, sim, connections, buttons). kcare_robot and mir_robot only checked, not edited |
| 2 | Variants | answered: SG2 default, BG2 selectable; sim = MuJoCo, base welded; Isaac out of scope; real untouched in this round |
| 3 | User input | default: buttons and skills as today plus restored init, pick_ready, grip, ready; Vietnamese/English dashboard unchanged |
| 4 | Behaviour | default: unsupported is said (R5); go-to moves run as several clipped steps (a partial move is "in progress", not an error); over limit is rejected |
| 5 | Data and config | answered: one profile file per robot; one `site_connections.yaml` (backend field); common + site layers; sim publishes the real topic names |
| 6 | Reference | robot_agent config layers (common/locations), robot_body RobotProfile, the real service (RosLink, FakeLink, Ros2Link) |
| 7 | Done is | all buttons and skills of the SG2 green on sim, both env suites at baseline or better, 4 repos green, per-button table, 3 real dashboard screenshots |
| 8 | Resources | answered: containers aiworker_humble/jazzy (install allowed, restart aiworker_jazzy allowed), GPU render allowed, small downloads allowed |
| 9 | Permissions | answered: edit old tests (listed in the report), robot_body merges itself when the 4 repos are green, aiworker_robot merge asks, no push, NO real robot |

## Decisions (2026-12-08)
- One service, two links. Old tests may be edited and are listed. SG2 default. Same connection content, different location names.
- Scene skills (find, pick, place) in sim: the service gets scene routes backed by the sim world; on the real backend they say `unsupported` (no camera or scene there yet).
- Gripper angles from the URDF finger limits, poses (`ready`, `pick_ready`) found by kinematics on the SG2 model, all `assumed` with "not measured on the robot".
  `allow_assumed_limits` stays false on real until the owner sets it or measures.
- Added 2026-12-08 (depth, base, SLAM): depth only from the wrist RealSense (ZED has no depth topic); rgb AND depth go to the dashboard as compressed images;
  the base is driven through the same service (`cmd_vel`) with Arm, cap 0.1 m/s and 0.2 rad/s, a 0.3 s command watchdog and a stop when the lidar sees < 0.4 m;
  sim base = a kinematic body moved by integrating cmd_vel (no wheel physics), with a fake lidar and odom from the scene; SLAM: research + a slam_toolbox try in the SG2 sim only (not on the real robot).
- robot_body changes are ADDITIVE (no key rejection, no breaking change for kcare/mir).

## Facts from the survey
- Profile today: three dialects. robot_body RobotProfile holds joints, poses, cameras, contract, ports, capabilities. aiworker adds `hardware_facts`
  and `kinematics.tool_link` (profile/ffw_sg2.yaml:508, :694), which robot_body silently drops; `aiworker_robot/profile.py` reads the same file a second time.
  `make new-robot` writes no profile. Pinning tests: aiworker tests/test_declaration.py:37,46,68,109; tests/test_sg2_profile.py:61-197; tests/test_real_run.py;
  robot_body tests/newrobot/test_new_robot.py:169; kcare tests/test_declaration.py:61-118 (do not break).
- Link: `RosLink` (real/link.py) = open, close, now, connected, sample, send_trajectory(controller, joints, points)->Goal, cancel_all. FakeLink and Ros2Link implement it.
  The sim does NOT use it today (it uses robot_body's RobotAPI + MotionProvider, scene_server.py, mujoco_driver.py).
- SG2 MJCF loads in mujoco 3.17 (nq 38, nu 25): 6 wheel joints, lift, head x2, arms 7+7, 4 fingers per gripper with mimic, position servos, NO cameras (scene_loader adds them).
- Sim ROS (job AB, BG2): the real-like compressed topics of profile/ffw_bg2.yaml, not the old Image on /aiworker/<cam>/image_raw (removed). SG2 sim: job C2. Real: CompressedImage on /zed/..., /camera_left/..., /camera_right/... and /joint_states, /odom, /scan.
- Buttons: 41 sim, 36 real (6 removed on the real set: init, pick ready, 4 grip).
- Baselines on aiworker main 04e0b0d: sym 1216 tests / 15 PIL errors; sim 1215 tests / 6 errors; 0 failures.

## Jobs
| id | kind | blocked by | what |
|---|---|---|---|
| P1 | code (robot_body) | - | RobotProfile: optional `tool` (kinematics) and `hardware_facts` fields, additive; new-robot template writes `profile/<name>.yaml`; docs, CHANGELOG, tests |
| P2 | code (aiworker) | P1 | move SG2 and BG2 hardware_facts and tool into the new fields; one reader; one file per robot; drop the duplicated variant data; list edited old tests |
| S1 | code (aiworker) | - | MujocoLink (RosLink on MuJoCo), SG2 scene (cameras added, base welded, ready pose), `--link mujoco`, scene routes (scene, rgbd, camera) on the service for sim, `unsupported` on real |
| C1 | code (aiworker) | - | `configs/site_connections.yaml` (backend field) + writer, common/site layers, tests that the sim and real sites are equal except names and backend |
| C2 | code (aiworker) | S1, C1 | sim publishes the real topic names: CompressedImage cameras, /joint_states, /odom, /scan, in the container |
| B1 | code (aiworker) | S1, P2 | go-to as several clipped steps; poses and finger angles from URDF/kinematics; restore init, pick_ready, grip, ready buttons; per-button table on the SG2 sim |
| B2 | code (aiworker) | B1 | find/pick/place on the SG2 sim scene; scene buttons for SG2 |
| R1 | research | - | how the SG2 maps: ROBOTIS docs and packages, slam_toolbox / Nav2 / rtabmap options, topics and frames needed (/scan, /odom, /tf), how it joins the dashboard map tab; report only |
| BA1 | code (aiworker) | S1 | base through the service: `/base/cmd_vel` route, Arm, caps, watchdog, lidar stop; BaseLink in sim (kinematic body, fake lidar from the scene, odom) and Ros2Link (/cmd_vel, /odom, /scan; real untouched until the owner runs it) |
| DE1 | code (aiworker) | S1, C1 | compressed rgb + depth connections for the wrist cameras (and head rgb) in site_connections.yaml; sim publishes the same topic names; service /rgbd route on the wrist cameras for find/pick/place |
| SL1 | code (aiworker) | BA1, DE1, C2, R1 | slam_toolbox (ROBOTIS mapper_params_online_sync.yaml, use_sim_time false) in the SG2 sim: fake lidar by mj_multiRay from lidar_l_link/lidar_r_link published as ONE /scan in base_link (real merged format), odom + tf from cmd_vel with small noise, map saved with map_saver_cli, `/map` OccupancyGrid connection in sg2_sim, dashboard Map tab shows it after Update map; closed-loop map test; docs/slam_navigation.md stays the real-robot checklist |
| NV1 | code (aiworker) | SL1 | Nav2 + AMCL in the SG2 sim on the saved map (ROBOTIS navigation_mppi.yaml, omni), a goal pose drives the kinematic base through the SAME base service (the one-writer rule for cmd_vel: the service forwards Nav2's output as its only writer; the Arm, caps 0.1 m/s / 0.2 rad/s, watchdog and lidar stop still apply); a dashboard action to send a goal from the Map tab if robot_agent already has one (else document); test: reach a goal, stop at an obstacle; NOT on the real robot |
| C2 | code (aiworker) | S1, C1 | the SG2 sim publishes the real topic names in the container (compressed cameras, /joint_states, /odom, /scan, /estop/state) and takes the controller joint_trajectory topics into MujocoLink (a small ROS bridge for the sim) |
| TS1 | check + code | C2, T1, T2, U1 | the whole teleop chain on the SG2 sim: fake leader (robot_teleop.fake_leader), pedal/voice/ui triggers, leader_follow node, robot_agent routes, robotapp card; stop paths proven (release, heartbeat loss, stop word, Stop button, limit hit) |
| D1 | code | P2, B1 | SG2 default, docs, README, make targets, CHANGELOG |
| V1 | check | all | suites of 4 repos, `verifier`, `reviewer`, screenshots, report, merge question |

## Not in scope
Real robot (192.168.6.2), Isaac, the swerve base, RustDesk, leader teleop, push.

## Results and what is not checked
(filled by each job when it finishes)

| job | commit (branch merged into sg2-sim) | result in one line |
|---|---|---|
| P1 | robot_body 046b8b2 (branch profile-ext) | RobotProfile has the optional `tool` and `hardware_facts` fields, additive; new-robot writes a profile |
| P2 | 809ee3d (sg2-p2) | one profile file per robot, read by robot_body's reader; SG2 finger angles 0.0 / 1.1 rad and poses `pick_ready`, `work_ready` found by kinematics, all `assumed` |
| S1 | e391973 (sg2-s1) | the real service runs on MuJoCo: `MujocoLink`, `--link mujoco`, SG2 scene in `sim/scenes/sg2/`, scene routes (501 on the robot link) |
| C1 | 7892873 (sg2-c1) | `configs/site_connections.yaml`: one data file, real `sg2_yujin` and sim `sg2_sim` equal except names, backend and `overview` |
| DE1 | f915e4f (sg2-de1) | wrist depth tiles as compressed 16-bit PNG with their own decoder; `/rgbd` of the wrist cameras tested on the sim, 501 on the real link |
| BA1 | 14a830f (sg2-ba1) | base through the service: `/base/move`, `/base/stop`, `/base/state`, `/scan`; caps 0.1 m/s and 0.2 rad/s, 0.3 s watchdog, lidar stop 0.4 m; kinematic sim base; `Ros2Link` base half written, not run |
| C2 | 2734af3 (sg2-c2) | the SG2 sim publishes the robot's ROS topics (compressed cameras, depth, `/joint_states`, `/odom`, `/scan`, `/estop/state`) in its own domain 41, and takes the controller trajectories |
| B1 | 1796360 (sg2-b1) | every SG2 button and motion skill on the SG2 sim (43 of 43 green, `docs/sg2_buttons.md`); a far target in several clipped steps; lift friction defect fixed |
| AB | 2f657e9 (sg2-ab) | the BG2 sim publishes the real-like ROS topics through robot_body's simros; the old `/aiworker/<cam>/image_raw` is removed |
| SL1 | cc38e52 (sg2-sl1) | slam_toolbox in the SG2 sim: closed-loop map within 6 cm (max), `/map` in the Map tab; `docs/slam_navigation.md` |
| NV1 | 3e491cc (sg2-nv1) | Nav2 + AMCL on the saved map, the base service stays the one writer; 4 goals reached (error 0.03 to 0.10 m), Stop within 0.24 s; no detour around the box |
| B2 | f10417c (sg2-b2) | find / pick / place on the SG2 sim (find within 3 cm, pick lifts more than 5 cm, place within 4 cm); torso 25.4 mm offset fixed; the 0.6 kg block is not lifted |
| D1 | sg2-d1 (this change) | SG2 is the default robot (`default_variant`, `ROBOT`, `AIWORKER_PROFILE`, `run_scene.sh`), the SG2 declaration is `supported`, BG2 selectable with `ROBOT=ffw_bg2`; docs and help text |
| TS1, V1 | later | teleop chain on the SG2 sim; verification of the 4 repos |

Ports and domains (SG2 and BG2 share slot 1, so they never run together): real API 21020 and service 22020, sim API 21021 (issac 21022), scene 22021 mujoco / 22022 issac, two ROS domains: container/scene = the reader `python -m robot_body.ports show --slot S --distro D` (51 humble / 52 jazzy at slot 1; formula 31 + 20 s + d), sim ROS nodes = 40 + slot (41), isolated loopback; kcare_robot 40, mir_robot 42. How to start each one: `docs/commands.md` "The two robots".

NOT verified (from the CHANGELOG and `docs/real_robot.md` "What is NOT verified"):
- Anything on the real robot, and `Ros2Link` against a real rclpy (action names, QoS, `/cmd_vel` Twist or TwistStamped, the real `/scan`, the 0.3 s watchdog and the lidar stop on hardware).
- Every SG2 finger angle, pose, speed cap and the base limits are `assumed` ("not measured on the robot"); `allow_assumed_limits` stays false on the real link.
- The real `/rgbd` (501), the real Map tab (still the sim's picture), and that the dashboard connections come up green on the robot.
- The BG2 sim's topic names are the SG2's (not measured on a BG2); the SG2 and BG2 sim ROS side was run in the containers only (the SG2's in `aiworker_jazzy`), not in `aiworker_humble` for the SG2.
- B2: the 0.6 kg block is not lifted in the sim and the block at its spawn place (x 0.82 m) is out of the left arm's reach. NV1: no detour around the box (north corridor makes no progress); the lidar stop did not act in the box run (Nav2's costmap stopped the base at 0.66 m first). SL1: one run only.
- `/joint_states` falls to 69-82 Hz while all picture topics are read (robot_body's single-thread executor).
- D1: `make run SIM=mujoco` with the SG2 default was checked as dry runs and tests only, not started (no restart allowed); `make check SIM=mujoco` is still the BG2 smoke test.
