# Commands

Run `make help` for the list. Nothing here needs sudo. Docker and ROS steps are written but "not run" on a machine without them.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `SIM` | empty = real robot | `mujoco` or `issac`; no SIM with run/status/logs = the real robot (no launcher yet: refused) (`issac` needs `mk/issac.mk`, else "SIM=issac not available") |
| `ROS_DISTRO` | `humble` | `humble` or `jazzy`; read from `sim/docker/ros/<ROS_DISTRO>.env` (domain id, port, pins) |
| `ROBOT` | `ffw_bg2` | a variant `variants/<ROBOT>.yaml`; a skeleton (`ffw_sg2`, `ffw_sh5`) is refused with `FAILED` |
| `SCENE` | `workbench_pick_place` | scene started by `sim/scripts/run_scene.sh` |
| `PORT`, `ROS_ID` | from the release file | `PORT`: the robot_agent API, from robot_body's registry by the SIM mode (mujoco 8211, issac 8212, the same for humble and jazzy; real robot 8210, no launcher yet); `ROS_ID`: humble 51, jazzy 52. `PORT=` on the command line wins |
| `SCENE_PORT` | from the release file | the MuJoCo scene server behind the API: humble 9011, jazzy 9012 |
| `DOCKER` | `docker` | tests set `DOCKER=echo` so no container is touched |

`make run`, `status` and `logs` WITHOUT `SIM` mean the real robot. This repo has no real-robot launcher yet, so they stop with "real robot: no launcher wired yet (needs robot_body HardwareBackend transport); use SIM=<mujoco|issac> or make sim" and a non-zero exit, before any docker call or port. The simulator runs only with `SIM=mujoco|issac` or `make sim`, `make sim-status`, `make sim-logs` (= the same with `SIM=mujoco`; `SIM=issac` can still be added). `ROS_DISTRO` no longer implies `SIM=mujoco` (it used to when named together with run/status/logs): name the SIM.
A wrong `SIM`, `ROS_DISTRO` or `ROBOT` stops with a message that lists the valid values (`unknown SIM=x: valid: mujoco issac`).
The dispatch is thin: the `Makefile` sets `SIM_DEFAULT=mujoco` and `SIM_OWN_MODES=mujoco issac` (their `run-<mode>` targets stay in `mk/mujoco.mk`, `mk/issac.mk`; `mk/common.mk` has `ROBOT`, `SIM_MODES`) and includes robot_body's `mk/robot.mk` (robot_body `docs/makefile.md`). `REAL_RUN` etc. stay unset until a real launcher exists.

## Targets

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
- `terminate <port>` (robot_body, the same for every robot, mode and distro; `PORT=<n>` also works): stops WHATEVER listens on that TCP port on this host, real robot or sim; `SIM` and `ROS_DISTRO` are ignored; several ports are allowed. The port is required (no default): `make terminate` alone prints a usage line and exits 2, nothing is stopped. By the owner's decision it does NOT check that the process is ours: any listener of that port the host user may signal is stopped (SIGTERM, then SIGKILL after 5 s). Ports of this repo: real 8210 (no launcher yet), mujoco API 8211; issac API 8212 (`make run SIM=issac`; the internal `make terminate-issac` stops its two servers and the one-shot view by their pid files); the scene server (MuJoCo or Isaac) is a separate listener: 9011 humble, 9012 jazzy. `make run SIM=mujoco` starts TWO servers: stop both with `make terminate-mujoco`, the line `run` prints (pid files `out/scene_<port>.pid` and `out/api_<port>.pid` inside the container; the container stays). `make terminate 8211 9011` also stops them, and anyone else's process on those ports. `terminate-mujoco` and `terminate-issac` are what `run` uses; they keep their own safety and do not depend on the `terminate` goal. `REAL_TERMINATE` is no longer used.
- Port busy (`run SIM=mujoco|issac`): after `run` has stopped its OWN previous run (pid files; that one is restarted silently, never asked about), the Makefile asks robot_body's owner tool on the HOST about the ports of this run (`SCENE_PORT` then `PORT` for mujoco, `PORT` for issac): `python -m robot_body.ports.owner kill --ask --port <p>`. Free port: `run` goes on. A stranger (not this repo's own run) is listed (pid, user, process, command line, docker container); on a terminal you are asked `stop it and continue? [s/y = stop, Enter = cancel]` (cancel = `run` stops, nothing killed); without a terminal nothing is asked or killed, the block and the hint `make terminate <port>` are printed and `run` stops; `YES=1` stops it without asking and `run` continues. `run_scene.sh` keeps its own refusal of a foreign listener as the second line of defence (it runs inside the container, where the tool does not see host processes).
- `status`, `logs`: ask the scene script in the container.
- A port (`PORT`, `SCENE_PORT`) already held by a process that is not ours makes `run_scene.sh start` refuse (non-zero, nothing half-started); the stranger is never touched. `make terminate-issac` (internal) with no container is not an error.
- Shared part (robot_body `mk/robot.mk`, which includes `mk/sim_guard.mk`; needs `ROBOT_BODY_DIR` until robot_body is merged; `make help`, `install` and `test` work without it; the tests that need it skip with a note, `make ci` fails): `terminate-mujoco`, `status` and `logs` (MuJoCo) call robot_body's `mk/sim_guard.mk` (`SIM_GUARDED`: run the action only when the container runs). `ROBOT_BODY_DIR` (a HOST path) names the folder that holds the package `robot_body`; if unset it is found through `PYTHONPATH`/an install, else `../robot_body`. Their `make -n` output is unchanged: `tests/data/sim_ctl_dryrun.txt` is the output recorded before the move, `tests/test_sim_ctl_shared.py` diffs it (0 differences).
- `test`, `ci`: unit tests (no docker, no ROS). `ci` is `test`.

## Check without docker

`make -n run SIM=mujoco ROS_DISTRO=jazzy DOCKER=echo` prints what would run: container `aiworker_jazzy`, API port 8211 (the mujoco port, shared with humble) and scene port 9012. `tests/test_makefile.py` does this. `tests/test_container.py` runs the container script against a fake docker (names, order, GPU overlay, venvs); `tests/test_run_scripts.py` runs the setup and run scripts against fake servers.

## The last line of `make run`
`run` ends with a checked verdict (robot_body `mk/run_verdict.mk`, its docs/makefile.md); the whole run is in `run/last-run-<mode>.log`.
- `SIM=mujoco`: `RUNNING aiworker mujoco: API ..., scene ...` only after `/skills` and the scene's `/health` answer.
- `run SIM=issac`: `RUNNING aiworker issac: API ..., scene ...` only after `/skills` and the scene's `/health` answer.
  `API_HOST=` and the remembered `make api-set HOST=` open the API as for `SIM=mujoco`, with the same who-may-command lines.
- `check SIM=issac`: view only, no port, no control. The headless view is a one-shot: `FINISHED` once it wrote `view.json` and
  ran all its steps; `RUNNING` only with a window (`ISSAC_ARGS=--gui`); else `FAILED` with the last line of `view.log`.
- real robot (no `SIM`): `FAILED aiworker real: ... no launcher wired yet`.
`RUN_VERDICT=0` switches the verdict off.

## `run` is a live service, `check` is a one-shot
- `make run SIM=<mode>` always means a live service with the robot's HTTP interface (`SIM=mujoco` and `SIM=issac`: docs/isaac.md).
- `make check SIM=mujoco [PY=<python with mujoco>] [CHECK_PORT=n]`: the service on loopback without docker, used once, stopped.
- `make check SIM=issac [ISSAC_ARGS=--gui]`: the Isaac view that `run` used to start (docs/isaac.md).

