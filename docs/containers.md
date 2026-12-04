# The container family `aiworker_<ROS_DISTRO>`

One image, one container and three venvs per ROS 2 release. Same pattern as `kcare_robot` (`docs/sim/containers.md` there), with own
names: robot `aiworker`, slot 1, parent mount `/aiworker_parent`.

| what | name |
|---|---|
| image | `aiworker:<distro>` (`sim/docker/Dockerfile`: `ros:<distro>-ros-base` + the apt libs of `sim/docker/ros/*.apt`; NO mujoco, trimesh, coacd, torch or Isaac) |
| container | `aiworker_<distro>` (override: `SIM_CONTAINER`, older spelling `AIWORKER_SIM_CONTAINER`), compose project the same |
| compose | `sim/docker-compose.yml` (+ `sim/docker-compose.gpu.yml`, added only when the host has the nvidia runtime or `AIWORKER_GPU=1`; `AIWORKER_GPU=0` never) |
| venvs | `/venv/aiworker_venv`, `/venv/mujoco_venv`, `/venv/issac_venv` INSIDE the container (`VENV_ROOT`, default `/venv`); no bind mount |

`distro` = `humble` or `jazzy` (`ROS_DISTRO`, default humble). They replace `aiworker_sim_<distro>`, `aiworker-base:<distro>` and
`aiworker-sim:<distro>` (the old container is only named in a note when it exists; it is never touched: retire it yourself).

## The venvs

| venv | holds | made by | used by |
|---|---|---|---|
| `aiworker_venv` | robot software: fastapi, uvicorn, msgpack, ... and `robot_agent`, `aiworker_robot`, `embodiplan`, `robot_body` linked with `aiworker_code.pth` | `make install` (`sim/scripts/setup_api.sh`) | the sim API; the real robot (no launcher yet) |
| `mujoco_venv` | mujoco, trimesh, coacd, numpy pin of `sim/docker/ros/<distro>.env`, ... | `make install SIM=mujoco` (`sim/scripts/setup_mujoco.sh`) | the MuJoCo scene server |
| `issac_venv` | torch, Isaac Sim, Isaac Lab (pins: command line, else robot_body's `mk/isaac/pins.env`; docs/isaac.md) | `make install SIM=issac` or by itself in `make run|check SIM=issac` (robot_body `mk/isaac/setup_issac.sh`) | `make run SIM=issac` (scene server), `make check SIM=issac` |

The pip lists are NOT in these scripts: `sim/scripts/install_pkgs.sh <robot|mujoco|issac> <python>` holds the robot and mujoco
lists; the Isaac pip lines are in robot_body's `mk/isaac/pip_lines.sh`, used by its container setup and by this script (the host
install `make install USE_CURRENT=1 [SIM=...]`). `aiworker_venv` and `mujoco_venv` are made with `--system-site-packages`
(rclpy of the image is visible); `issac_venv` is isolated (Isaac's own rule). The real robot never gets `mujoco_venv` or `issac_venv`.

Because the venvs are in the container's own filesystem, **recreating the container means running `make install` again** (`RECREATE=1`
recreates only a container with a missing mount or a mount of another checkout; a current one is kept; `/sim` and the data folder are bind mounts and stay).

## Commands

```
make install [ROS_DISTRO=jazzy]                   container (made if missing) -> aiworker_venv
make install SIM=mujoco                           container first -> mujoco_venv (+ aiworker_venv when absent); SIM=issac: issac_venv
make install [SIM=...] USE_CURRENT=1 [FORCE=1]    NO container: into the python active now (also PYTHON=<path>)
make run SIM=mujoco                               scene server (mujoco_venv, SCENE_PORT) + API (aiworker_venv, PORT) in the container
make check SIM=issac                                ensure-issac first (container, aiworker_venv, issac_venv: installed only when missing or import isaaclab fails; AUTO_INSTALL=0 only checks), then the view
make run                                          refused: aiworker has no real-robot launcher yet (its API port will be 8210)
```

`mk/container.mk` holds the names and one-line targets (`container-image`, `container-up`, `venv-aiworker`, `venv-mujoco`, `venv-issac`);
the mechanics are `sim/scripts/aiworker_container.sh` (testable with a fake docker: `tests/test_container.py`). Ports and ROS domains are
unchanged: API 8210 real / 8211 mujoco / 8212 issac; scene port 9011 humble / 9012 jazzy; domain 51 / 52.

## Mounts

`sim/` -> `/sim`; the parent folder of the checkout, read-only -> `/aiworker_parent` (`robot_agent`, `aiworker_robot`, `embodiplan`,
`robot_body`); `AIWORKER_DATA_ROOT` -> `/nas` and `/hf_cache`. No hardware devices (the real robot is reached over ROS, host network).
