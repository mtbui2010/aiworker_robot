# Quick start

The simulator runs in a container with docker. For this site the real run is **not run** (2026-12-03). What was run is the dry run (`make -n` with `DOCKER=echo`), which prints the commands and touches nothing.

!!! note "Newer than GitHub"
    This page describes the local `main` branch. Motion on by default and the `RUNNING` / `FAILED` summary line are not yet on GitHub, and need `robot_body` changes that are not yet on GitHub either.

## The command

```bash
make run SIM=mujoco ROS_DISTRO=humble
```

What it does, in order (`docs/commands.md`):

1. Stops an older run of its own.
2. Downloads the ROBOTIS robot model once (about 85 MB; `FETCH_MODELS=0` skips it).
3. Makes the container `aiworker_humble` and two venvs if they are missing. The first run builds an image and runs pip, so it is slow and needs the network.
4. Checks that the two ports are free. If a stranger holds one, it lists it and asks before stopping it.
5. Starts the scene server and the API inside the container.
6. Prints one last line with the verdict.

**Motion is on by default.** The robot can be moved, so both servers listen on this computer only (`127.0.0.1`). A dashboard on another machine cannot reach them. To change that:

- `MOTION=0` gives the background scene only: no moves, and the servers listen on the network.
- `API_HOST=<address>` opens the API (never the scene server). It counts only on the `make` line or in `env.local.mk`. There is no authentication.

## The last line

`make run` ends with `RUNNING` or `FAILED` (`docs/commands.md`, "The last line of `make run`"). `RUNNING` is printed only after the API's `/skills` and the scene server's `/health` answer. The whole output is kept in `run/last-run-mujoco.log`. `RUN_VERDICT=0` switches this off. No sample line is shown here because no run was made.

!!! danger "`make run` without `SIM` means the real robot"
    It is refused. This repo has no real-robot launcher yet. `ROS_DISTRO` alone does not start a sim. Output of the dry run `make -n run` on 2026-12-03 (paths shortened):

    ```
    Makefile:36: the real robot's API port will be 8210 (robot_body ports, slot 1, every distro)
    robot_body/mk/robot.mk:57: *** real robot: no launcher wired yet (needs robot_body HardwareBackend transport); use SIM=<mujoco|issac> or make sim.  Stop.
    ```

`make sim` is the short form of `make run SIM=mujoco`; `make sim-status` and `make sim-logs` go with it.

## Dry run (real output, 2026-12-03)

Command: `ROBOT_BODY_DIR=<robot_body checkout> make -n run SIM=mujoco ROS_DISTRO=humble DOCKER=echo`. The last two lines (the checkout path is shortened to `<robot_body>`):

```
for p in 9011 8211; do env PYTHONPATH=<robot_body> python3 -m robot_body.ports.owner kill --ask --port $p || { echo "port $p is held by another process: the scene and the API not started (that process is left alone)" >&2; exit 1; }; done
echo exec -w /sim -e SCENE=workbench_pick_place -e ROBOT=ffw_bg2 -e PORT=8211 -e SCENE_PORT=9011 -e ROS_DISTRO=humble -e ROS_DOMAIN_ID=51 -e MOTION=1 aiworker_humble bash scripts/run_scene.sh start
```

Read it: the scene is `workbench_pick_place` by default (`SCENE=` changes it), the API port is 8211, the scene server port is 9011, the ROS domain is 51, motion is on. With `ROS_DISTRO=jazzy` the scene port is 9012 and the domain 52.

## The ports

| What | Port | Where it comes from |
|---|---|---|
| real robot API | 8210 | refused for now |
| sim API, `SIM=mujoco` | 8211 | both humble and jazzy |
| `SIM=issac` | 8212 reserved | the Isaac view has no API and listens on nothing |
| scene server | 9011 humble, 9012 jazzy | `sim/docker/ros/<distro>.env` |
| ROS domain | 51 humble, 52 jazzy | same file |

The formula is the `robot_body` port registry; this robot is slot 1 (`profile/ffw_bg2.yaml`, `ports`). Real output of `python -m robot_body.ports show --slot 1 --distro humble` on 2026-12-03:

```
real=8210 api=8211 proof=8111 scene=9011 ros_domain=51 proof_domain=61
```

## Open it in robotapp

1. Start `make run SIM=mujoco ROS_DISTRO=humble` (not run here).
2. In `robotapp`, add the robot `http://localhost:8211`.
3. You should see 16 skills, 4 camera streams and the [shortcut buttons](api.md#buttons). Not checked here: the robotapp screens.

Without docker you can start the two servers by hand ("what was tested" in `docs/api.md`). Here `MOTION=1` must be given, because only `make run` turns it on by itself. The first command needs a python with mujoco and `robot_body` on the path, the second one with `robot_agent`:

```bash
MOTION=1 SCENE=workbench_pick_place PORT=19011 python sim/scripts/scene_server.py
python -m aiworker_robot.serve --port 18011 --scene-port 19011 --run-dir /tmp/aiworker_api
curl 127.0.0.1:18011/skills ; curl 127.0.0.1:18011/connects
```

## Stop

```bash
make terminate-mujoco         # stops only what we started; ROS_DISTRO=jazzy if you ran jazzy
```

`make terminate <port>` is the other way (for example `make terminate 8211 9011`): it needs port numbers and ignores `SIM`.

!!! danger "It stops whatever listens there"
    `make terminate <port>` does not check that the process belongs to this repo. Any process of yours on that port is stopped.

`make sim` and `make run` restart their own previous run by themselves, and the container is kept.

## Tests

`make test` runs the unit tests with no docker and no ROS. Tests that need `robot_body` skip when it is not found. `make ci` makes a missing `robot_body` a failure instead. Not run for this site.
