# Commands

Run `make help` for the list. Nothing here needs sudo. Docker and ROS steps are written but "not run" on a machine without them.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `SIM` | empty = real robot | `mujoco` or `issac`; no SIM with run/status/logs = the real robot FFW-SG2 (`mk/real.mk`, `docs/real_robot.md`) (`issac` needs `mk/issac.mk`, else "SIM=issac not available") |
| `ROS_DISTRO` | `humble` | `humble` or `jazzy`; read from `sim/docker/ros/<ROS_DISTRO>.env` (domain id, port, pins) |
| `ROBOT` | `ffw_sg2` (the SG2); `SIM=issac`: `ffw_bg2` | a variant `variants/<ROBOT>.yaml`: `ffw_sg2` (default) or `ffw_bg2`; a skeleton (`ffw_sg2_pi05`, `ffw_sh5`) is refused with `FAILED`. The default of `robot.yaml` (`default_variant`), `AIWORKER_PROFILE` (`skills/_robot_data.py`) and `run_scene.sh` is the SG2 too. See "The two robots" below |
| `SCENE` | `workbench_pick_place` | scene started by `sim/scripts/run_scene.sh` |
| `PORT`, `ROS_DOMAIN_ID` | from the release file (real robot: domain 30) | `PORT`: the robot_agent API, from robot_body's registry by the SIM mode (mujoco 21021, issac 21022, the same for humble and jazzy; real robot 21020). `ROS_DOMAIN_ID`: a sim takes it from the make line only and refuses 30; the real robot also takes it from the shell. `ROS_ID`: humble 51, jazzy 52. `PORT=` on the command line wins |
| `SCENE_PORT` | from robot_body's registry, by the SIM mode | the MuJoCo scene server behind the API: mujoco 22021, issac 22022 |
| `DOCKER` | `docker` | tests set `DOCKER=echo` so no container is touched |

`make run`, `status` and `logs` WITHOUT `SIM` mean the real robot. They run in the container `aiworker_jazzy` (the AI Worker is ROS 2 Jazzy; another `ROS_DISTRO` stops with a message) through `sim/scripts/run_real.sh`: `make run` stops our own earlier pair (pid files), checks ports 21020 and 22020, starts the real motion service on loopback 22020 (DISARMED), then the API (21020, `AIWORKER_PROFILE=ffw_sg2`) with `AIWORKER_SCENE_URL` pointing at it (`AIWORKER_MOTION=inproc`: one process, the service inside the API) with `RMW_IMPLEMENTATION=rmw_zenoh_cpp`, `ROS_DOMAIN_ID=30` and the Zenoh client of the router `tcp/192.168.6.2:7447` (`REAL_*` keys of `sim/docker/ros/jazzy.env`, source in the file; `REAL_ZENOH_ENDPOINT=`, `REAL_DOMAIN_ID=`, `REAL_PROFILE=`, `REAL_SERVICE_PORT=` override). It installs and builds nothing and sends no command; a container that is not running is reported with `make container-up`. `make status` shows the server(s) and the safety state, `make logs` the log(s). How to bring the robot up, the one-at-a-time rule and what is not verified: `docs/real_robot.md`. The simulator runs only with `SIM=mujoco|issac` or `make sim`, `make sim-status`, `make sim-logs` (= the same with `SIM=mujoco`; `SIM=issac` can still be added). `ROS_DISTRO` no longer implies `SIM=mujoco` (it used to when named together with run/status/logs): name the SIM.
A wrong `SIM`, `ROS_DISTRO` or `ROBOT` stops with a message that lists the valid values (`unknown SIM=x: valid: mujoco issac`).
The dispatch is thin: the `Makefile` sets `SIM_DEFAULT=mujoco` and `SIM_FLOW_MODES=mujoco issac` (robot_body's shared run flow; this repo's hooks are in `mk/mujoco.mk`, `mk/issac.mk`; `mk/common.mk` has `ROBOT`, `SIM_MODES`) and includes robot_body's `mk/robot.mk` (robot_body `docs/makefile.md`). `REAL_RUN`, `REAL_STATUS`, `REAL_LOGS` are in `mk/real.mk` (the real robot).

## Targets

- `sim-sg2`: the SG2 in MuJoCo on this host, no docker (`PY=<a python with mujoco>`, the robot model fetched; `SG2_PORT` 9013, `SG2_SCENE`
  `sg2/workbench_pick_place`): `python -m aiworker_robot.real --link mujoco`, the ONE motion service of the real robot on the sim link.
  DISARMED, loopback only, same `/command`, `/state`, `/arm`, `/stop` and safety layer; plus `/scene`, `/rgbd`, `/snapshot.png` and
  `/camera/<name>.png` from the simulated world, and the base: `POST /base/move`, `POST /base/stop`, `GET /base/state`, `GET /scan`
  (a kinematic body with a fake lidar; needs Arm, 0.1 m/s and 0.2 rad/s caps, lidar stop at 0.4 m; `docs/real_robot.md`, "The base";
  `python -m aiworker_robot.real --link mujoco --odom-noise 0.05` makes the odometry drift).
  It publishes the robot's ROS topics by default (job C2; `ROS=0` or `--ros 0` turns it off; the host
  has no rclpy, so it says `ROS: off (rclpy missing)` there): `docs/real_robot.md`, "The SG2 sim publishes ROS". In the container:
  `make run SIM=mujoco ROBOT=ffw_sg2 ROS_DISTRO=jazzy [ROS=0]` starts the same service (instead of the BG2 scene server) and the API as location `sg2_sim`, in the
  sim's own ROS domain 40 + slot (41), loopback, no Zenoh; the RUNNING line ends its note with `ROS: on domain 41` or `ROS: off (reason)`.

- `install`: ensures the container `aiworker_<distro>` (builds the image `aiworker:<distro>` and creates the container when missing), then makes `aiworker_venv` inside it (`/venv/aiworker_venv`: the robot software and the sim API). `make install SIM=mujoco` makes the container first, then `mujoco_venv` (and `aiworker_venv` when absent); `SIM=issac` the same with `issac_venv` (`ISSAC_SPEC` etc.: command line, else the defaults of `jazzy.env`; humble needs an explicit `ISSAC_SPEC`). The other sim's venv is never touched. Details: `docs/containers.md`.
  To install into a python you already have (same words as kcare_robot): `make install USE_CURRENT=1` (the `python3` on PATH,
  nothing is created, no container, pip is not upgraded) or `make install PYTHON=/path/bin/python` (that interpreter; implies `USE_CURRENT=1`).
  The conda BASE env and the system python (`/usr/bin`, `/bin`) are refused unless `FORCE=1`; a missing interpreter is refused too.
  With `SIM=mujoco|issac` (and `USE_CURRENT=1` or `PYTHON=`) the robot packages AND that sim's packages go into that python: no container,
  image, venv or docker command. The robot list (`sim/requirements/robot.txt`) goes in with robot_body's
  `mk/sh/pip_into.sh`, then `sim/scripts/install_pkgs.sh link` writes `aiworker_code.pth` (links `robot_agent`,
  `embodiplan`, `aiworker_robot`, `robot_body` from the folder next to this checkout, or `AIWORKER_CODE`); `SIM=mujoco` adds
  `install_pkgs.sh mujoco` (`sim/requirements/mujoco.txt`); `DRY_RUN=1` only prints.
  `SIM=issac` uses robot_body's `mk/isaac/setup_issac.sh into`: the shared pins (jazzy; elsewhere give `ISSAC_SPEC`),
  a python of the version `ISSAC_PYTHON` in an isolated venv (no system site packages), otherwise refused with the
  reason. Without SIM only the robot packages are installed.
- `build-mujoco`, `build-issac`: the same as `make install SIM=mujoco` / `SIM=issac` (kept as the old names).
- `run`: first stops the previous one with its own internal `terminate-mujoco` (pid files only, never a foreign listener; not the `terminate` goal), then `ensure-mujoco` (the container and both venvs, made only when missing: the first run builds the image and runs pip, so it is slow and needs the network), then starts the scene server (`SCENE_PORT`, with `mujoco_venv`) and the API (`PORT`, with `aiworker_venv`) inside the container (`bash scripts/run_scene.sh start`). It also downloads the ROBOTIS robot model once (`make fetch-models`: about 85 MB, git and the network needed, into the git-ignored `sim/third_party`); `FETCH_MODELS=0` skips that. `AUTO_INSTALL=0` skips the container step and only checks that the container exists. Needs `SIM=mujoco` (or `make sim`).
- `terminate <port>` (robot_body, the same for every robot, mode and distro; `PORT=<n>` also works): stops WHATEVER listens on that TCP port on this host, real robot or sim; `SIM` and `ROS_DISTRO` are ignored; several ports are allowed. The port is required (no default): `make terminate` alone prints a usage line and exits 2, nothing is stopped. By the owner's decision it does NOT check that the process is ours: any listener of that port the host user may signal is stopped (SIGTERM, then SIGKILL after 5 s). Ports of this repo: real API 21020 and the real motion service 22020 (`make terminate 21020 22020`), mujoco API 21021; issac API 21022 (`make run SIM=issac`; the internal `make terminate-issac` stops its two servers and the one-shot view by their pid files); the scene server (MuJoCo or Isaac) is a separate listener: 22021 mujoco, 22022 issac. `make run SIM=mujoco` starts TWO servers: stop both with `make terminate-mujoco`, the line `run` prints (pid files `sim/out/scene_<port>.pid` and `sim/out/api_<port>_<distro>.pid`, per distro since humble and jazzy share the folder; the container stays). `make terminate 21021 22021` also stops them, and anyone else's process on those ports. `terminate-mujoco` and `terminate-issac` are what `run` uses; they keep their own safety and do not depend on the `terminate` goal. `REAL_TERMINATE` is no longer used.
- Port busy (`run SIM=mujoco|issac`): after `run` has stopped its OWN previous run (pid files; that one is restarted silently, never asked about), the Makefile asks robot_body's owner tool on the HOST about the ports of this run (`SCENE_PORT` then `PORT` for mujoco, `PORT` for issac): `python -m robot_body.ports.owner kill --ask --port <p>`. Free port: `run` goes on. A stranger (not this repo's own run) is listed (pid, user, process, command line, docker container); on a terminal you are asked `stop it and continue? [s/y = stop, Enter = cancel]` (cancel = `run` stops, nothing killed); without a terminal nothing is asked or killed, the block and the hint `make terminate <port>` are printed and `run` stops; `YES=1` stops it without asking and `run` continues. `run_scene.sh` keeps its own refusal of a foreign listener as the second line of defence (it runs inside the container, where the tool does not see host processes).
- `status`, `logs`: ask the scene script in the container.
- A port (`PORT`, `SCENE_PORT`) already held by a process that is not ours makes `run_scene.sh start` refuse (non-zero, nothing half-started); the stranger is never touched. `make terminate-issac` (internal) with no container is not an error.
- Shared part: `install`, `check-deps`, `run`, `terminate-<mode>`, `status`, `logs` and `check` come from robot_body (`mk/robot.mk`), found by `ROBOT_BODY_DIR`, else the importable one, else `../robot_body`; `make help` and `test` work without it (the tests that need it skip with a note, `make ci` fails).
- `test`, `ci`: unit tests (no docker, no ROS). `ci` is `test`.

## Check without docker

`make -n run SIM=mujoco ROS_DISTRO=jazzy DOCKER=echo` prints what would run: container `aiworker_jazzy`, API port 21021 (the mujoco port, shared with humble) and scene port 22021. `tests/test_makefile.py` does this. `tests/test_container.py` runs the container script against a fake docker (names, order, GPU overlay, venvs); `tests/test_run_scripts.py` runs the setup and run scripts against fake servers.

## The last line of `make run`
`run` ends with a checked verdict (robot_body `mk/run_verdict.mk`, its docs/makefile.md); the whole run is in `run/last-run-<mode>.log`.
- `SIM=mujoco`: `RUNNING aiworker mujoco: API ..., scene ...` only after `/skills` and the scene's `/health` answer.
- `run SIM=issac`: `RUNNING aiworker issac: API ..., scene ...` only after `/skills` and the scene's `/health` answer.
  `API_HOST=` and the remembered `make api-set HOST=` open the API as for `SIM=mujoco`, with the same who-may-command lines.
- `check SIM=issac`: view only, no port, no control. It never stops the live service: a busy GPU is a `FAILED` line. The headless view is a one-shot: `FINISHED` once it wrote `view.json` and
  ran all its steps; `RUNNING` only with a window (`ISSAC_ARGS=--gui`); else `FAILED` with the last line of `view.log`.
- real robot (no `SIM`): `RUNNING aiworker real: API ..., scene ...` (the scene, only with `AIWORKER_MOTION=http`, is the real motion service on 22020) only after `/skills` (and then the service's `/health`) answer; else `FAILED aiworker real: ...` (not run against a robot yet).
`RUN_VERDICT=0` switches the verdict off.

## `run` is a live service, `check` is a one-shot
- `make run SIM=<mode>` always means a live service with the robot's HTTP interface (`SIM=mujoco` and `SIM=issac`: docs/isaac.md).
- `make check SIM=mujoco [PY=<python with mujoco>] [CHECK_PORT=n]`: the service on loopback without docker, used once, stopped.
- `make check SIM=issac [ISSAC_ARGS=--gui]`: the Isaac view that `run` used to start (docs/isaac.md).


## The two robots: SG2 is the default, BG2 is selectable (job D1)

`ROBOT` picks the variant; without it the SG2 (`ffw_sg2`) runs. `ROBOT=ffw_bg2` runs the BG2 as before. `SIM=issac` keeps the BG2 when no `ROBOT` is named (the Isaac driver is the BG2's).
The two robots share robot_body's port slot 1, so they use the SAME ports and ROS domain and must never run together (`make run` first stops our own earlier pair of that mode through its pid files; `make terminate <port>` stops any listener).

| What | SG2 real | SG2 sim | BG2 sim | kcare_robot / mir_robot (other repos) |
|---|---|---|---|---|
| API (dashboard) | 21020 | 21021 (issac 21022) | 21021 (issac 21022) | slot 0 / slot 2: robot_body `docs/ports.md` |
| motion service / scene server | 22020 | 22021 mujoco, 22022 issac (the service itself) | 22021 mujoco, 22022 issac (`scene_server.py`) | - |
| ROS domain | 30 (the robot's, Zenoh) | sim rclpy nodes 41 = 40 + slot, loopback, no Zenoh; container/scene 51 humble / 52 jazzy (31 + 20 slot + d) | 41 (same) | kcare 40, mir 42 |
| dashboard location | `sg2_yujin` | `sg2_sim` | `aiworker_sim` | - |

How to start (every command is a make target or a script of this repo; nothing here is started by a test):
- Real SG2 (container `aiworker_jazzy`, DISARMED; bring-up order and safety first in `docs/real_robot.md`): `make run`, `make status`, `make logs`; stop with `make terminate 21020 22020`.
- SG2 sim (MuJoCo): `make run SIM=mujoco` (or `make sim`), add `ROS_DISTRO=jazzy` for the jazzy container, `ROS=0` for no ROS topics; stop `make terminate-mujoco`. Host without docker: `make sim-sg2`. `make check SIM=mujoco` is the BG2's one-shot (`tests/live_smoke.py`).
- BG2 sim: `make run SIM=mujoco ROBOT=ffw_bg2` (same ports, same stop).
- SLAM (SG2 sim only, container `aiworker_jazzy`, never the real robot): `sim/scripts/run_slam.sh start|status|save NAME|check NAME|stop`; the sim first with `SCENE=mapping_room` (the exact `docker exec` lines are in `docs/slam_navigation.md` "Done in the sim").
- Nav2 + AMCL (SG2 sim only): `sim/scripts/run_nav.sh start|status|goal X Y YAW|check reach|stop|obstacle ...|stop` after the sim and a saved map (`docs/slam_navigation.md` "Navigation in the sim"); arm the service first (`POST /arm`), the base moves only while armed.
