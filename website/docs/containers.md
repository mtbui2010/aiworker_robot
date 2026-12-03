# Containers and Isaac

None of this page was run: this site was built on a machine with no docker and no GPU (2026-12-03). It repeats what the repo documents say and what the dry runs print.

## One container family per ROS 2 release

One image, one container and three venvs per release (`docs/containers.md:1-2`). The robot repos own their containers; the pattern is the same as in kcare_robot with its own names (`docs/containers.md:3-4`).

| What | Name | Source |
|---|---|---|
| image | `aiworker:<distro>`: `ros:<distro>-ros-base` + apt libs; no mujoco, torch or Isaac inside | `docs/containers.md:8` |
| container | `aiworker_<distro>` (override `AIWORKER_SIM_CONTAINER`) | `docs/containers.md:9` |
| compose | `sim/docker-compose.yml`, plus `sim/docker-compose.gpu.yml` only with the nvidia runtime or `AIWORKER_GPU=1` | `docs/containers.md:10` |
| venvs | `/venv/aiworker_venv`, `/venv/mujoco_venv`, `/venv/issac_venv`, inside the container | `docs/containers.md:11` |

`distro` is `humble` or `jazzy` (default humble).

### The three venvs {#venvs}

| venv | holds | made by |
|---|---|---|
| `aiworker_venv` | fastapi, uvicorn, ... and `robot_agent`, `aiworker_robot`, `embodiplan` | `make install` |
| `mujoco_venv` | mujoco, trimesh, coacd, ... | `make install SIM=mujoco` |
| `issac_venv` | torch, Isaac Sim, Isaac Lab | `make install SIM=issac` or `make check SIM=issac` |

Source: `docs/containers.md:18-22`. The pip lists live in one script, `sim/scripts/install_pkgs.sh <robot|mujoco|issac> <python>`. Because the venvs are in the container's own filesystem, recreating the container means running `make install` again (`docs/containers.md:28`). The real robot never gets `mujoco_venv` or `issac_venv` (`docs/containers.md:26`).

Mounts: `sim/` to `/sim`; the parent folder of the checkout, read-only, to `/aiworker_parent` (it holds `robot_agent`, `aiworker_robot`, `embodiplan`, `robot_body`); no hardware devices, the real robot is reached over ROS on the host network (`docs/containers.md:46-49`).

### Commands

```
make install [ROS_DISTRO=jazzy]    container (made if missing) -> aiworker_venv
make install SIM=mujoco            container first -> mujoco_venv (+ aiworker_venv when absent)
make run SIM=mujoco                scene server + API in the container
make check SIM=issac                 ensure-issac first, then the Isaac view
make run                           refused: no real-robot launcher yet (port 8210)
```

Source: `docs/containers.md:33-39`. Tests use a fake docker: `tests/test_container.py` (`docs/containers.md:43`).

## Isaac Lab: UNVERIFIED {#isaac}

!!! warning "Status: UNVERIFIED"
    Written on a machine with no Isaac Lab, no GPU and no docker. Nothing ran: not the pip install, not `import isaaclab`, not the URDF import, not `sim/isaac/issac_view.py` (`docs/isaac.md:3-5`). What is tested: the make targets in dry run (`DOCKER=echo`), the refusal without `ISSAC_SPEC`, and that `issac_view.py` imports without Isaac Lab.

What `make check SIM=issac` is meant to do (`docs/isaac.md:17-21`): make the container, `aiworker_venv`, then `issac_venv`, installing only when `import isaaclab` fails. The first install prints one notice: about 29 GB, long, needs the network and the NVIDIA GPU driver. `AUTO_INSTALL=0` only checks. NVIDIA's EULA is accepted by default (`OMNI_KIT_ACCEPT_EULA=NO` switches it off).

Pins (`ISSAC_SPEC`, `ISSAC_LAB_SPEC`, torch and python) are data in `sim/docker/ros/jazzy.env`. They were verified on kcare on 2026-12-02 and are **not yet verified for aiworker** (`docs/isaac.md:25`, `CHANGELOG.md:3-12`). `humble.env` has no pins on purpose (python 3.10), so on humble the run stops without `ISSAC_SPEC`.

Two more gaps:

- The robot model for Isaac is not chosen: the ROBOTIS `robotis_lab` page does not say where its USD/URDF assets come from (`docs/isaac.md:42-45`).
- Isaac Lab shares the GPU with the MuJoCo sim: run one at a time (`docs/isaac.md:37-38`).

The changelog headings of the Isaac, container and install work say "not merged" (`CHANGELOG.md:3`, `:17`, `:34`), although those commits are in `main` of this checkout (`git branch --contains d1fa280`). The labels may be stale; not decided here.
