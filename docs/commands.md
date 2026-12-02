# Commands

Run `make help` for the list. Nothing here needs sudo. Docker and ROS steps are written but "not run" on a machine without them.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `SIM` | `mujoco` | `mujoco` or `issac` (`issac` needs `mk/issac.mk`, else "SIM=issac not available") |
| `ROS_DISTRO` | `humble` | `humble` or `jazzy`; read from `sim/docker/ros/<ROS_DISTRO>.env` (domain id, port, pins) |
| `ROBOT` | `ffw_bg2` | must have `profile/<ROBOT>.yaml` |
| `SCENE` | `workbench_pick_place` | scene started by `sim/scripts/run_scene.sh` |
| `PORT`, `ROS_ID` | from the release file | humble: 8011 / 51, jazzy: 8012 / 52 |
| `DOCKER` | `docker` | tests set `DOCKER=echo` so no container is touched |

Naming `ROS_DISTRO` on the command line with `run`, `terminate`, `status` or `logs` implies `SIM=mujoco`.
A wrong `SIM`, `ROS_DISTRO` or `ROBOT` stops with a message that lists the valid values.

## Targets

- `install`: creates `.venv` (own virtual environment) and installs the package into it.
- `build-mujoco`: base image `aiworker-base:<distro>`, sim image `aiworker-sim:<distro>`, data folder, container `aiworker_sim_<distro>`. Existing parts are kept; `REBUILD=1` rebuilds images.
- `run`: runs `terminate` first, then `ensure-mujoco` (builds only what is missing: the images and the container; the first run downloads the ROS image and installs packages, so it is slow and needs the network), then starts the scene inside the container (`bash scripts/run_scene.sh start`). It also downloads the ROBOTIS robot model once (`make fetch-models`: about 85 MB, git and the network needed, into the git-ignored `sim/third_party`); `FETCH_MODELS=0` skips that. `AUTO_INSTALL=0` skips the build step and only checks that the container exists. Same behaviour as `make run SIM=mujoco` in kcare_sim.
- `terminate`: stops only the scene that `make run` started (`run_scene.sh stop`, by its own pid file); the container stays, and no process is killed by name.
- `status`, `logs`: ask the scene script in the container.
- `test`, `ci`: unit tests (no docker, no ROS). `ci` is `test`.

## Check without docker

`make -n run ROS_DISTRO=jazzy DOCKER=echo` prints what would run: container `aiworker_sim_jazzy`, port 8012. `tests/test_makefile.py` does this.
