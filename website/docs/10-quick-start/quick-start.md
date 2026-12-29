---
verified_at:
  repo: 9602372
---
# Quick start

**Level: Use.** For a first run of the simulator. You need docker (your user in the `docker` group), and `robot_body`, `robot_agent` and `embodiplan` next to this repo (`README.md`).

**In one sentence:** one `make` line starts the SG2 simulator and its API in a container.

![What make run does](../assets/img/start-run.svg)

For this site the real run is **not run** (2026-12-03). What was run is the dry run (`make -n` with `DOCKER=echo`, 2026-12-29), which prints the commands and touches nothing.

## The command

=== "Idea"

    **In one line:** `SIM=mujoco` picks the simulator; the robot is the SG2 unless you say `ROBOT=ffw_bg2`.

    ```bash
    make run SIM=mujoco ROS_DISTRO=humble
    ```

    ![What make run does](../assets/img/start-run.svg)

    What it does, in order (`docs/commands.md`):

    | Step | What |
    |---|---|
    | 1 | Stops an older run of its own |
    | 2 | Downloads the ROBOTIS robot model once (`FETCH_MODELS=0` skips it) |
    | 3 | Makes the container `aiworker_humble` and two venvs if missing; the first run builds an image and runs pip, so it is slow and needs the network |
    | 4 | Checks that the two ports are free; if a stranger holds one, it lists it and asks before stopping it |
    | 5 | Starts the scene server and the API inside the container |
    | 6 | Prints one last line with the verdict |

    **Motion is on by default**, so both servers listen on this computer only (`127.0.0.1`). A dashboard on another machine cannot reach them. The SG2 motion service starts **DISARMED**: arm it with `robot_arm` before a move.

    | Option | Effect |
    |---|---|
    | `ROBOT=ffw_bg2` | the BG2 sim (same ports: never both at once) |
    | `MOTION=0` | background scene only: no moves, and the servers listen on the network |
    | `ROS_DOMAIN_ID=<n>` | the container's ROS domain, typed on the `make` line. A sim never takes the shell's value and refuses 30. The MuJoCo topics stay on 41 |
    | `API_HOST=<address>` | opens the API (never the scene server); counts only on the `make` line or in `env.local.mk`; there is no authentication |

=== "Real code"

    ```bash linenums="27" title="sim/scripts/run_scene.sh, lines 27-28 (defaults)"
    --8<-- "sim/scripts/run_scene.sh:27:28"
    ```

    ```bash linenums="179" title="sim/scripts/run_scene.sh, lines 179-195 (start)"
    --8<-- "sim/scripts/run_scene.sh:179:195"
    ```

    ```make linenums="81" title="mk/mujoco.mk, lines 81-84 (motion)"
    --8<-- "mk/mujoco.mk:81:84"
    ```

## The last line

=== "Idea"

    **In one line:** `make run` ends with `RUNNING` or `FAILED`.

    <!-- no-diagram: one verdict line -->

    | Point | Meaning |
    |---|---|
    | `RUNNING` | printed only after the API's `/skills` and the scene server's `/health` answer (`docs/commands.md`) |
    | Full output | kept in `run/last-run-mujoco.log` |
    | `RUN_VERDICT=0` | switches the verdict off |
    | Sample line | not shown: no run was made |

    !!! danger "`make run` without `SIM` means the real robot"
        It starts the real motion service (port 22020, DISARMED) and the API (21020) in the container `aiworker_jazzy`, for the FFW-SG2 over rmw_zenoh. These are two processes (`AIWORKER_MOTION=http`, the default). It moves nothing by itself. A dead or hung API does **not** stop or disarm the motion service (there is no heartbeat): use `Disarm`, then `make terminate 21020 22020`. Read `docs/real_robot.md` first (network, one controller at a time, what is not verified). `ROS_DISTRO` alone does not start a sim.

    `make sim` is the short form of `make run SIM=mujoco`; `make sim-status` and `make sim-logs` go with it.

=== "Real code"

    ```make linenums="95" title="mk/mujoco.mk, lines 95-104 (RUN_SPEC_mujoco)"
    --8<-- "mk/mujoco.mk:95:104"
    ```

## Dry run (real output, 2026-12-29)

=== "Idea"

    **In one line:** `make -n` prints the commands without touching anything.

    <!-- no-diagram: a captured command output -->

    ```bash
    ROBOT_BODY_DIR=<robot_body checkout> make -n run SIM=mujoco ROS_DISTRO=humble DOCKER=echo
    ```

    The last two lines. Long path settings are cut to `...`; `<workdir>` is the folder that holds the repositories:

    ```
    for p in 22021 21021; do env PYTHONPATH="<workdir>/robot_body:<workdir>/aiworker_robot" python3 -m robot_body.ports.owner kill --ask --port $p || { echo "port $p is held by another process: aiworker mujoco not started (that process is left alone)" >&2; exit 1; }; done
    echo exec -w ... -e SCENE=workbench_pick_place -e ROBOT=ffw_sg2 -e PORT=21021 -e SCENE_PORT=22021 -e ROS_DISTRO=humble -e ROS_DOMAIN_ID=51 -e MOTION=1 aiworker_humble bash sim/scripts/run_scene.sh start
    ```

    | Value | Meaning |
    |---|---|
    | `SCENE=workbench_pick_place` | the default scene (`SCENE=` changes it) |
    | 21021, 22021 | API port, scene server port |
    | `ROS_DOMAIN_ID=51` | with `ROS_DISTRO=jazzy` the scene port stays 22021 and the domain is 52 |
    | `MOTION=1` | motion is on |

=== "Real code"

    ```make linenums="7" title="mk/mujoco.mk, lines 7-9 (SCENE_ENV)"
    --8<-- "mk/mujoco.mk:7:9"
    ```

## The ports

=== "Idea"

    **In one line:** this robot is slot 1 of the `robot_body` port registry.

    <!-- no-diagram: a port table -->

    | What | Port | Where it comes from |
    |---|---|---|
    | real robot API | 21020 | robot_body ports; the real motion service behind it is 22020 (`docs/real_robot.md`) |
    | sim API, `SIM=mujoco` | 21021 | both humble and jazzy |
    | `SIM=issac` | 21022 | stop with `make terminate-issac` |
    | scene server | 22021 mujoco, 22022 issac | robot_body's registry, by mode |
    | ROS domain (container, scene) | 51 humble, 52 jazzy | same file |
    | ROS domain (sim rclpy nodes) | 41 | 40 + slot |
    | ROS domain, real robot | 30 | `ROS_DOMAIN_ID=<n>`, typed or from the shell |

    SG2 and BG2 share these ports and domains: never run both together.

    Real output of `python -m robot_body.ports show --slot 1 --distro humble` on 2026-12-29:

    ```
    real=21020 api=21021 proof=24020 scene=22021 ros_domain=51 proof_domain=61
    ```

=== "Real code"

    ```bash linenums="101" title="sim/scripts/run_scene.sh, lines 101-104 (profile and scene per robot)"
    --8<-- "sim/scripts/run_scene.sh:101:104"
    ```

    Settings of the humble release (read, not run):

    ```bash linenums="6" title="sim/docker/ros/humble.env, lines 6-19"
    --8<-- "sim/docker/ros/humble.env:6:19"
    ```

## Open it in robotapp

=== "Idea"

    **In one line:** add the API address in `robotapp`.

    <!-- no-diagram: three steps -->

    1. Start `make run SIM=mujoco ROS_DISTRO=humble` (not run here).
    2. In `robotapp`, add the robot `http://localhost:21021`.
    3. You should see the skills, the camera streams and the [shortcut buttons](../80-reference/api.md#shortcut-buttons). Not checked here: the robotapp screens.

    Without docker you can start the two servers by hand ("what was tested" in `docs/api.md`, this is the BG2 scene server). Here `MOTION=1` must be given, because only `make run` turns it on by itself. The first command needs a python with mujoco and `robot_body` on the path, the second one with `robot_agent`:

    ```bash
    MOTION=1 SCENE=workbench_pick_place PORT=19011 python sim/scripts/scene_server.py
    python -m aiworker_robot.serve --port 18011 --scene-port 19011 --run-dir /tmp/aiworker_api
    curl 127.0.0.1:18011/skills ; curl 127.0.0.1:18011/connects
    ```

=== "Real code"

    ```python linenums="141" title="aiworker_robot/serve.py, lines 141-166 (main)"
    --8<-- "aiworker_robot/serve.py:141:166"
    ```

## Stop

=== "Idea"

    **In one line:** stop only what you started.

    <!-- no-diagram: two commands -->

    ```bash
    make terminate-mujoco         # stops only what we started; ROS_DISTRO=jazzy if you ran jazzy
    ```

    `make terminate <port>` is the other way (for example `make terminate 21021 22021`): it needs port numbers and ignores `SIM`.

    !!! danger "It stops whatever listens there"
        `make terminate <port>` does not check that the process belongs to this repo. Any process of yours on that port is stopped.

    `make sim` and `make run` restart their own previous run by themselves, and the container is kept.

=== "Real code"

    ```bash linenums="210" title="sim/scripts/run_scene.sh, lines 210-218 (stop)"
    --8<-- "sim/scripts/run_scene.sh:210:218"
    ```

## Tests

=== "Idea"

    **In one line:** unit tests need no docker and no ROS.

    <!-- no-diagram: two commands -->

    | Command | Missing `robot_body` |
    |---|---|
    | `make test` | tests that need it skip |
    | `make ci` | a failure |

    Not run for this site.

=== "Real code"

    ```make linenums="99" title="Makefile, lines 99-107 (test)"
    --8<-- "Makefile:99:107"
    ```

    ```make linenums="123" title="Makefile, lines 123-124 (ci)"
    --8<-- "Makefile:123:124"
    ```

## Sources and status

<!-- no-code: sources list -->

| Read | For |
|---|---|
| `README.md`, `Makefile`, `mk/mujoco.mk`, `sim/scripts/run_scene.sh`, `sim/docker/ros/humble.env` | commands, defaults, ports |
| `docs/commands.md`, `docs/api.md`, `docs/real_robot.md` | behaviour and warnings |

**Not run:** `make run`, `make test`, docker, ROS, MuJoCo, robotapp. The dry run and the port output are from 2026-12-29.
