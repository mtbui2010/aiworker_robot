# SLAM, mapping and navigation of the FFW-SG2 (research 2026-12-08, kept for the day we do it on the REAL robot)

Status: the sim part is built in this repo (jobs SL1 SLAM + map, NV1 navigation, see docs/MAP.md). The REAL robot part is NOT done:
nothing here was run on the robot. Do the checklist below, in this order, when the owner has the robot up and a person stands next to the red button.

## Done in the sim (job SL1, 2026-12-08): slam_toolbox maps the SG2 sim room, the map shows in the Map tab

Sim only. Nothing here touches the real robot (192.168.6.2, ROS domain 30, ports 8210/9010): the script refuses any environment that is not the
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
`docker exec -w` matters: `python -m aiworker_robot` reads the current folder first. Ports 8239/9039 were free here; never 8210/9010.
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
Today the sim publishes only `Image` on `/aiworker/<cam>/image_raw` (`sim/scripts/camera_publisher.py`; `docs/MAP.md` line 44 in the sg2-sim worktree). `/scan`, `/odom`, `/tf` are planned jobs BA1/C2, not code. Steps after BA1/C2:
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
