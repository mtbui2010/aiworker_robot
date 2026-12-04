# Containers and Isaac

None of this page was run for this site (2026-12-03). It repeats what the repo documents say and what the dry runs print.

## One container family per ROS 2 release

One image, one container and three venvs per release (`docs/containers.md`). The robot repos own their containers; the pattern is the same as in kcare_robot with its own names.

| What | Name |
|---|---|
| image | `aiworker:<distro>`: `ros:<distro>-ros-base` + apt libs; no mujoco, torch or Isaac inside |
| container | `aiworker_<distro>` (override `AIWORKER_SIM_CONTAINER`) |
| compose | `sim/docker-compose.yml`, plus `sim/docker-compose.gpu.yml` only with the nvidia runtime or `AIWORKER_GPU=1` |
| venvs | `/venv/aiworker_venv`, `/venv/mujoco_venv`, `/venv/issac_venv`, inside the container |

`distro` is `humble` or `jazzy` (default humble). The container uses the host network.

### The three venvs {#venvs}

| venv | holds | made by |
|---|---|---|
| `aiworker_venv` | fastapi, uvicorn, ... and `robot_agent`, `aiworker_robot`, `embodiplan` | `make install` |
| `mujoco_venv` | mujoco, trimesh, coacd, ... | `make install SIM=mujoco` |
| `issac_venv` | torch, Isaac Sim, Isaac Lab | `make install SIM=issac` or `make check SIM=issac` |

The pip lists live in one script, `sim/scripts/install_pkgs.sh <robot|mujoco|issac> <python>`. Because the venvs are in the container's own filesystem, recreating the container means running `make install` again. The real robot never gets `mujoco_venv` or `issac_venv`.

Mounts: `sim/` to `/sim`; the parent folder of the checkout, read-only, to `/aiworker_parent` (it holds `robot_agent`, `aiworker_robot`, `embodiplan`, `robot_body`); no hardware devices.

### Commands

```
make install [ROS_DISTRO=jazzy]    container (made if missing) -> aiworker_venv
make install SIM=mujoco            container first -> mujoco_venv (+ aiworker_venv when absent)
make run SIM=mujoco                scene server + API in the container, motion on
make run SIM=issac                 the same two servers, live, on Isaac Lab (port 8212)
make check SIM=issac               installs what is missing, then the one-shot Isaac view
make run                           refused: no real-robot launcher yet (port 8210)
```

`make install USE_CURRENT=1` (or `PYTHON=<path>`) installs into a python you already have, with no container. Tests use a fake docker: `tests/test_container.py`.

## Isaac Lab {#isaac}

`make run SIM=issac` is a live service: the same two servers and HTTP interface as `SIM=mujoco` (API port 8212, scene port 9011 humble / 9012 jazzy). The stage is derived from the compiled MuJoCo scene; the start fails when they differ.

```bash
make run SIM=issac ROS_DISTRO=jazzy [SCENE=bin_sorting]
make logs SIM=issac
make terminate-issac
make check SIM=issac ROS_DISTRO=jazzy   # one-shot view: load, step, write view.json
```

- It installs by itself when `import isaaclab` fails: about 29 GB, long, needs the network and the NVIDIA GPU driver. `AUTO_INSTALL=0` only checks.
- **NVIDIA's Omniverse EULA is accepted by default** by this Makefile. `OMNI_KIT_ACCEPT_EULA=NO` switches that off, and then nothing starts. Read the EULA before you run it.
- One Isaac at a time per checkout; it refuses to start while another compute process holds the GPU (`GPU_SHARE=1` overrides).
- `make check SIM=issac` stops a running live service first and ends with `FINISHED` or `FAILED` (`RUNNING` only with a window, `ISSAC_ARGS=--gui`).

### What was run, by the repo

`docs/isaac.md` records the live service measured on 2026-12-03 in `aiworker_jazzy` (parity 100 compared / 0 differences, 3 frames/s on 4 cameras, behaviour suite 10/10) and the one-shot scene path. **Not run there:** the URDF path, the window mode, the pip install in a fresh container. Not re-run for this site.

### Gaps

- The version pins (robot_body `mk/isaac/pins.env`) were verified on kcare and are **not yet verified for aiworker** (`docs/isaac.md`).
- There are no humble pins on purpose (python 3.10), so on humble the run stops without `ISSAC_SPEC`.
- No ROS camera topics: the API polls the cameras over HTTP.
- Isaac Lab shares the GPU with the MuJoCo sim: run one at a time.
