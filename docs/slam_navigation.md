# SLAM, mapping and navigation of the FFW-SG2 (research 2026-12-08, kept for the day we do it on the REAL robot)

Status: the sim part is built in this repo (jobs SL1 SLAM + map, NV1 navigation, see docs/MAP.md). The REAL robot part is NOT done:
nothing here was run on the robot. Do the checklist below, in this order, when the owner has the robot up and a person stands next to the red button.

## Done in the sim (job SL1, 2026-12-08): slam_toolbox maps the SG2 sim room, the map shows in the Map tab

Sim only. Nothing here touches the real robot (192.168.6.2, ROS domain 30, ports 21020/22020): the script refuses any environment that is not the
sim's own domain 41 on loopback with no Zenoh (`aiworker_robot/slam_env.py`, robot_body's `assert_isolated`), and the drive client refuses the real ports.

| Piece | Where |
|---|---|
| The room: 5 m x 4 m, four walls and three boxes (a plain rectangle would let the scan matcher slide; the workbench scene has no wall) | `sim/scenes/sg2/mapping_room.xml` |
| ROBOTIS's `mapper_params_online_sync.yaml`, unchanged below a header (sync mode, `use_sim_time` NOT in it) | `sim/config/slam/mapper_params_online_sync.yaml` |
| `run_slam.sh start\|stop\|status\|save NAME\|check NAME`: isolated env, the package and topic checks, `ros2 launch slam_toolbox online_sync_launch.py ... use_sim_time:=false`, the one-writer check | `sim/scripts/run_slam.sh` |
| The drive: one lap of a loop around the centre block as `POST /base/move` moves (0.1 m/s, 0.2 rad/s, 38 moves, 143 s, 9.6 m) | `aiworker_robot/slam_drive.py` |
| The map check: the saved `.yaml`/`.pgm` against the scene's true boxes (precision, coverage, error in m) | `aiworker_robot/slam_map.py` |
| A drift for SLAM to correct: `ODOM_BIAS="0.03 0.04"` (`--odom-bias`) scales every odometry step (distances +3 %, turns +4 %). BA1's `--odom-noise` is white noise and averages out over thousands of ticks (with 1 % noise the odometry came back to the start within about 1 mm: the first try proved nothing) | `mujoco_base.py`, `run_scene.sh` |
| `/map` connection `map` (`nav_msgs/msg/OccupancyGrid`) in the `sg2_sim` site only, decoder `map_codecs.decode_occupancy_grid` | `aiworker_robot/configs/site_connections.yaml` |
| The saved map of the run below | `sim/maps/mapping_room.yaml`, `.pgm` |

**Commands** (the checkout is `/workdir/aiworker_robot` in the container `aiworker_jazzy`; run them from the host with `docker exec -w /workdir/aiworker_robot ...`).
`docker exec -w` matters: `python -m aiworker_robot` reads the current folder first. Ports 8239/9039 were free here; never 21020/22020.
```
# 1  the sim with ROS on (the SG2 service on 9039, the robot_agent API on 8239), the room, a drifting odometry
docker exec -w /workdir/aiworker_robot -e SCENE=mapping_room -e ROBOT=ffw_sg2 -e PORT=8239 -e SCENE_PORT=9039 -e ROS_DISTRO=jazzy \
   -e ODOM_BIAS="0.03 0.04" -e ODOM_NOISE=0.01 aiworker_jazzy bash sim/scripts/run_scene.sh start
# 2  slam_toolbox (sync, ROBOTIS values) on domain 41
docker exec -w /workdir/aiworker_robot -e ROS_DISTRO=jazzy aiworker_jazzy bash sim/scripts/run_slam.sh start
# 3  drive the loop through the base service (arms, 38 moves, stops, disarms): 143 s
python -m aiworker_robot.slam_drive --url http://127.0.0.1:9039
# 4  while SLAM runs: save, check against the true walls, (dashboard) snapshot
docker exec -w /workdir/aiworker_robot -e ROS_DISTRO=jazzy aiworker_jazzy bash sim/scripts/run_slam.sh save mapping_room
docker exec -w /workdir/aiworker_robot -e ROS_DISTRO=jazzy aiworker_jazzy bash sim/scripts/run_slam.sh check mapping_room
curl -X POST http://127.0.0.1:8239/map/snapshot -H 'Content-Type: application/json' -d '{"connection":"map","timeout":15}'
# 5  stop
docker exec -w /workdir/aiworker_robot -e ROS_DISTRO=jazzy aiworker_jazzy bash sim/scripts/run_slam.sh stop
docker exec -w /workdir/aiworker_robot -e SCENE=mapping_room -e ROBOT=ffw_sg2 -e PORT=8239 -e SCENE_PORT=9039 -e ROS_DISTRO=jazzy aiworker_jazzy bash sim/scripts/run_scene.sh stop
```
The container needs `ros-jazzy-slam-toolbox` and `ros-jazzy-nav2-map-server`. Measured with `apt-get install -s` and installed on 2026-12-08: 291 new packages,
178 MB download, about 1.6 GB installed (libboost-all-dev, ceres, rviz_common, Qt5 dev and GraphicsMagick come as dependencies; the disk of the container went from 213 G to 214 G used).
They are in `sim/docker/ros/jazzy.apt` (and `humble.apt`, not run there). `map_saver_cli` writes into the container (`sim/out/maps`, the checkout is read-only there);
copy the pair to `sim/maps/` from the host.

**What flows** (container, domain 41, with SLAM running): `/scan` 30.0 Hz, frame `base_link`, 960 rays, angle -pi..pi, range 0.05-20 m; `/odom` 77 Hz;
`/tf` odom -> base_link; `/map` every 5 s. Stamps come from the wall clock. The scan is already in `base_link`, so there is no tf to the lidar frames and none is published.
`run_slam.sh status` says `one writer: /slam_toolbox publishes no cmd_vel`: nothing writes `/cmd_vel` at all; the base service is the only thing that moves the base.

**Measured** (one run, odometry +3 % / +4 % and 1 % noise, one lap): the odometry ended 0.30 m and 14 degrees away from where the base really stood (the loop returns to the
start); slam_toolbox's `map -> odom` correction at the end was 0.31 m and 11 degrees. The saved map (746 x 408 cells of 0.05 m; the room is 101 x 82 of them, the rest is
unknown padding) against the scene's true boxes, tolerance 0.10 m:
`precision 1.000  coverage 0.998  error median 0.041 m  p95 0.062 m  max 0.062 m  (538 occupied cells, 456 surface points)`. An earlier run with exact odometry gave
max 0.059 m. Precision = share of occupied cells within the tolerance of a true surface, coverage = share of the surface the robot could see from its path that has an occupied
cell within the tolerance. A map shifted by 0.2 m scores 0.485 / 0.535 and fails.

**Dashboard.** robot_agent already has the map connection kind: a ROS-topic connection whose `data_interface` is `nav_msgs/msg/OccupancyGrid` is what the Map tab's "Update map"
lists, and `POST /map/snapshot {connection: "map"}` writes `map/map.png`, `map/occupancy.png` and the `MAP` group. Nothing new is needed in robot_agent: only the entry above and a
decoder that returns `{'grid', 'info'}` (the shape of the kcare robot's). Proven: the API of the sim answered `{"ok": true, ... "cells": {"known": 7743, "occupied": 538}}` (the
same 538 occupied cells as the file), and in the dashboard (robotapp, headless Chrome, the API on 8239 registered as the robot) the Map tab lists `map`, "Update map" reports
`saved 6.75x5.75 m · keep area applied` and the picture is the room with its origin on the robot's start. Two things to know: the picture is the whole 37 m x 20 m grid unless a keep area
is set (`"keep": [[-2.2,-2.6],[3.9,-2.6],[3.9,2.6],[-2.2,2.6]]` in the snapshot, or the Map tab's "Keep area"), and the `MAP.surfaces` (the workbench) are those of the workbench scene,
not of the room. QoS: robot_agent subscribes reliable + volatile; slam_toolbox republishes `/map` every 5 s, so a snapshot works while SLAM runs (after it stops nobody republishes).

**What differs from the real robot.** The real lidars are two LakiBeams (270 degrees each, blind sectors, noise) merged by `dual_laser_merger`; the sim casts 960 perfect rays in 360 degrees
(BA1) straight into `base_link`. The real odometry is the swerve controller's wheel odometry (`enable_odom_tf`), the sim's is the kinematic base's pose with the bias above. The real robot has
`robot_state_publisher` tf for the lidar frames and its own clocks (Zenoh, domain 30); the sim has none of that (domain 41, fastrtps, loopback, wall clock). The base moves at the sim service's caps
(0.1 m/s, 0.2 rad/s), the real one will go through the same service. ROBOTIS's own launch (`ffw_navigation online_sync_launch.py`) was not used (not installed here): the stock `slam_toolbox` launch
file with ROBOTIS's yaml was.

**Not verified.** Any of this on the real robot. `aiworker_humble` (slam_toolbox 2.6.10 was not installed or run there). A second or third run (the numbers above are one run per odometry setting);
a longer or larger map; the real lidars' blind sectors and noise; loop closure as a distinct event (the log was not read for it: the map is closed and within 6 cm, but the cause was not isolated);
`make run SIM=mujoco ROBOT=ffw_sg2 SCENE=mapping_room` (the run above used `run_scene.sh` through `docker exec`, ports 8239/9039); the Map tab picture was seen by one headless Chrome on the owner's dashboard at :3007.

## Navigation in the sim (job NV1, 2026-12-08): Nav2 + AMCL on the saved map, the base service stays the one writer

Sim only, like the section above: `run_nav.sh` and the bridge refuse any environment that is not the sim's own domain 41 on loopback with no Zenoh, the bridge and the goal sender
refuse the real robot's service ports (21020, 22020) and any other host. Nothing was run on the robot, and Nav2 is not started on it (checklist 6 below stays as it was).

| Piece | Where |
|---|---|
| Nav2 nodes with ROBOTIS's `navigation_mppi.yaml` (omni MPPI, AMCL OmniMotionModel, SmacPlannerHybrid, costmaps on `/scan`); the changes are listed in its header | `sim/config/nav/navigation_mppi.yaml` |
| The launch file: map_server + AMCL, planner, MPPI controller, smoother, behaviors, bt_navigator; `use_sim_time` false; the controller and the behaviors write `nav_cmd_vel`, NOT `cmd_vel` | `sim/config/nav/navigation_launch.py` |
| `run_nav.sh start\|stop\|status\|goal X Y YAW\|check reach\|stop\|obstacle X Y YAW`: isolated env, package and topic checks, the one-writer check, the launch file, the bridge | `sim/scripts/run_nav.sh` |
| The bridge: listens to `/nav_cmd_vel` and sends each Twist as short `POST /base/move` steps; clips to the service's caps and reports every cut; refuses when disarmed; halts on Stop, disarm, e-stop, a cancelled move or a busy base, and then cancels Nav2's goals | `aiworker_robot/nav/cmd_bridge.py` |
| The goal sender: `python -m aiworker_robot.nav.goal X Y YAW [--degrees]` (NavigateToPose, rclpy): one JSON line with Nav2's status, the pose in the map frame, the error, `reached` within 0.15 m and 0.2 rad | `aiworker_robot/nav/goal.py` |
| The measured runs: reach, Stop or disarm in the middle (the base is read every 0.1 s in a Stop run, 0.5 s otherwise, `--sample-every` overrides), an obstacle (arms the service for the run, disarms at the end) | `aiworker_robot/nav/nav_check.py` |
| The Map tab's goal skill `navigate_to(x, y, rz)` (runs the goal sender as a child, Stop interrupts it); sim only, in no manifest | `aiworker_robot/skills/navigate.py`, `configs/nav_pack.py` |
| The room with one extra box on the way (the saved map does not know it): `obstacle_box` at (1.4, -1.1), 0.3 m | `sim/scenes/sg2/mapping_room_box.xml` |

**One writer, as built.** Nobody publishes `/cmd_vel` (`run_nav.sh status` reads `ros2 topic info /cmd_vel`: 0 publishers, and the topics of every Nav2 node). Nav2 publishes `/nav_cmd_vel`; the bridge is its only
listener and the base service's `POST /base/move` is the only thing that moves the base. So the service's rules hold for Nav2 too: it needs Arm (the bridge never arms: you do, `POST /arm`), the caps 0.1 m/s and 0.2 rad/s,
the 0.3 s command watchdog (a step is 0.25 s long; a Twist older than 0.5 s is no command, so a goal that ends, is cancelled or whose Nav2 dies leaves the base standing within one step), the lidar stop at 0.4 m, and Stop,
disarm and the e-stop. After a halt the bridge sends nothing until Nav2 has been quiet for 1 s (its goal was cancelled) and the service is armed.

**Commands** (the checkout is `/workdir/aiworker_robot` in the container `aiworker_jazzy`; from the host with `docker exec -w /workdir/aiworker_robot ...`; ports 8241/9041 were free here, never 21020/22020; the saved map must exist: `sim/maps/mapping_room.yaml`).
```
# 1  the sim with ROS on: the room, the service on 9041 (add -e PORT=8241 -e API=1 for the dashboard's API on 8241)
docker exec -w /workdir/aiworker_robot -e SCENE=mapping_room -e ROBOT=ffw_sg2 -e PORT=9041 -e SCENE_PORT=9041 -e API=0 -e ROS_DISTRO=jazzy aiworker_jazzy bash sim/scripts/run_scene.sh start
# 2  Nav2 + AMCL on the saved map (start pose 0 0 0 = where the robot starts; INITIAL_POSE="x y yaw" to change it) and the bridge, 25 s
docker exec -w /workdir/aiworker_robot -e SCENE_PORT=9041 -e ROS_DISTRO=jazzy aiworker_jazzy bash sim/scripts/run_nav.sh start
docker exec -w /workdir/aiworker_robot -e SCENE_PORT=9041 -e ROS_DISTRO=jazzy aiworker_jazzy bash sim/scripts/run_nav.sh status
# 3  arm (the operator's act), send a goal, disarm
curl -X POST http://127.0.0.1:9041/arm -H 'Content-Type: application/json' -d '{}'
docker exec -w /workdir/aiworker_robot -e SCENE_PORT=9041 -e ROS_DISTRO=jazzy aiworker_jazzy bash sim/scripts/run_nav.sh goal 2.6 -1.1 0
curl -X POST http://127.0.0.1:9041/disarm -H 'Content-Type: application/json' -d '{}'
# 3b the measured runs (they arm and disarm by themselves): reach, Stop / disarm after 20 s, the box (start the sim with SCENE=mapping_room_box)
... run_nav.sh check reach 2.6 -1.1 0
... run_nav.sh check stop 2.6 -1.1 0 --after 20 --how disarm        # or --how stop
... run_nav.sh check obstacle 2.6 -1.1 0
# 4  stop (the bridge first, then Nav2, then the sim)
... run_nav.sh stop
... run_scene.sh stop
```
If you restart the sim, restart Nav2 too: AMCL's start pose is where the robot starts, and a robot that stands elsewhere would be localised wrongly. Between runs of one sim the robot stays where it is: give the next
run a goal from there (a goal needs a path in the INFLATED map: the robot radius is 0.44 m and the inflation 0.65 m, so `(0.6, 0)` is refused with error 201 although the floor is free).

**Install** (measured with `apt-get install -s` / `--print-uris` and installed on 2026-12-08): the 12 Nav2 packages named in `sim/docker/ros/jazzy.apt` (amcl, planner, controller, bt-navigator, behaviors, lifecycle-manager, mppi-controller,
smac-planner, costmap-2d, smoother, navfn-planner, msgs) = 55 new packages, 45.7 MB download, about 256 MB more used on the container's disk (`df`). NOT `ros-jazzy-nav2-bringup`: it would bring 498 new packages. In `humble.apt` too (not run there).

**What differs from ROBOTIS's file** (all in the header of `navigation_mppi.yaml`): speeds 0.55 m/s and 0.8 rad/s lowered to the service's 0.1 and 0.2 (and the sampling noise by the same ratio); `xy_goal_tolerance` 0.2 -> 0.1 m;
the progress checker 0.5 m in 10 s -> 0.1 m in 30 s (a base held to 0.1 m/s cannot move 0.5 m in 10 s while it turns on the spot); MPPI `temperature` 0.25 -> 0.045 and `gamma` 0.018 -> 0.0033 (the cost differences between sampled
trajectories are distances in a 2 s horizon, so they shrink with the speed cap; with the old values the soft-max was flat and Nav2 asked 0.005 to 0.01 m/s); one controller named `FollowPath` and one planner named `GridBased` (the names Nav2's
default behaviour tree asks for: ROBOTIS's `nav_modes.xml` and its custom BT plugin are not in the container, and their `CurveController` is chosen by it); no velocity smoother, collision monitor, waypoint follower or docking server.

**Measured** (Nav2 1.3.14 in `aiworker_jazzy`, the room, the saved map, odometry exact, so the sim's odometry pose IS the true pose; "AMCL" is the pose Nav2 believed, `map -> base_link`):

| Goal (x, y, yaw), from | AMCL error | True error (m / rad) | Time, path | Bridge |
|---|---|---|---|---|
| (2.6, -1.1, 1.57) from the start | 0.001 m / 0.042 | **0.032 / 0.042** | 82.5 s, 3.16 m | 277 steps, 17 clipped |
| (2.6, -1.1, 0) from the start | 0.093 m / 0.001 | **0.103 / 0.001** | 77.4 s, 3.13 m | 261 steps, 0 clipped |
| (0.3, -1.0, -1.57) from (2.5, -1.1) | 0.024 m / 0.045 | **0.031 / 0.036** | 53.6 s, 2.21 m | 176 steps, 19 clipped |
| (0, 0, 0) from (0.3, -1.0) | 0.019 m / 0.048 | **0.037 / 0.016** | 27.9 s, 1.04 m | 91 steps, 17 clipped |

All four are inside 0.15 m and 0.2 rad. Nav2 asked for at most 0.070 m/s (cap 0.1) and 0.2003 rad/s; the "clipped" steps are turns asked 0.2003 rad/s, cut to 0.200 and reported by the bridge (`last_clip`), never silent. Through the dashboard's route
(`POST /skill/navigate_to` of the API on 8241, the skill the Map tab runs): (0.5, -1.0, 0 deg) ended 0.096 m / 0.001 rad from the goal (AMCL's reading), a direct call of the skill (1.5, -1.1, 90 deg): 0.013 m / 0.037 rad (AMCL's reading).
With the odometry biased (+3 % distances, +4 % turns, `ODOM_BIAS="0.03 0.04"`) the goal (2.6, -1.1, 0) was reached in 71.9 s: Nav2 (AMCL) believed 0.105 m / 0.001 rad from the goal, the biased odometry read (2.574, -1.142),
0.079 m further on than AMCL's x, which is the drift AMCL removed (a 3 % bias over 3.1 m is about 0.09 m); the true pose is not readable over HTTP, so there is no true error for this run. The MPPI loop did not hold its 20 Hz in the container: "Current loop rate is 9.2 Hz" (24 cores shared with the other sims; batch 1200 x 40 steps x 4 iterations); NV2 measured why, see "NV2" below.

| Ending a run | Result |
|---|---|
| Stop (`POST /stop`) 20.0 s into the goal (base at 0.40, -0.75) | stood still 0.21 s later, moved 0.000 m after the next second; the bridge halted once ("the service answered canceled"); Nav2's goal was cancelled by the bridge (status `canceled`) |
| Disarm (`POST /disarm`) 20.0 s in (base at 0.48, -0.74) | stood still 0.24 s later, moved 0.000 m after; `last_limit` "disarmed on request"; goal cancelled |
| The agent's cancel (`POST /agent/cancel`) in the middle of `navigate_to` through the API | base stopped at (1.32, -1.03), the skill answered `cancelled` ("stopped at (1.28, -0.98)") |
| A box on the way, NV1 yaml, before NV2's fixes (scene `mapping_room_box`: 0.3 m box at (1.4, -1.1) the saved map does not know; the goal (2.6, -1.1, 0)) | the base stopped 0.66 m from the box and stayed (nearest lidar return 0.658 m over 202 s, path 1.57 m): **Nav2's costmap acted** (robot radius 0.44 m + inflation), the lidar stop did not (0 answers `lidar stop`), no collision. No detour was found (see below): Nav2 reported "Failed to make progress" after about 70 s, cleared the local costmap, spun, and the run was ended by its 200 s limit |
| The lidar stop as the last guard (no Nav2 goal: `ros2 topic pub -r 20 /nav_cmd_vel geometry_msgs/msg/Twist "{linear: {x: 0.1}}"` from the start, the centre block 1.0 m ahead) | the base drove to x = 0.606 m and stopped with the nearest return at 0.394 m (< 0.40): the bridge counted 136 `lidar stop` answers, 0 collisions, `/base/state` says `last_limit: obstacle` |

**Did not work in NV1, found on the way (1 is solved by NV2, see below).** (1) The north corridor between the centre block and the shelf (1.4 m wide, 0.52 m left after the 0.44 m robot radius is added on both sides) was not passable for Nav2: two goals through it
((2.6, 1.0, -1.57) and (2.6, 1.0, 0)) ended with a timeout and with "Failed to make progress" with the base standing at about (1.0, 1.0); the cause was not found then. So a box in the south corridor could not be driven around, and the obstacle run ended with the base standing.
(2) A goal whose heading asks the Reeds-Shepp planner for a turn in a narrow place can wander (the goal (2.6, 1.0, -1.57) did; NV2 ran it once more, see below). (3) The goal checker ends a goal at 0.1 m from the goal, so the true error was 0.103 m once: the 0.15 m of the job is met, not a tighter number.

### NV2 (2026-12-08): why there was no detour, and what fixed it

Job NV2 looked for the two NV1 failures, a detour round the box and an MPPI loop at 9.2 Hz instead of 20 Hz. Each fix is one value of `navigation_mppi.yaml` and is in its header (items 7 to 9); the scene `mapping_room_box.xml` is untouched and no wide-corridor scene was needed.

| Question | Evidence | Answer |
|---|---|---|
| Is the north corridor too narrow for the 0.88 m circle? | Scene numbers (test `Corridors`): centre block y <= 0.3, shelf y >= 1.7, so 1.4 m wide; centre line 0.7 m from both faces, 0.26 m beyond the 0.44 m inscribed radius. The global costmap read back (`/global_costmap/costmap`, x = 1.3): 99 (inscribed) up to y = 0.74 and from y = 1.26, **52 at the centre (y = 1.0)**, 70 at 0.89 and 1.19, 95 at 0.79 and 1.29 | **No, it is passable**: a 0.52 m band of non-inscribed cells stays. The inflated centre is a costly cell (about 115 of 253), not an occupied one. The planner found the path: a straight line along y = 1.0 (`/plan`), 1.6 m to the goal |
| Is it the planner? | `/plan` while the base stood at (1.00, 0.98): 23 poses, 1.60 m, along y = 1.00 to the goal | No: the plan was fine; the controller did not follow it |
| Is it the progress checker or the 0.1 m/s cap? | `/nav_cmd_vel` over 6 s at the standstill: 95 messages, mean speed **0.0017 m/s**, turn 0.012 rad/s; the progress checker only reports what that makes | No: the cause is why MPPI asked for nothing. "Failed to make progress" is the effect |
| Is it the lidar seeing the robot's own body? | The service's nearest return at the start is 1.0 m (the centre block, bearing 0) and 0.46 m or more in every NV2 detour run; the local costmap is 0 under the base | No |
| MPPI's cost critic | `CostCritic` adds the costmap value of the cell under every trajectory point (0..253, averaged) times `cost_weight` 4.0; the goal and path critics are in metres (weight 5), and at 0.1 m/s a 2 s horizon gains about 0.2 m = 1. Entering the corridor costs 4 x 115 = 460, standing at its mouth does not | **This is the cause of the standstill.** Setting `cost_weight` to 0.72 on the running controller (`ros2 param set`) at the standstill: the base drove on within seconds and went through at 0.1 m/s |
| Why no detour round the box? | The global plan (`/plan`) of the box run went straight through the box (1.44, -0.96); the global costmap's obstacle layer had `marking: False` (ROBOTIS's value: it only clears), so a box the saved map does not know was never in it; only the local costmap (marking on) saw it and stopped MPPI 0.66 m before | **Second cause.** `marking: True` in the global costmap's scan source |

Weight of the cost critic, measured on the goal (2.6, 1.0, 0) from the start (fresh sim and Nav2 per run, the weight set live before the goal; every run that ended in "Failed to make progress" is counted, runs ended by something else are named):

| `cost_weight` | Result |
|---|---|
| 4.0 (ROBOTIS, NV1) | stood at (1.0, 0.98) for the whole run (NV1: 2 goals; NV2: 90 s watched, then 0.72 set live) |
| 0.72 (x speed ratio, first try) | 3 runs stood at the mouth (at (0.75, 0.92) for 170 s with "Failed to make progress" x 4; for 135 s; for 120 s at (0.99, 0.96)); 1 run passed after about 50 s of dithering at the mouth; 1 ended by a transform error (below) |
| 0.3 | 3 runs: passed in 69 s, 72 s, 73 s (3.07 to 3.14 m; error 0.06 to 0.08 m); 1 more ended by a transform error (below) |
| 0.1 | 3 runs passed in 73 s, 71 s and (earlier) 74 s; 2 ended by a transform error (below) |
| 0.05 | 1 run ended by a transform error |

0.3 is in the yaml (x 0.075 of ROBOTIS's; the lethal and inscribed cells still cost `collision_cost` 1e6, so only the preference for clearance is weaker; the nearest return stayed at 0.46 m or more, outside the lidar stop's 0.4 m).
A weight of 0.1 would do as well; no run showed a difference. The ratio of the cost term to the progress term is the thing to retune if the speed caps ever change.

**A third finding, not about corridors.** In 6 of the 30 or so runs of NV2 on this shared host (load average 4 to 20 on 24 cores, other agents' sims and tests running in the same container) the goal was aborted within 5 to 40 s although nothing was wrong:
"Exception in transformPose: Lookup would require extrapolation into the future ... from frame [map] to frame [odom]" (the latest `map -> odom` was 0.3 to 1.4 s older than the path's stamp), or once "Timed out while waiting for action server to acknowledge goal request for follow_path"
(the BT's goal to the controller, 5 s in). A probe of `/scan` and `/tf` during a run saw gaps of 0.64 s in `/scan` and 0.55 s in `map -> odom` (the sim or the host stalls now and then). Jazzy's default behaviour tree (`navigate_to_pose_w_replanning_and_recovery.xml`) retries FollowPath once (`number_of_retries="1"`) and at once (the log shows the second goal 3 ms after the first abort), so a stall of a second ends the goal.
Change made: AMCL `transform_tolerance` 1.0 -> 3.0 (it stamps `map -> odom` that far ahead of its last scan); the 12 runs after it with the final yaml (4 full detours, 4 detours ended by Stop or disarm, 4 north-corridor goals) had one failure, the acknowledge timeout below, and no transform error: that is not proof that it cannot happen.
Raising the controller's and the costmaps' own `transform_tolerance` from 0.3 to 2.0 was tried and did NOT help (the error comes from a lookup without that timeout), so it was reverted. The 5 s acknowledge timeout was seen once and not addressed. If it keeps happening: a behaviour tree with a pause before the retry (ROBOTIS ships its own; not in this container).

**Proof runs** (container `aiworker_jazzy`, scene `mapping_room_box`, goal (2.6, -1.1, 0), a fresh sim and Nav2 per run, yaml as committed; the odometry is exact, so the base service's pose is the true pose; "AMCL" is Nav2's own belief):

| Run | Path, time | Nearest lidar return | End error: true / AMCL | Bridge |
|---|---|---|---|---|
| Detour 1 | 4.34 m, 100 s (via the north corridor) | 0.489 m | 0.094 m, 0.010 rad / 0.095 m, 0.002 rad | 328 steps, 1 clipped turn (0.2009 -> 0.200 rad/s), **0 lidar stops, 0 collisions** |
| Detour 2 | 4.39 m, 96 s | 0.465 m | 0.088 m, 0.011 rad / 0.099 m, 0.001 rad | 332 steps, 1 clipped, 0 lidar stops, 0 collisions |
| Detours 3 and 4 (the runs meant for a Stop at 120 s and a disarm at 150 s, which came after the goal: no stop test) | 4.33 m, 103 s and 4.40 m, 101 s | 0.51 m, 0.464 m | 0.067 m, 0.005 rad and 0.077 m, 0.011 rad (true) | 0 lidar stops, 0 collisions |
| Stop (`POST /stop`) 55.0 s in, at 2.38 m of the detour | the base stood still **0.026 s** after the call (sampled every 0.1 s), 0.000 m moved over the next second, goal `canceled`, `last_limit` "stopped" | 0.469 m | | 1 halt |
| Stop 62.0 s in, 2.74 m | stood still **0.019 s** after, 0.000 m after | 0.464 m | | 1 halt |
| Disarm 58.0 s in, 2.58 m | stood still **0.093 s** after, 0.000 m after, `last_limit` "disarmed on request" | 0.466 m | | 1 halt |
| Disarm 66.0 s in, 2.93 m | stood still **0.095 s** after, 0.000 m after | 0.464 m | | 1 halt |
| North corridor goal (2.6, 1.0, 0), run 1 | aborted after 5 s: "Timed out while waiting for action server to acknowledge goal request for follow_path" (the base had moved 0.12 m) | 0.96 m | | 8 steps |
| North corridor goal (2.6, 1.0, 0), runs 2 and 3 | 3.09 m, 72 s and 2.98 m, 70 s | 0.572 m, 0.586 m | 0.095 m, 0.012 rad / 0.094 m, 0.002 rad and 0.105 m, 0.012 rad (true) | 239 steps, 1 and 2 clipped turns |
| North corridor goal (2.6, 1.0, -1.57) (the heading that wandered in NV1) | 3.16 m, 80 s | 0.601 m | 0.021 m, 0.049 rad (true) | 23 clipped turns (0.2009 to 0.200 rad/s) |

All four full detours with the final yaml reached the goal (the same scene with the NV1 yaml never did: it stopped 0.66 m before the box, NV1 table above). The path is 4.3 to 4.4 m against 3.1 m for the south corridor, 96 to 103 s: the box is in the global costmap from the start (the lidar sees it from 1.8 m), so the plan went north at once.
Nobody needed the lidar stop (the nearest return was 0.46 m or more; the stop's 0.4 m was not reached, `lidar_stops` 0 in all) and no collision was counted. "Stood still" is the first reading of `/base/state` with speed 0.002 m/s or less after the call, read every 0.1 s (`nav_check.sample_period`): "within 0.3 s" holds in the four runs (0.019 to 0.095 s),
not a finer claim. Whether the base was moving at the very moment of the call is shown by the path so far (2.4 to 2.9 m, the base drives the whole time), not by a speed reading before the call.

**MPPI's rate: not a config problem, the host.** With batch 1200 x 40 steps x 4 iterations (ROBOTIS's) the controller held 20 Hz: no `Control loop missed its desired rate` line in any of the 12 proof runs after the last edit (about 890 s of control in all, host load average about 8) and 19.75 Hz counted on `/nav_cmd_vel` (237 messages in 12 s) at load 4.6, the controller at about 18 % of a core (9 ms per cycle).
At load 15 to 20 the same config ran 15 to 19 Hz with the controller at 94 % of a core (55 warnings in 6 s), and the three NV2 runs with a transform stall had 21 to 29 slow cycles. `iteration_count` 4 -> 2 saved only about a quarter of the controller's CPU (14 % against 18 %; the other 9 ms of fixed work, costmaps and TF, stay), and 1 showed 18 Hz in one window, so the yaml's batch, steps and iterations were NOT changed.
So: **20 Hz is achievable when the host has room; NV1's 9.2 Hz was most likely the load of the other sims** (the load of that run was not recorded, so this is the best explanation, not a measurement of NV1). The environment cannot be loaded on purpose here (other agents share the host), so no run at a chosen load exists.

**The sim ran on domain 46, not 41, for these runs.** Another agent's sim (port 9049, the workbench scene) was publishing `/odom` and `/tf` on domain 41 in the same container (`aiworker_jazzy`) the whole time, so two bases would have fought. The runs used a private copy of the tree in the container with the profile's `ports.slot` 6 (domain 46, the same isolation: loopback, no Zenoh);
only that number differs from the committed `profile/ffw_sg2.yaml` (slot 1). The other agent's processes were not touched.

**The Map tab's goal action.** robot_agent and the dashboard already have it: the MAP skill config's `goal` entry names a skill that the Map tab runs with `x`, `y` (metres) and `rz` (degrees) when you click a free spot
(`robotapp/frontend/components/MapPanel.tsx` `goTo`, docs `robotapp/website/docs/modules/map.md`). What was missing was a skill with that meaning for the SG2: `move_base` is relative (a few centimetres), `move_to` names a place and moves nothing.
`navigate_to` is that skill (listed for the SG2 sim only, never with `AIWORKER_REAL_ROBOT=1`, in no manifest, so no planner is told about it). To use it, put this in the MAP group of the site (Map tab, Settings):
`"goal": {"skill": "navigate_to", "params": {"x": "{x}", "y": "{y}", "rz": "{rz}"}}`. Run through `POST /skill/navigate_to` it works (numbers above). NOT done: the MAP group of the mapping room (the picture, `pose` for the robot's dot from
`/odom` or AMCL, the frame of the Map tab's click against Nav2's map frame: the saved map's frame is the scene's world frame, the Map tab's origin may differ) and a click in the real dashboard: the Map tab's goal was not clicked, only its skill was run through the API.

**What differs from the real robot.** The real base is a swerve: wheels turn before it moves, speed changes follow the controller's limits and `cmd_vel` has a 1.0 s timeout; the sim's base is a kinematic body that takes any velocity at once, so MPPI's acceleration limits (3 m/s2) are not tested and
the time to turn the wheels is not in these numbers. ROBOTIS runs a velocity smoother and a collision monitor and its own behaviour tree; here they are not. The real lidars are two 270-degree LakiBeams with blind sectors and noise, the sim's scan is perfect and 360 degrees (BA1), so AMCL has it easier here. The real
odometry and clocks go through Zenoh (domain 30); the sim's are domain 41, fastrtps, wall clock. The real E-STOP (remote) was reported broken: the software e-stop (`POST /estop`) is what the bridge honours, and it was NOT tried live (its latch file is shared by the services of one host, the owner's real
service on 22020 among them): only the unit tests cover it. MPPI costs, the 0.44 m robot radius and the inflation are ROBOTIS's numbers, not fitted to the SG2's body.

**Not verified.** Anything on the real robot. `aiworker_humble` (Nav2 was not installed or run there). A click on the Map tab in a browser. The TRUE error of a run with odometry error (the true pose is not readable over HTTP, so the one run with `ODOM_BIAS="0.03 0.04"` has no true number); repeated runs of one goal for the NV1 tables above (each number there is one run; NV2's detour and north-corridor goals were repeated, 2 to 4 times, see NV2);
several goals in a row without a restart of Nav2 (NV2 started Nav2 fresh for every run); NV2: a Stop or disarm (4 runs) is proven for a detour in the sim only, not on the real swerve base; the AMCL tolerance as a cure of the transform aborts (12 runs without one,
not a proof); the 5 s "acknowledge goal request" abort (seen once, not understood, no fix); a loaded host at a chosen load; the runs were on domain 46, not 41 (another agent held 41), with a private copy of the committed tree and only the profile's slot changed (the committed one is slot 1); the e-stop live; the bridge's behaviour when Nav2 dies in the middle of a goal (covered by the unit test of the 0.5 s command timeout, not killed live); `make run SIM=mujoco` (the runs used `run_scene.sh` through `docker exec`).

## Checklist for the real robot (later)
1. Read-only checks of section 4 (topics, QoS, frames, rates, clocks, packages). Stop if `tf2_echo odom base_link` does not move with the base or `/scan` is not in `base_link`.
2. Look at `/scan` with the robot standing still: how much of the robot's own body shows under 0.4 m (it would trip the lidar stop of the base service).
3. Sync the PC clock to the robot (`chronyc tracking` on both) if SLAM or RViz runs on the PC.
4. Record 3 to 5 minutes of driving with a rosbag (`/scan /odom /tf /tf_static`) and build the map offline in `aiworker_jazzy` with ROBOTIS's slam_toolbox yaml, passing `use_sim_time:=false`.
5. Only then live mapping on the robot, mapping only (no Nav2): `ros2 launch ffw_navigation online_sync_launch.py use_sim_time:=false`, drive slowly, save with `map_saver_cli`.
6. Nav2 on the real robot only after the remote E-STOP works and the one-writer rule for `/cmd_vel` is in place (base service OR Nav2 OR Mobile Teleop, never two). Use `navigation_mppi.yaml` (omni motion).
7. Dashboard: a `/map` OccupancyGrid connection on the sg2_yujin site (same entry as sg2_sim), snapshot while SLAM runs (timeout above 5 s).

# Original research report (R1)

Read 2026-12-08. Nothing was run on the robot, no docker. Labels: **DOC** = written in a ROBOTIS doc or file; **CODE** = read in source code; **INF** = my inference; **GUESS** = no source, an estimate. Source keys [S#] are at the end.

## 1. Answer in short
ROBOTIS already ships SLAM and navigation for the swerve AI Worker: package `ffw_navigation` in `ROBOTIS-GIT/ai_worker` (since 1.1.16, 2026-01-20) = **slam_toolbox (sync mode) for mapping, Nav2 + AMCL for navigation**, fed by the merged `/scan` (dual_laser_merger, frame `base_link`) and `/odom` + TF `odom->base_link` from `ffw_swerve_drive_controller` (DOC/CODE [S1-S6]). The robot is not running it now only because nobody started it (INF: the ai_worker image installs slam_toolbox/Nav2 through rosdep [S9]; to confirm with `ros2 pkg prefix`). **Best way to build a map: use ROBOTIS's own slam_toolbox setup unchanged**: first offline from a rosbag on the PC, then live on the robot with mapping only. Cartographer and rtabmap cost more and give no clear gain on a 2D factory floor. For the sim: the MuJoCo sim publishes no `/scan`, `/odom` or `/tf` today. Once BA1/C2 add a fake lidar and a kinematic base, slam_toolbox (apt, both distros) runs on it with the same yaml. The map reaches the Map tab through a `/map` OccupancyGrid connection and `POST /map/snapshot` (robot_agent already has this, used by kcare).

## 2. What ROBOTIS provides (documented)
| Item | Fact | Level, source |
|---|---|---|
| Package | `ffw_navigation` 2.3.7 (2026-12-07); deps `navigation2`, `nav2_bringup`, `slam_toolbox`, `nav2_simple_commander`; also on branch `jazzy` (the docs clone `-b jazzy`) | CODE [S1][S2] |
| Mapping | `ros2 launch ffw_navigation navigation.launch.py use_slam:=true` on the Robot PC container; RViz `ffw_navigation/rviz/mapping.rviz` on the User PC; drive with `ffw_teleop/ffw_teleop/mobile_teleop.py` (W/S/A/D) or "2D Goal Pose" | DOC [S3] |
| Save | `ros2 run nav2_map_server map_saver_cli -f /workspace/maps/my_map` (docs). The s6 one-shot `ai_worker_map_save` saves to `/root/ros2_ws/src/ai_worker/ffw_navigation/maps/<name>` with `map_subscribe_transient_local:=true` | DOC [S3], CODE [S7] |
| Navigate | `ros2 launch ffw_navigation navigation.launch.py map:=<yaml>` + "2D Pose Estimate" (AMCL) and "2D Goal Pose" | DOC [S3] |
| Web UI | Autonomy Studio "Mission Canvas > Navigation": Start Mapping, Mobile Teleop (publishes `Twist` on `/cmd_vel` every 200 ms, default 0.40 m/s, 0.80 rad/s), Save Map, Map Edit, Localize, Set Goal | DOC [S4] (page read through a summarising tool) |
| s6 service | `ai_worker_navigation` reads `/run/navigation_type` (`map` -> `use_slam:=true`, `nav` -> `map:=.../<map_name>.yaml`) | CODE [S7] |
| SLAM config | `mapper_params_online_sync.yaml`: `sync_slam_toolbox_node`, Ceres, `odom_frame: odom`, `map_frame: map`, `base_frame: base_link`, `scan_topic: /scan`, `mode: mapping`, `resolution: 0.05`, `max_laser_range: 20.0`, `minimum_time_interval: 0.5`, `transform_timeout: 0.2`, `tf_buffer_duration: 30`, `minimum_travel_distance/heading: 0.5`, `map_update_interval: 5.0`, `do_loop_closing: true`, `restamp_tf: false` | CODE [S5] |
| Nav2 configs | `navigation.yaml` (default): Regulated Pure Pursuit, `max_velocity [0.5, 0.0, 1.5]` (no sideways), AMCL `DifferentialMotionModel`, `robot_radius 0.4`, costmaps on `/scan`. `navigation_mppi.yaml`: MPPI `motion_model: "Omni"`, `vy_max 0.55`, AMCL `OmniMotionModel`, SmacHybrid | CODE [S6] |
| Scan chain | `lidar_dual.launch.py`: two `lakibeam1_scan_node` (frames `lidar_l_link`/`lidar_r_link`, topics `scan_left`/`scan_right`, IPs 192.168.6.3/.4, `scanfreq 30`, range 45..315 deg). `ffw_sg2_follower_ai.launch.py` adds `dual_laser_merger_node`: `/scan` + `/scan_cloud`, `target_frame: base_link`, angle -pi..pi, `angle_increment 0.006544985` (0.375 deg), range 0.05-20 m | CODE [S8] |
| Odom | `swerve_drive_controller`: `odom_source: feedback`, `odom_solver_method: svd`, `base_frame_id: base_link`, `odom_frame_id: odom`, `enable_odom_tf: true` (publishes on `/tf`), `publish_limited_velocity: true` (`limited_cmd_vel`), `cmd_vel_timeout: 1.0` s, `wheel_radius 0.0865` | CODE [S10] |
| Sim | Gazebo: `ffw_sg2_follower_ai_gazebo.launch.py` (gpu_lidar x2 + bridge + merger) then `navigation.launch.py use_slam:=true use_sim_time:=true rviz:=true` | DOC [S11], CODE |
| Hardware | 2 x LakiBeam 1 (2D ToF, 270 deg FOV, up to 25 m, 0.25 deg at 20/25/30 Hz, +-2 cm), IMU, Jetson AGX Orin 32GB | DOC [S12] |
| MuJoCo | ROBOTIS added SG2 MJCF (`ffw_description/mujoco/ffw_sg2/`, PR #130, 2026-09-28): `lidar_l_link`/`lidar_r_link` bodies, but **no** rangefinder or lidar sensor | CODE [S13] |
Not found: any ROBOTIS doc that names the SG2 on the navigation page (it says "AI Worker" only); any robot_localization/IMU fusion (odom is wheels only, fixed covariance 0.001).

Local URDF (`profile/ffw_sg2/ffw_sg2_follower.urdf`, CODE): root `base_link` at floor level (INF: steer joint z 0.27555 - drive 0.18905 = 0.0865 = wheel radius); no `base_footprint`; `lidar_l_link` xyz (-0.111881, 0.240, 0.34432) yaw +90 deg, `lidar_r_link` (-0.111881, -0.240, 0.34432) yaw -90 deg; `imu_link` (-0.1464, 0, 0.26); 3 swerve modules (`left/right/rear_wheel_steer` + `_drive`) at (0.1371, +-0.2554), (-0.2899, 0).

## 3. Options for a dual-lidar swerve base
| Option | For | Against | Verdict |
|---|---|---|---|
| **slam_toolbox** (ROBOTIS default, sync) | vendor-configured for this robot; 2D lidar + odom is exactly what SG2 has; Nav2's standard; map serialisation and localization mode; repo active (push 2026-12-04); apt `ros-jazzy-slam-toolbox` 2.8.5, `ros-humble-slam-toolbox` 2.6.10 [S14] | 2D only; sync mode can lag on big maps (README: "In asynchronous mode the robot will never fall behind" [S15]) | **use it**. Async = `async_slam_toolbox_node`, same yaml, set `scan_queue_size: 1` (README) |
| Cartographer | good 2D quality, can use IMU | upstream `cartographer-project` last push 2024-01/2024-03, ROS 2 fork 2025-05 [S16]; Lua tuning; no vendor config | not worth it now |
| rtabmap | active (push 2026-12-05); can add ZED RGB-D, 3D map, visual loop closure [S17] | many params, heavier; overkill for a flat floor | later, only if 2D fails (glass, long corridors) |
| Nav2 (later) | ROBOTIS ships both configs | default yaml ignores sideways motion; Nav2 writes `/cmd_vel`, the same topic our planned base service (BA1) and Mobile Teleop use: one writer at a time | use `params_file:=.../navigation_mppi.yaml` for omni motion |

## 4. What must be true for SLAM, and read-only checks for later
Needed: TF `odom->base_link` (swerve controller) and `base_link->lidar_*` (robot_state_publisher, `/tf_static`); `/scan` with `frame_id: base_link` and a FIXED number of rays (slam_toolbox handles 360 deg scans, CODE [S18]); `/odom` frame `odom`; all stamps from one clock. Stamps: Lakibeam stamps with the robot PC's `now()` [S19]; the merger copies the left scan's header [S20]; slam_toolbox stamps `map->odom` from the scan time when `restamp_tf: false` [S18]. So running SLAM **on the robot** has no clock problem. On the PC it works too, but the PC clock must be synced to the robot (INF: RViz, `ros2 topic delay` and tf timeouts compare stamps with the local clock; Zenoh does not sync clocks). QoS: merger publishes `/scan` with SensorDataQoS (best effort) [S20], slam_toolbox subscribes with sensor-data QoS and publishes `/map` reliable + transient_local [S18]; rmw_zenoh: "In Zenoh, there are essentially no "incompatible" Quality of Service settings" (design.md, QoS section [S21]); transient_local is served by a Zenoh publication cache [S21]. The README warns that under high CPU load TRANSIENT_LOCAL historical publications may be silently dropped [S21].

Commands (PC container with the robot's Zenoh env, or `ssh_sg2` + `./container.sh enter`; all read-only; **not executed**):
```
ros2 topic list -t | grep -E 'scan|odom|tf|map|cmd_vel|clock'
ros2 topic info -v /scan; ros2 topic info -v /odom; ros2 topic info -v /tf     # publishers, QoS
ros2 topic echo --once --no-arr /scan        # frame_id base_link? angle_min/max/increment, range_min/max
ros2 topic echo --once --no-arr /odom        # header.frame_id odom, child_frame_id base_link
ros2 topic hz /scan; ros2 topic hz /odom; ros2 topic hz /tf     # on robot vs on PC (Zenoh loss/latency)
ros2 topic delay /scan                       # stamp age; large or negative = clock offset
ros2 run tf2_ros tf2_echo odom base_link     # must update while the base moves
ros2 run tf2_ros tf2_echo base_link lidar_l_link   # expect -0.112 0.240 0.344, yaw +90 deg
ros2 node list | grep -iE 'merger|swerve|slam|amcl|map'
ros2 param get /swerve_drive_controller enable_odom_tf; ros2 param get /swerve_drive_controller odom_frame_id
ros2 pkg prefix slam_toolbox; ros2 pkg prefix ffw_navigation; ros2 pkg prefix nav2_bringup   # in the robot container
date +%s.%N   # on robot and PC, same second; then chronyc tracking on both
```

## 5. Plan for the SIM (MuJoCo SG2 scene)
The BG2 sim publishes the real-like compressed camera topics and `/joint_states` (job AB; the old `Image` on `/aiworker/<cam>/image_raw` is gone), the SG2 sim `/scan`, `/odom`, `/tf` too (jobs BA1/C2). Steps after BA1/C2:
1. **Fake lidar**: from the `lidar_l_link`/`lidar_r_link` poses cast rays with MuJoCo `mj_multiRay` [S22], excluding the robot's own bodies. Simplest is to publish ONE `/scan` already in `base_link` in the real merged format (angle -pi..pi, increment 0.006544985, range 0.05-20 m, fixed count). Optional: publish `scan_left/right` + static TF and run `dual_laser_merger` too (apt `ros-jazzy-dual-laser-merger` 0.3.1: 12.3 MB download, 61 MB installed; humble 0.1.1: 4.0 MB / 23.9 MB [S14]).
2. **Odom**: integrate cmd_vel to get `/odom` + TF `odom->base_link`. Add small noise, otherwise the test proves nothing about scan matching.
3. **slam_toolbox**: in `aiworker_jazzy` (same major version as the robot): `ros-jazzy-slam-toolbox` 1.8 MB download, 14.8 MB installed, plus deps `libboost-all-dev`, `libceres-dev`, `libsuitesparse-dev`, `rviz_common`, `rviz_default_plugins`... [S14]. Total size not measured. GUESS: 300-800 MB if rviz/Qt are not already in the image. Measure with `apt-get install -s ros-jazzy-slam-toolbox ros-jazzy-nav2-map-server | grep -c ^Inst`. Humble: 2.6.10, 1.7 MB / 12.2 MB. Add the lines to `sim/docker/ros/jazzy.apt` (`common.apt` already says nav packages come "with that variant"). Run with ROBOTIS's yaml: `ros2 run slam_toolbox sync_slam_toolbox_node --ros-args --params-file mapper_params_online_sync.yaml -p use_sim_time:=false`. **Warning**: ROBOTIS's `online_sync_launch.py` defaults to `use_sim_time:=true` [S5]; without `/clock` nothing works. Sim middleware stays fastrtps, domain 52.
4. **Dashboard**: robot_agent `POST /map/snapshot {connection}` (`robot_agent/api/map.py`) reads a ROS-topic connection whose `data_interface` is `nav_msgs/msg/OccupancyGrid`. It writes `map/map.png` + `map/occupancy.png` and the `MAP` group (`image`, `layers.occupancy`, `source`), and refuses a rotated origin. robotapp's Map tab "Update map" lists such connections (`MapUpdater`, `robotapp/website/docs/modules/map.md`; note `no SLAM map connection (Connections panel -> ROS Topic, nav_msgs/msg/OccupancyGrid)` in `frontend/lib/mapSource.ts`). Template: kcare's `/map` entry with its `decode_func` (`kcare_robot/configs/locations/kcare_bucheon/connections.json` lines 411-416). For SG2: add `/map` to the sg2_sim site's connections (sg2-sim worktree `configs/site_connections.yaml`), and for the robot dot `MAP.pose` from slam_toolbox's `pose` topic (`PoseWithCovarianceStamped`, map frame [S18]). Its dot paths depend on the decoder (GUESS). QoS: robot_agent subscribes reliable + volatile, depth 10 (`docs/real_robot.md` "QoS"). That works with slam_toolbox while mapping, because it republishes `/map` every `map_update_interval` (5 s). After mapping, `map_server` publishes `/map` once (latched): a volatile subscriber that joins later misses it (INF). So snapshot while SLAM runs, and pass `timeout` > 5 s on the first call.

## 6. What it means, ranked
- **Do now (cheap)**: run the read-only checks of section 4 when the owner next has the robot up. Record 3-5 min of driving: `ros2 bag record /scan /odom /tf /tf_static` (from the PC; the bag is written on the PC). Run ROBOTIS's slam_toolbox yaml on the bag offline in `aiworker_jazzy`. Pass: walls stay single lines after a loop. STOP: if `tf2_echo odom base_link` does not move with the base, or `/scan` frame is not `base_link`, fix that first.
- **Test next**: sim SL1 as in section 5 (after BA1/C2); success = a closed-loop map of the SG2 scene shown in the Map tab after "Update map". On the robot, mapping only: `ros2 launch ffw_navigation online_sync_launch.py use_sim_time:=false` (no Nav2, so nothing else writes `/cmd_vel`), drive slowly, save with `map_saver_cli`.
- **Ignore for now**: Cartographer; rtabmap; Nav2 goals from the dashboard (needs the one-writer rule for `/cmd_vel` and MPPI Omni config first).

## 7. Risks and unknowns
- Unknown: the ai_worker version on the robot and whether `slam_toolbox`/`ffw_navigation` are installed there (INF yes for images built after 2026-01-20 [S9]); the real `/scan` ray count and QoS as seen through Zenoh; PC-robot clock offset; how much the robot's own body shows in `/scan` (self-hits at < 0.4 m would trip the planned lidar stop); wheel-odom drift of the swerve base (no IMU fusion in ROBOTIS's setup).
- Contested or open: `/scan` measured at 30 Hz although the merger sets `scan_time: 0.1` (a header field only, INF harmless). Docs save maps to `/workspace/maps`, the s6 service to `ffw_navigation/maps`. ROBOTIS's default Nav2 yaml treats the swerve like a diff drive.
- Safety: `navigation.launch.py` starts Nav2 together with SLAM; a stray "2D Goal Pose" moves the base. The E-STOP was reported broken (`docs/real_robot.md`); no base motion on the real robot until it is fixed.
- Read only via search summary (not opened): Nav2 SLAM tutorial [S23]; slam_toolbox "LaserRangeScan contains N range readings" reports (lead only; slam_toolbox code handles 360 deg scans [S18]).

## Sources (all read 2026-12-08)
S1 ai_worker repo, tree `main` + branches (API) https://github.com/ROBOTIS-GIT/ai_worker ; S2 `ffw_navigation/package.xml`, `CHANGELOG.rst` https://github.com/ROBOTIS-GIT/ai_worker/tree/main/ffw_navigation ; S3 ROBOTIS Navigation guide https://docs.robotis.com/docs/systems/aiworker/advanced_features/navigation (commands re-checked in raw HTML) ; S4 Mission Canvas Navigation https://docs.robotis.com/docs/systems/aiworker/advanced_features/autonomy_studio/mission_canvas/navigation (summary tool only) ; S5 `ffw_navigation/launch/online_sync_launch.py`, `config/mapper_params_online_sync.yaml` ; S6 `ffw_navigation/launch/navigation.launch.py`, `config/navigation.yaml`, `config/navigation_mppi.yaml` ; S7 `docker/s6-services/ai_worker_navigation/run`, `ai_worker_map_save/run` ; S8 `ffw_bringup/launch/lidar_dual.launch.py`, `ffw_sg2_follower_ai.launch.py`, `ffw_sg2_ai.launch.py` ; S9 `docker/Dockerfile.arm64` (clones ROBOTIS `dual_laser_merger`, `Lakibeam_ROS2_Driver`, runs `rosdep install`) ; S10 `ffw_bringup/config/ffw_sg2_rev1_follower/ffw_sg2_follower_ai_hardware_controller.yaml`, `ffw_swerve_drive_controller/src/swerve_drive_controller.cpp` ; S11 Gazebo guide https://docs.robotis.com/docs/systems/aiworker/simulation/gazebo ; S12 Hardware spec https://docs.robotis.com/docs/systems/aiworker/overview/hardware_specification ; S13 PR #130 https://github.com/ROBOTIS-GIT/ai_worker/pull/130 and `ffw_description/mujoco/ffw_sg2/ffw_sg2.xml` ; S14 apt indexes http://packages.ros.org/ros2/ubuntu/dists/{noble,jammy}/main/binary-amd64/Packages.gz ; S15 slam_toolbox README (jazzy) https://github.com/SteveMacenski/slam_toolbox/blob/jazzy/README.md ; S16 GitHub API for cartographer-project/cartographer, cartographer_ros, ros2/cartographer_ros ; S17 rtabmap_ros README (ros2) https://github.com/introlab/rtabmap_ros (skimmed) ; S18 slam_toolbox `src/slam_toolbox_common.cpp`, `src/laser_utils.cpp` (jazzy) ; S19 https://github.com/ROBOTIS-GIT/Lakibeam_ROS2_Driver/blob/jazzy/src/lakibeam1_scan.cpp ; S20 https://github.com/ROBOTIS-GIT/dual_laser_merger/blob/jazzy/src/dual_laser_merger.cpp (same as upstream pradyum/dual_laser_merger jazzy) ; S21 rmw_zenoh jazzy `README.md`, `docs/design.md` https://github.com/ros2/rmw_zenoh/tree/jazzy ; S22 MuJoCo API `mj_multiRay` https://mujoco.readthedocs.io/en/stable/APIreference/APIfunctions.html ; S23 https://docs.nav2.org/tutorials/docs/navigation2_with_slam.html (search summary only). Also Discourse "Easy Mapping & Navigation with Cyclo Intelligence UI" (Pyo, 2026-07-13) https://discourse.openrobotics.org/t/easy-mapping-navigation-with-cyclo-intelligence-ui/56532 . Opened ~30 primary files/pages; skimmed 4.
