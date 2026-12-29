# The container family `aiworker_<ROS_DISTRO>`

The image, compose file and container script are robot_body's (`docker/`, `mk/sh/container.sh`,
robot_body `docs/container_contract.md`). This repo only declares what the AI Worker needs, in `mk/container.mk`.

| what | declared |
|---|---|
| image | `aiworker:<distro>`: robot_body `docker/Dockerfile` with `sim/docker/ros/common.apt` + `<distro>.apt` |
| container | `aiworker_<distro>`, user `admin` |
| venvs | `/venv/aiworker_venv`, `/venv/mujoco_venv`, `/venv/issac_venv`, in a named volume |
| pip lists | `sim/requirements/robot.txt`, `sim/requirements/mujoco.txt` |
| data | `AIWORKER_DATA_ROOT` (default `<parent>/aiworker_data`) -> `/nas`, `/hf_cache` |
| GPU | `BOX_GPU` = `auto` (default), `1` or `0` |

`distro` = `humble` or `jazzy` (`ROS_DISTRO`, default humble).

## Mounts

The parent folder of the repos, read only -> `/workdir`; this repo's MAIN checkout, writable -> `/workdir/<repo>`.
A run uses the code of the checkout `make` was called in (also a worktree), and writes into `$SIM_OUT`
(`/workdir/<repo>/sim/out`). No hardware devices (the real robot is reached over ROS, host network).
Everything under the parent folder is readable inside the container.

## Commands

```
make install [ROS_DISTRO=jazzy]                   container (made if missing) -> aiworker_venv
make install SIM=mujoco                           container first -> mujoco_venv (+ aiworker_venv when absent); SIM=issac: issac_venv
make install [SIM=...] USE_CURRENT=1 [FORCE=1]    NO container: into the python active now (also PYTHON=<path>)
make run SIM=mujoco                               scene server (mujoco_venv, SCENE_PORT) + API (aiworker_venv, PORT) in the container
make check SIM=issac                                ensure-issac first (container, aiworker_venv, issac_venv: installed only when missing or import isaaclab fails; AUTO_INSTALL=0 only checks), then the view
make run                                          the REAL robot (docs/real_robot.md): motion service 22020 + API 21020 in aiworker_jazzy; installs nothing
```

`make check-deps [SIM=...]` checks the venvs without installing. A container made with another configuration is
refused: `make install [ROS_DISTRO=jazzy] RECREATE=1` makes it again (venv volumes are kept).
Ports and ROS domains are unchanged: API 21020 real / 21021 mujoco / 21022 issac; scene port 22021 mujoco / 22022 issac;
domain 51 / 52.

## A second copy with names of your own

Docker needs your user in the `docker` group. To run beside another user's or branch's sim, give on every make line:

```
SIM_CONTAINER=<name> IMAGE=<repo>:<tag> BOX_VOLUME_PREFIX=<prefix>_ PORT=<n> SCENE_PORT=<n> ROS_ID=<n>
```

`SIM_CONTAINER` is the container, `IMAGE` its image (else the shared tag `aiworker:<distro>` is built again),
`BOX_VOLUME_PREFIX` its venv and pip volumes (default `rb_`). The `RUNNING` line's `stop:` keeps the name and ports.
