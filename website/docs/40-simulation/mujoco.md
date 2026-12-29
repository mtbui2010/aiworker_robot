---
verified_at:
  repo: 9602372
---
# MuJoCo simulation

**Level: Use.** For anyone who wants to drive a simulated robot. Set up the package first.

**In one sentence:** From a set-up PC to a simulated FFW-SG2 that you can drive, run a skill and a policy in, and extend with your own scene.

| I want to | Section |
|---|---|
| start the sim | 3 |
| move it and run a skill | 6 |
| run an episode or a policy | 7 |
| add my own scene | 8 |

Install first: [Set up the AI Worker package](../30-software/setup.md) (repositories, Docker, `make install`). This page does not repeat it.

!!! warning "Always write `SIM=mujoco`"
    `make run` without `SIM=` talks to the **real** robot.

!!! note "What was run for this page"
    Run on the lab PC on CPU: the scripted episode, the scene listing and the new-scene check. **Not run:** every `make`, `docker` and `curl` command.
    Their "Expected" lines come from the code and `docs/`.

## Words

<!-- no-code: glossary only -->

| Word | Meaning |
|---|---|
| MuJoCo | a free physics simulator; it also renders the camera pictures |
| MJCF | MuJoCo's XML file for a robot or a scene |
| Scene | one MJCF file with the robot, furniture and objects |
| Service | the program that owns the simulated world and answers HTTP (port 22021; Isaac: 22022) |
| Agent API | the server the dashboard talks to (port 21021) |
| Arm | the permission to move; the service starts **disarmed** |

## 1. The pieces

=== "Idea"

    **In one line:** `make run SIM=mujoco` starts a scene service (physics) and an agent API (for the dashboard).

    ![What make run starts](img/sim-mujoco-run.svg)

    *`make run SIM=mujoco` starts two servers in one container. The scene service holds the physics.*

    | Piece | For the SG2 (default) | For the BG2 (`ROBOT=ffw_bg2`) |
    |---|---|---|
    | Scene service | the real robot's motion service on a MuJoCo link (`python -m aiworker_robot.real --link mujoco`) | `sim/scripts/scene_server.py` |
    | Scenes | `sim/scenes/sg2/` | `sim/scenes/` |
    | Safety | Arm needed, same limits and e-stop latch as the real robot code | `MOTION=1`, no Arm |
    | Clock | `SIM_RATE` sim seconds per wall second, default 2; speed limits 3 times the robot's (`--sim-speed`) | the sim's own |

=== "Real code"

    ```bash linenums="101" title="sim/scripts/run_scene.sh, lines 101-103 (SG2 or BG2)"
    --8<-- "sim/scripts/run_scene.sh:101:103"
    ```

    ```bash linenums="133" title="sim/scripts/run_scene.sh, lines 133-145 (the two server commands)"
    --8<-- "sim/scripts/run_scene.sh:133:145"
    ```

## 2. The robot model

=== "Idea"

    **In one line:** The robot model is downloaded once; cameras and ready pose are added when a scene loads.

    <!-- no-diagram: the fact table shows it -->

    **Why:** the model is ROBOTIS's, downloaded, not stored in this repository.

    ```bash
    cd <workdir>/aiworker_robot
    make fetch-models
    bash sim/scripts/fetch_models.sh --check
    ```

    Expected: `NOTICE: downloading the robot models: about 240 MB on disk, needs the network`, then `commit: d8344c0d...`; the check prints `present: ...`.
    `make run` does this itself unless `FETCH_MODELS=0`.

    | Fact | Value |
    |---|---|
    | Source | [ROBOTIS robotis_mujoco_menagerie](https://github.com/ROBOTIS-GIT/robotis_mujoco_menagerie), folder `robotis_ffw`, Apache-2.0 (vendor) |
    | Locked commit | `sim/assets.lock` |
    | Variant to file | `sim/models.yaml` |
    | SG2 base | welded to the floor by `scene_loader.py`; a separate "base" link moves it when driven |
    | SG2 torso | moved in x to match the robot's URDF (25.4 mm) |
    | Cameras | **not in the model**; added by `scene_loader.py` |

    The camera mounts and the 60 degree field of view here are **assumptions**. The calibrated ones are only in the hand-over scene ([sim demonstrations](sim-data.md)).

=== "Real code"

    ```bash linenums="19" title="sim/scripts/fetch_models.sh, lines 19-28 (clone the locked commit)"
    --8<-- "sim/scripts/fetch_models.sh:19:28"
    ```

    ```text linenums="3" title="sim/assets.lock, lines 3-3 (locked commit)"
    --8<-- "sim/assets.lock:3:3"
    ```

    ```python linenums="26" title="sim/scripts/scene_loader.py, lines 26-38 (added cameras and ready pose)"
    --8<-- "sim/scripts/scene_loader.py:26:38"
    ```

    ```python linenums="74" title="sim/scripts/scene_loader.py, lines 74-83 (weld the SG2 base)"
    --8<-- "sim/scripts/scene_loader.py:74:83"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="9" title="sim/models.yaml, lines 9-21 (ffw_bg2 and ffw_sg2)"
    --8<-- "sim/models.yaml:9:21"
    ```

## 3. Start and stop

=== "Idea"

    **In one line:** Start, check, read logs and stop with `make`, always with `SIM=mujoco`.

    <!-- no-diagram: the step table shows the order -->

    | Step | Why | Command | Expected |
    |---|---|---|---|
    | 1 | see what would run | `make -n run SIM=mujoco DOCKER=echo` | commands are printed, nothing starts |
    | 2 | start | `make run SIM=mujoco ROS_DISTRO=jazzy` | last line `RUNNING aiworker mujoco: API ..., scene ...` and `ROS: on domain 41` |
    | 3 | check | `make status SIM=mujoco` | scene and API listed |
    | 4 | logs | `make logs SIM=mujoco` | the two log files |
    | 5 | stop | `make terminate-mujoco` | only what `run` started stops |

    `ROS_DISTRO` is `humble` (default) or `jazzy`. The first run builds the image (about 3 GB) and the two Python environments (about 0.5 GB), so it is slow and needs the network.

    | Option | Effect |
    |---|---|
    | `SCENE=name` | SG2: `sim/scenes/sg2/name.xml`; default `workbench_pick_place` |
    | `ROS=0` | no ROS topics; cameras are polled over HTTP |
    | `ROS_DOMAIN_ID=<n>` | the container's ROS domain, typed on the `make` line. The shell's value is ignored and 30 is refused. The sim's topics stay on 41 |
    | `SIM_RATE=1` | sim clock at wall-clock pace |
    | `ODOM_NOISE=0.02` | drifting odometry (inside the container script) |
    | `ROBOT=ffw_bg2` | the BG2 (same ports, never both) |

    **Without Docker** (quickest; a Python with `mujoco`, `robot_body` beside the repo):

    ```bash
    make sim-sg2 PY=<python-with-mujoco>      # port 9013, loopback, no API, no ROS without rclpy
    ```

    ??? note "Details: ports and ROS domains"
        | What | humble | jazzy |
        |---|---|---|
        | Agent API | 21021 | 21021 |
        | Scene service | 22021 | 22021 |
        | Container ROS domain | 51 | 52 |
        | Sim ROS nodes | 41 (localhost only) | 41 (localhost only) |

        The real robot uses API 21020, service 22020 and domain 30 (`ROS_DOMAIN_ID`, typed or from the shell). The sim removes all Zenoh settings and refuses domain 30. See [Containers](containers.md).

=== "Real code"

    ```make linenums="57" title="mk/mujoco.mk, lines 57-61 (sim-sg2 without Docker)"
    --8<-- "mk/mujoco.mk:57:61"
    ```

    ```make linenums="81" title="mk/mujoco.mk, lines 81-84 (motion is on for make run)"
    --8<-- "mk/mujoco.mk:81:84"
    ```

## 4. Cameras and ROS topics

=== "Idea"

    **In one line:** The sim publishes the real robot's topic names, and serves pictures over HTTP.

    <!-- no-diagram: the topic table shows it -->

    **Why:** the sim uses the real robot's topic names, so the same dashboard and ROS tools work.

    | Topic | Type | Note |
    |---|---|---|
    | `/zed/zed_node/rgb/image_rect_color/compressed` | `CompressedImage` | head, JPEG, 10 Hz |
    | `/camera_left/camera_left/color/image_rect_raw/compressed` | `CompressedImage` | left wrist |
    | `/camera_right/camera_right/color/image_rect_raw/compressed` | `CompressedImage` | right wrist |
    | `/camera_left/camera_left/depth/image_rect_raw/compressed` | `CompressedImage` | 16-bit PNG, millimetres |
    | `/camera_right/camera_right/depth/image_rect_raw/compressed` | `CompressedImage` | same |
    | `/joint_states` | `JointState` | 100 Hz, 19 joints |
    | `/odom`, `/tf` | `Odometry`, tf | the sim base |
    | `/scan` | `LaserScan` | fake lidar, 30 Hz |
    | `/estop/state` | `String` | retained JSON |
    | `/<controller>/joint_trajectory` | `JointTrajectory` | **taken**: arms, head, lift |

    Topics are sent only while someone subscribes. A trajectory on a controller topic skips Arm and the step clip (as on the robot); values outside limits are rejected.

    Check by hand:

    ```bash
    docker exec -e ROS_DOMAIN_ID=41 -e ROS_LOCALHOST_ONLY=1 aiworker_jazzy \
      bash -c 'source /opt/ros/jazzy/setup.bash; ros2 topic list -t; ros2 topic hz /joint_states'
    ```

    Expected: the topics above; `/joint_states` near 100 Hz (99.97-100.02 Hz was measured, `docs/real_robot.md`).

    Pictures over HTTP (no ROS needed):

    ```bash
    curl -s "http://127.0.0.1:22021/snapshot.png?camera=head_cam" -o head.png     # the SIM=mujoco scene port
    curl -s "http://127.0.0.1:22021/rgbd?camera=head_cam" | head -c 300           # colour, depth, intrinsics, pose
    curl -s http://127.0.0.1:22021/scene                                          # items and cameras
    ```

=== "Real code"

    ```python linenums="82" title="aiworker_robot/real/sim_ros_backend.py, lines 82-90 (depth in millimetres)"
    --8<-- "aiworker_robot/real/sim_ros_backend.py:82:90"
    ```

    ```python linenums="92" title="aiworker_robot/real/sim_ros_backend.py, lines 92-106 (one render for colour and depth)"
    --8<-- "aiworker_robot/real/sim_ros_backend.py:92:106"
    ```

=== "Config"

    Read, not run.

    ```yaml linenums="521" title="profile/ffw_sg2.yaml, lines 521-545 (camera topics)"
    --8<-- "profile/ffw_sg2.yaml:521:545"
    ```

## 5. Scenes

=== "Idea"

    **In one line:** A scene is one MJCF file with the robot, furniture and objects.

    <!-- no-diagram: the scene table shows it -->

    | Scene | Robot | Graspable items (mass, kg) |
    |---|---|---|
    | `sg2/workbench_pick_place` | SG2 | cube 0.08, cylinder 0.25, block 0.6 |
    | `workbench_pick_place` | BG2 | same |
    | `shelf_to_cart_box` | BG2 | tote 0.6, load 1.0 |
    | `bin_sorting` | BG2 | two cylinders 0.15, two boxes 0.2 |

    Pictures: [Scenes](scenes.md). Every scene has `head_cam`, `wrist_l_cam`, `wrist_r_cam` and `overview`.

    To render a BG2 scene to a PNG (needs a GPU or Mesa; not run here):

    ```bash
    MUJOCO_GL=egl python sim/scripts/render_scene.py all      # sim/out/<scene>.png
    ```

=== "Real code"

    ```python linenums="41" title="sim/scripts/scene_loader.py, lines 41-44 (list the scenes)"
    --8<-- "sim/scripts/scene_loader.py:41:44"
    ```

    ```python linenums="30" title="sim/scripts/render_scene.py, lines 30-37 (render one scene)"
    --8<-- "sim/scripts/render_scene.py:30:37"
    ```

## 6. Drive it and run a skill

=== "Idea"

    **In one line:** Arm the service, send a command, read the measured result.

    ![Drive the sim](img/sim-drive.svg)

    **Why:** this proves the whole chain: request, service, physics, measured result.

    ```bash
    P=22021   # the SIM=mujoco scene port
    curl -s -X POST http://127.0.0.1:$P/arm -H 'Content-Type: application/json' -d '{}'
    curl -s -X POST http://127.0.0.1:$P/command -H 'Content-Type: application/json' \
      -d '{"capability":"joints","command":"move","params":{"targets":{"arm_l_joint7":0.3},"speed_scale":1.0}}'
    curl -s http://127.0.0.1:$P/state
    curl -s -X POST http://127.0.0.1:$P/disarm -H 'Content-Type: application/json' -d '{}'
    ```

    Expected: the command reply has the keys `ok, code, msg, status, final, device, data`; `final` is the **measured** joint value. Before `/arm` the command is refused.

    Run a **skill** through the agent API, as the dashboard does:

    ```bash
    curl -s http://127.0.0.1:21021/skills                       # the list
    curl -s -X POST http://127.0.0.1:21021/skill/lift -H 'Content-Type: application/json' -d '{"inputs":"highest"}'
    ```

    Expected: `"isdone": true`. In the dashboard: add the robot `http://localhost:21021`, then type the skill in the command box, or press a button.

    | Skill | Input example | Needs |
    |---|---|---|
    | `scene_info`, `look` | `camera=head_cam` | the scene service |
    | `lift`, `dlift` | `lowest`, `highest`, `home`, metres | Arm |
    | `moveh` | `down,left` | Arm |
    | `grip` | `open`, `close` | Arm |
    | `movej`, `movel`, `movet` | pose name or offsets | Arm |
    | `find` | `cube,cylinder` | a `detector` AI card and its server |
    | `pick`, `place` | `cube`, `cube>>cylinder` | Arm and `find` |

    Not verified here: `pick` and `place` end to end on the SG2 sim.

    ??? note "Details: the automated smoke test (BG2)"
        ```bash
        python tests/live_smoke.py --port 0          # starts a BG2 service on a free port, moves it, stops it
        ```
        It prints `ok ...` lines and ends `ok live smoke`, or `FAILED live smoke: <why>`. `make check SIM=mujoco` runs it.

=== "Real code"

    ```python linenums="55" title="aiworker_robot/real/service.py, lines 55-60 (routes)"
    --8<-- "aiworker_robot/real/service.py:55:60"
    ```

    ```python linenums="79" title="aiworker_robot/real/service.py, lines 79-87 (arm and disarm)"
    --8<-- "aiworker_robot/real/service.py:79:87"
    ```

## 7. Run a task episode and a policy

=== "Idea"

    **In one line:** A scripted expert or a trained policy runs the bin-the-bottle scene and is judged from the true state.

    <!-- no-diagram: the table of the two ways shows it -->

    The bin-the-bottle task has its own scene in `sim/handover/`. A scripted expert does it (not a policy):

    ```bash
    PYTHONDONTWRITEBYTECODE=1 <sim-python> sim/handover/run.py --seed 3
    ```

    Real output (CPU, this repository):

    ```text
    seed    3 bottle [0.4973, 0.1772] box [0.6761, -0.1676, -1.0117] success (25.2 s sim, 1.5 s wall)
    success 1/1
    ```

    `<sim-python>` needs `mujoco`, `numpy`, `opencv`, `imageio-ffmpeg`, `scipy` ([versions](sim-data.md#1-what-you-need)).

    To run a **trained policy** there are two ways.

    | Way | Needs | Use it for |
    |---|---|---|
    | A. `eval/run.py`: closed loop, no ROS | a LeRobot checkpoint folder and a Python with `lerobot` | counting successes |
    | B. `ros_sim.py`: the scene served like the robot | a ROS 2 container, a vlaserve server | testing the real `vla_bin` client |

    **A.** The policy gets only images, joints and the task text.

    ```bash
    HANDOVER_SCENE=room <sim-python> sim/handover/eval/run.py \
      --checkpoint <ft>/runs/<run>/checkpoints/<step>/pretrained_model \
      --name my_policy --condition as_run --policy-python <lerobot-python> --limit 10 --out <out>
    <sim-python> sim/handover/eval/report.py <out>
    ```

    Expected: one JSON and one npz per episode in `<out>/my_policy/as_run/`; the report counts `reach, grasp, lift, handover, in_box, success`. Scenes are seeds 90000-90049.
    A replay of recorded actions (`--replay <episodes>`) or the expert (`--expert`) checks the loop without a policy.

    | Condition (`eval.json`) | Joint lag | Chunk use |
    |---|---|---|
    | `code_default` | 0.67 s | whole chunk, smooth 0.5 |
    | `as_run` | 0.3 s | 10 steps, smooth 0.3, speed cut on |

    A success rate in the sim favours sim-trained models. It says **nothing** about the real robot ([results](../50-train/simulation.md)).

    **B.** Stop `make run` first. Inside the sim container, with ROS sourced:

    ```bash
    ROS_DOMAIN_ID=41 ROS_LOCALHOST_ONLY=1 HANDOVER_SCENE=room \
      python sim/handover/ros_sim.py --port 22021 --seed 90000 --verdict /tmp/verdict.json --scratch /tmp/handover
    # second shell: Arm it, then run the skill (vlaserve serves the model; see train/pipeline)
    curl -s -X POST http://127.0.0.1:22021/arm -H 'Content-Type: application/json' -d '{}'
    ROS_DOMAIN_ID=41 ROS_LOCALHOST_ONLY=1 AIWORKER_SCENE_URL=http://127.0.0.1:22021 python tools/run_vla_bin.py --seconds 30
    ```

    Way B is **not verified** as written: which Python holds both `rclpy` and the sim packages was not checked. `vla_bin` is listed by the dashboard only on the real robot.

=== "Real code"

    ```python linenums="47" title="sim/handover/run.py, lines 47-57 (one episode)"
    --8<-- "sim/handover/run.py:47:57"
    ```

    ```python linenums="121" title="sim/handover/eval/run.py, lines 121-137 (policy rollout)"
    --8<-- "sim/handover/eval/run.py:121:137"
    ```

    ```python linenums="36" title="tools/run_vla_bin.py, lines 36-48 (way B client)"
    --8<-- "tools/run_vla_bin.py:36:48"
    ```

=== "Config"

    Read, not run.

    ```json linenums="10" title="sim/handover/eval/eval.json, lines 10-20 (the two conditions)"
    --8<-- "sim/handover/eval/eval.json:10:20"
    ```

## 8. Add your own scene and object

=== "Idea"

    **In one line:** Copy a scene, add a `pick_*` body with a free joint, load it, run it.

    ![Add a scene](img/sim-new-scene.svg)

    Put it in `sim/scenes/sg2/`. A new file in `sim/scenes/` itself breaks `tests/test_sg2_scene.py`, which pins the three BG2 names; a change of the SG2 bench breaks the test that keeps both benches equal.

    **Step 1. Copy a scene.**

    ```bash
    cp sim/scenes/sg2/workbench_pick_place.xml sim/scenes/sg2/my_scene.xml
    ```

    **Step 2. Add an object** just before the `<camera name="overview" ...>` line. The name starts with `pick_`, the free joint lets it move, and the bench top is at z = 0.72.

    ```xml
    <body name="pick_ball" pos="0.70 -0.05 0.76">
      <freejoint/>
      <geom type="sphere" size="0.03" mass="0.1" material="green_item"/>
    </body>
    ```

    | Rule | Why |
    |---|---|
    | name `pick_*` + `<freejoint/>` | this is how the robot knows it can be lifted |
    | mass under 3 kg | the per-hand rating |
    | `size` of a box is **half** the edge | MuJoCo convention |
    | `material` from `_common.xml` | or define your own |

    **Step 3. Load it.**

    ```bash
    MUJOCO_GL=egl python - <<'EOF'
    import sys; sys.path.insert(0, "sim/scripts")
    import scene_loader as s
    model, data = s.load_scene("sg2/my_scene")
    s.step(model, data, 500)
    print(s.graspable_bodies(model)); print(data.body("pick_ball").xpos)
    EOF
    ```

    Real output of these steps on a throw-away copy:

    ```text
    {'pick_cube': 0.08, 'pick_cylinder': 0.25, 'pick_block': 0.6, 'pick_ball': 0.1}
    ['overview', 'head_cam', 'wrist_l_cam', 'wrist_r_cam']
    pick_ball z after 500 steps: 0.750
    ```

    z = 0.750 is the bench top plus the radius: the ball rests on the bench.

    **Step 4. Run it.**

    ```bash
    make run SIM=mujoco ROS_DISTRO=jazzy SCENE=my_scene
    curl -s http://127.0.0.1:22021/scene     # expected: pick_ball among the items
    ```

    **Step 5. Keep tests green:** `make test`. To add furniture, copy the `workbench` body and change `pos` and `size`. Named places for `place` and the Map tab (`ENV` in `aiworker_robot/configs/tasks.py`) belong to `workbench_pick_place` only.

=== "Real code"

    ```xml linenums="24" title="sim/scenes/sg2/workbench_pick_place.xml, lines 24-36 (graspable items)"
    --8<-- "sim/scenes/sg2/workbench_pick_place.xml:24:36"
    ```

    ```python linenums="125" title="sim/scripts/scene_loader.py, lines 125-132 (graspable_bodies)"
    --8<-- "sim/scripts/scene_loader.py:125:132"
    ```

## 9. Troubleshooting

<!-- no-code: symptom table -->

| Symptom | Cause | Fix |
|---|---|---|
| `robot model missing: run 'make fetch-models'` | model not downloaded | `make fetch-models` |
| `no scene sg2/x in .../sim/scenes` | wrong `SCENE`, or file not in `sg2/` | check the name |
| `scene server environment missing` | environment not installed | `make install SIM=mujoco` |
| `FAILED ...` after `run` | a server did not answer in 30 s | `run/last-run-mujoco.log`, `make logs SIM=mujoco` |
| port busy question | another process holds 21021 or 22021 | stop it yourself, or `make terminate <port>` (stops **anyone's** process on it) |
| `ROS: off (rclpy missing)` | host Python without ROS | use the container, or keep HTTP only |
| `ROS domain 30 is the real robot's` | `ROS_DOMAIN_ID=30` typed for a sim | leave it out, or use another number |
| `ROS: off (not isolated: ...)` | domain 30 or Zenoh variables set | unset them |
| command refused | not armed, or e-stop latched | `/arm`; `/estop/clear` (the latch survives a restart) |
| EGL error when rendering | no GPU driver in this shell | `MUJOCO_GL=osmesa`, or run in the container |
| container cannot read a file | only the folder that holds the repositories is mounted | move it there |

Next: [Isaac](isaac.md), [sim demonstrations](sim-data.md).

## Sources and status

<!-- no-code: sources list -->

| What | Where |
|---|---|
| Files read | `sim/scripts/` (`run_scene.sh`, `scene_loader.py`, `render_scene.py`, `fetch_models.sh`), `sim/scenes/`, `sim/models.yaml`, `sim/handover/`, `mk/mujoco.mk`, `aiworker_robot/real/`, `profile/ffw_sg2.yaml`, `docs/real_robot.md` |
| Run (lab PC, CPU) | the scripted episode, the scene listing, the new-scene check |
| **Not run** | every `make`, `docker` and `curl` command; way B of section 7; `pick` and `place` end to end |
