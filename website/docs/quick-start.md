# Quick start

The simulator runs in a container with docker. This site was built on a machine without docker, so the real run is **not run** (2026-12-03). What was run is the dry run (`make -n` with `DOCKER=echo`), which prints the commands and touches nothing (`docs/commands.md:41-43`).

## The command

```bash
make run SIM=mujoco ROS_DISTRO=humble
```

What it does, in order (`docs/commands.md:34`): stops an older run, makes the container `aiworker_humble` and two venvs if they are missing (the first run builds an image and runs pip, so it is slow and needs the network), downloads the ROBOTIS robot model once (about 85 MB, `FETCH_MODELS=0` skips it), then starts the scene server and the API inside the container.

!!! danger "`make run` without `SIM` means the real robot"
    It is refused. The real run of this repo has no launcher yet (`docs/commands.md:17`). `ROS_DISTRO` alone does not start a sim any more. Output of `make run` on 2026-12-03, nothing was touched:

    ```
    Makefile:31: the real robot's API port will be 8210 (robot_body ports, slot 1, every distro)
    robot_body/mk/robot.mk:43: *** real robot: no launcher wired yet (needs robot_body HardwareBackend transport); use SIM=<mujoco|issac> or make sim.  Stop.
    ```

`make sim` is the short form of `SIM=mujoco`; `make sim-terminate`, `sim-status`, `sim-logs` go with it.

## Dry run (real output, 2026-12-03)

Command: `ROBOT_BODY_DIR=<robot_body checkout> make -n run SIM=mujoco ROS_DISTRO=humble DOCKER=echo`. The last lines:

```
echo "[ensure-mujoco] ready: image aiworker:humble, container aiworker_humble"
echo exec -w /sim -e SCENE=workbench_pick_place -e ROBOT=ffw_bg2 -e PORT=8211 -e SCENE_PORT=9011 -e ROS_DISTRO=humble -e ROS_DOMAIN_ID=51 aiworker_humble bash scripts/run_scene.sh start
```

Read it: the scene is `workbench_pick_place` by default (`SCENE=` changes it), the API port is 8211, the scene server port is 9011, the ROS domain is 51. With `ROS_DISTRO=jazzy` the dry run gives `PORT=8211` and scene port 9012.

## The ports

| What | Port | Where it comes from |
|---|---|---|
| real robot API | 8210 | refused for now |
| sim API, `SIM=mujoco` | 8211 | both humble and jazzy |
| sim API, `SIM=issac` | 8212 | Isaac is UNVERIFIED, see [Containers and Isaac](containers.md) |
| scene server | 9011 humble, 9012 jazzy | `sim/docker/ros/<distro>.env` |
| ROS domain | 51 humble, 52 jazzy | same file |

The formula is the `robot_body` port registry; this robot is slot 1 (`profile/ffw_bg2.yaml:427-431`). Real output of `python -m robot_body.ports show --slot 1 --distro humble` on 2026-12-03:

```
real=8210 api=8211 proof=8111 scene=9011 ros_domain=51 proof_domain=61
```

## Open it in robotapp

1. Start `make run SIM=mujoco ROS_DISTRO=humble` (not run here).
2. In `robotapp`, add the robot `http://localhost:8211` (`docs/api.md:15`).
3. You should see 2 skills and 4 camera streams. Not checked here: the robotapp screens.

Without docker you can start the two servers by hand (`docs/api.md:50-57`, "what was tested" in the repo doc):

```bash
SCENE=workbench_pick_place PORT=19011 API_HOST=127.0.0.1 python sim/scripts/scene_server.py
python -m aiworker_robot.serve --port 18011 --scene-port 19011 --run-dir /tmp/aiworker_api
curl 127.0.0.1:18011/skills ; curl 127.0.0.1:18011/connects
```

Stop the sim with `make terminate SIM=mujoco`: it stops only the two servers it started, by their own pid files, and keeps the container (`docs/commands.md:35`).

## Tests

`make test` runs the unit tests with no docker and no ROS. `make ci` is the same. The tests that need `robot_body` skip unless `ROBOT_BODY_DIR` is set (`CLAUDE.md:5`). Not run for this site.
