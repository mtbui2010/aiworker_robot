# Commands

Run `make help` for the list. Nothing here needs sudo. Docker and ROS steps are written but "not run" on a machine without them.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `SIM` | empty = real robot | `mujoco` or `issac`; no SIM with run/terminate/status/logs = the real robot (no launcher yet: refused) (`issac` needs `mk/issac.mk`, else "SIM=issac not available") |
| `ROS_DISTRO` | `humble` | `humble` or `jazzy`; read from `sim/docker/ros/<ROS_DISTRO>.env` (domain id, port, pins) |
| `ROBOT` | `ffw_bg2` | must have `profile/<ROBOT>.yaml` |
| `SCENE` | `workbench_pick_place` | scene started by `sim/scripts/run_scene.sh` |
| `PORT`, `ROS_ID` | from the release file | `PORT`: the robot_agent API, from robot_body's registry by the SIM mode (mujoco 8211, issac 8212, the same for humble and jazzy; real robot 8210, no launcher yet); `ROS_ID`: humble 51, jazzy 52. `PORT=` on the command line wins |
| `SCENE_PORT` | from the release file | the MuJoCo scene server behind the API: humble 9011, jazzy 9012 |
| `DOCKER` | `docker` | tests set `DOCKER=echo` so no container is touched |

`make run`, `terminate`, `status` and `logs` WITHOUT `SIM` mean the real robot. This repo has no real-robot launcher yet, so they stop with "real robot: no launcher wired yet (needs robot_body HardwareBackend transport); use SIM=<mujoco|issac> or make sim" and a non-zero exit, before any docker call or port. The simulator runs only with `SIM=mujoco|issac` or `make sim`, `make sim-terminate`, `make sim-status`, `make sim-logs` (= the same with `SIM=mujoco`; `SIM=issac` can still be added). `ROS_DISTRO` no longer implies `SIM=mujoco` (it used to when named together with run/terminate/status/logs): name the SIM.
A wrong `SIM`, `ROS_DISTRO` or `ROBOT` stops with a message that lists the valid values (`unknown SIM=x: valid: mujoco issac`).
The dispatch is thin: the `Makefile` sets `SIM_DEFAULT=mujoco` and `SIM_OWN_MODES=mujoco issac` (their `run-<mode>` targets stay in `mk/mujoco.mk`, `mk/issac.mk`; `mk/common.mk` has `ROBOT`, `SIM_MODES`) and includes robot_body's `mk/robot.mk` (robot_body `docs/makefile.md`). `REAL_RUN` etc. stay unset until a real launcher exists.

## Targets

- `install`: creates `.venv` (own virtual environment) and installs the package into it.
  To install into a python you already have (same words as kcare_robot): `make install USE_CURRENT=1` (the `python3` on PATH,
  nothing is created, pip is not upgraded) or `make install PYTHON=/path/bin/python` (that interpreter; implies `USE_CURRENT=1`).
  The conda BASE env and the system python (`/usr/bin`, `/bin`) are refused unless `FORCE=1`; a missing interpreter is refused too.
  With `SIM=mujoco|issac` (and `USE_CURRENT=1` or `PYTHON=`) the robot packages AND that sim's packages go into that python: no container,
  image, venv or docker command. `sim/scripts/install_pkgs.sh <robot|mujoco|issac> <python>` holds the package lists (robot = the API packages
  of `setup_api.sh` plus `aiworker_code.pth` linking `robot_agent`, `embodiplan`, `aiworker_robot` from the folder next to this checkout, or
  `AIWORKER_CODE`; mujoco = the packages of `Dockerfile.sim`, pins from `sim/docker/ros/<ROS_DISTRO>.env`; `DRY_RUN=1` only prints the pip lines).
  Isaac Lab goes into the current python only with `ISSAC_SPEC=<exact pip spec>` (never guessed), a python of the version `ISSAC_PYTHON`, and an
  isolated venv (no system site packages); otherwise it is refused with the reason. Without SIM only the robot packages are installed.
- `build-mujoco`: base image `aiworker-base:<distro>`, sim image `aiworker-sim:<distro>`, data folder, container `aiworker_sim_<distro>`. Existing parts are kept; `REBUILD=1` rebuilds images.
- `run`: runs `terminate` first, then `ensure-mujoco` (builds only what is missing: the images and the container; the first run downloads the ROS image and installs packages, so it is slow and needs the network), also sets up the API venv in the container if it is missing (`setup_api.sh`: pip, needs the network once), then starts the scene server (`SCENE_PORT`) and the API (`PORT`) inside the container (`bash scripts/run_scene.sh start`). It also downloads the ROBOTIS robot model once (`make fetch-models`: about 85 MB, git and the network needed, into the git-ignored `sim/third_party`); `FETCH_MODELS=0` skips that. `AUTO_INSTALL=0` skips the build step and only checks that the container exists. Needs `SIM=mujoco` (or `make sim`); same behaviour as `make run SIM=mujoco` in kcare_sim.
- `setup-api`: makes or completes the API venv `/sim/.aiworker_venv` in the container (`sim/scripts/setup_api.sh setup`): pip installs what robot_agent needs and links `robot_agent`, `embodiplan` and `aiworker_robot` from `/aiworker_parent` with a `.pth` file (no `pip install -e`, nothing is written into the repos).
- `terminate`: stops only the scene server and the API that `make run SIM=mujoco` started (`run_scene.sh stop`, by their own pid files `out/scene_<port>.pid` and `out/api_<port>.pid`); the container stays, and no process is killed by name.
- `status`, `logs`: ask the scene script in the container.
- A port (`PORT`, `SCENE_PORT`) already held by a process that is not ours makes `run_scene.sh start` refuse (non-zero, nothing half-started); the stranger is never touched. `terminate SIM=issac` with no container is not an error.
- Shared part (robot_body `mk/robot.mk`, which includes `mk/sim_guard.mk`; needs `ROBOT_BODY_DIR` until robot_body is merged; `make help`, `install` and `test` work without it; the tests that need it skip with a note, `make ci` fails): `terminate`, `status` and `logs` (MuJoCo) call robot_body's `mk/sim_guard.mk` (`SIM_GUARDED`: run the action only when the container runs). `ROBOT_BODY_DIR` (a HOST path) names the folder that holds the package `robot_body`; if unset it is found through `PYTHONPATH`/an install, else `../robot_body`. Their `make -n` output is unchanged: `tests/data/sim_ctl_dryrun.txt` is the output recorded before the move, `tests/test_sim_ctl_shared.py` diffs it (0 differences).
- `test`, `ci`: unit tests (no docker, no ROS). `ci` is `test`.

## Check without docker

`make -n run SIM=mujoco ROS_DISTRO=jazzy DOCKER=echo` prints what would run: container `aiworker_sim_jazzy`, API port 8211 (the mujoco port, shared with humble) and scene port 9012. `tests/test_makefile.py` does this. Not run: the real container build and `setup_api.sh` (they need docker and the network); `tests/test_run_scripts.py` runs both scripts against fake servers.
