# Containers and Isaac

None of this page was run for this site (2026-12-03). It repeats what the repo documents say and what the dry runs print.

## One container family per ROS 2 release

One image, one container and three venvs per release (`docs/containers.md`). The Dockerfile, compose file and container script are robot_body's; this repo only declares what the AI Worker needs (`mk/container.mk`).

| What | Name |
|---|---|
| image | `aiworker:<distro>`: robot_body's one image on `ros:<distro>-ros-base` + this repo's apt lists; no mujoco, torch or Isaac inside |
| container | `aiworker_<distro>` (override `AIWORKER_SIM_CONTAINER`), user `admin` with the host's UID |
| GPU | `BOX_GPU` = `auto` (default: when the nvidia runtime is there), `1` or `0` |
| venvs | `/venv/aiworker_venv`, `/venv/mujoco_venv`, `/venv/issac_venv`, each in a named volume |

`distro` is `humble` or `jazzy` (default humble). The container uses the host network.

### The three venvs {#venvs}

| venv | holds | made by |
|---|---|---|
| `aiworker_venv` | fastapi, uvicorn, ... and `robot_agent`, `aiworker_robot`, `embodiplan` | `make install` |
| `mujoco_venv` | mujoco, trimesh, coacd, ... | `make install SIM=mujoco` |
| `issac_venv` | torch, Isaac Sim, Isaac Lab | `make install SIM=issac` or `make check SIM=issac` |

The pip lists are `sim/requirements/robot.txt` and `mujoco.txt`; the Isaac pins are robot_body's. A recreated container keeps its venvs (named volumes), and a venv is installed again only when its list changed. `make check-deps [SIM=<mode>]` lists what is present and missing. The real robot never gets `mujoco_venv` or `issac_venv`.

Mounts: the parent folder of the repos, read-only, to `/workdir` (everything under it is readable inside the container); this repo's main checkout, writable, to `/workdir/<repo>`; no hardware devices. A run from a worktree uses that worktree's code without a recreate.

### Commands

```
make install [ROS_DISTRO=jazzy]    container (made if missing) -> aiworker_venv
make install SIM=mujoco            container first -> mujoco_venv (+ aiworker_venv when absent)
make run SIM=mujoco                scene server + API in the container, motion on
make run SIM=issac                 the same two servers, live, on Isaac Lab (port 8212)
make check SIM=issac               installs what is missing, then the one-shot Isaac view
make run                           the real robot FFW-SG2: motion service 9010 + API 8210 (docs/real_robot.md)
```

`make install USE_CURRENT=1` (or `PYTHON=<path>`) installs into a python you already have, with no container. A container made with another configuration is refused until `make install RECREATE=1`. The tests of the declaration are dry runs: `tests/test_container.py`.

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
- One Isaac service for all checkouts (a second checkout stops or replaces the first one's); it refuses to start while another compute process holds the GPU (`GPU_SHARE=1` overrides).
- `make check SIM=issac` never stops the live service: while the GPU is busy it is refused (`make terminate-issac` first). It ends with `FINISHED` or `FAILED` (`RUNNING` only with a window, `ISSAC_ARGS=--gui`).

### What was run, by the repo

`docs/isaac.md` records the live service measured on 2026-12-03 in `aiworker_jazzy` (parity 100 compared / 0 differences, 3 frames/s on 4 cameras, behaviour suite 10/10) and the one-shot scene path. **Not run there:** the URDF path, the window mode, the pip install in a fresh container. Not re-run for this site.

### Gaps

- The version pins (robot_body `mk/isaac/pins.env`) were verified on kcare and are **not yet verified for aiworker** (`docs/isaac.md`).
- There are no humble pins on purpose (python 3.10), so on humble the run stops without `ISSAC_SPEC`.
- No ROS camera topics: the API polls the cameras over HTTP.
- Isaac Lab shares the GPU with the MuJoCo sim: run one at a time.
