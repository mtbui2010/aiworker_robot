# Isaac simulation

**Goal:** run the same scene and HTTP interface on NVIDIA Isaac Sim, and re-render SG2 sim episodes with it.

Install first: [Set up the AI Worker package](../30-software/setup.md). Read [MuJoCo](mujoco.md) first: this page gives **only the differences**.

!!! note "Not run"
    No command on this page was run while writing it. Measured numbers are quoted from `docs/isaac.md`.

This repository spells it `issac` in make variables (`SIM=issac`). NVIDIA's names keep their spelling.

## 1. What differs from MuJoCo

![Isaac uses the MuJoCo scene file](img/sim-isaac-run.svg)

| Point | MuJoCo | Isaac |
|---|---|---|
| Robot | SG2 (default) | **BG2** (`SIM=issac` picks `ffw_bg2`) |
| Ports | API 8211 | API **8212**; scene 9011 humble / 9012 jazzy |
| ROS distro | humble or jazzy | jazzy (picked by itself) |
| Safety | SG2: Arm needed | BG2: no Arm; over-limit rejected, cancel and latched e-stop work |
| ROS camera topics | yes | **none**: cameras are polled over HTTP |
| `GET /rgbd` | yes | 501 (no depth) |
| Speed | many episodes in parallel on CPU | one instance, one GPU |
| Install size | about 0.5 GB of Python packages | about **29 GB**, NVIDIA driver needed |

The stage is built from the compiled MuJoCo scene, and the start **fails** if the stage differs from it.

## 2. Requirements

| Need | Value | Status |
|---|---|---|
| NVIDIA GPU and driver | measured on an RTX PRO 5000 | minimum GPU **not verified** |
| Free disk | about 29 GB plus the image | from the install notice |
| Isaac and Isaac Lab versions | pins in `robot_body` `mk/isaac/pins.env` (jazzy only) | versions not listed here: **not verified** |
| EULA | NVIDIA's Omniverse EULA is accepted by default; `OMNI_KIT_ACCEPT_EULA=NO` refuses it | read it first |
| Free GPU | only the speech and LLM servers may use it | `GPU_SHARE=1` overrides |

Vendor guide: <https://docs.nvidia.com/isaaclab/isaac-lab/installation> (not checked on this PC).

## 3. Install and start

| Step | Why | Command | Expected |
|---|---|---|---|
| 1 | make `issac_venv` | `make install SIM=issac ROS_DISTRO=jazzy` | a size notice, then `ready` |
| 2 | load the scene once, headless | `make check SIM=issac ROS_DISTRO=jazzy SCENE=workbench_pick_place` | ends `FINISHED`; writes `view/view.json` |
| 3 | stop a live MuJoCo sim | `make terminate-mujoco` | they share the GPU |
| 4 | live service | `make run SIM=issac ROS_DISTRO=jazzy` | `RUNNING aiworker issac: API ..., scene ...` |
| 5 | check | `make status SIM=issac`, `make logs SIM=issac` | both listed |
| 6 | stop | `make terminate-issac` | both servers and the view |

The first start in a new container compiles shaders for minutes; `run` waits up to 900 s.

```make linenums="19" title="mk/issac.mk, lines 19-23 (settings)"
--8<-- "mk/issac.mk:19:23"
```

| Variable | Meaning |
|---|---|
| `SCENE` | scene for `run` (default `workbench_pick_place`) and `check` (default `shelf_to_cart_box`) |
| `AUTO_INSTALL=0` | only check the install, install nothing |
| `ISSAC_ARGS=--gui` | a window for `check` (**not run**) |
| `ISSAC_URDF=/workdir/...` | load a URDF instead (**not run**) |
| `ISSAC_SPEC=...` | exact Isaac Lab package; required on humble |

## 4. Use it

```bash
curl -s http://127.0.0.1:9012/scene
python3 tests/live_smoke.py --url http://127.0.0.1:9012 --agent http://127.0.0.1:8212    # MOVES the sim robot
```

Expected: check lines `ok ...`, then `ok live smoke`. Skills and the dashboard work as in [MuJoCo](mujoco.md#6-drive-it-and-run-a-skill), with API port 8212.

| What `issac_view.py` adds so Isaac matches MuJoCo | Why |
|---|---|
| joint stiffness and damping from MuJoCo's compile | the importer cannot read them; the arms would fall |
| the ready pose | same start as MuJoCo |
| a drive on `lift_joint` | PhysX does not treat it as a joint of the robot; the torso would sink |
| name check in `view.json` | finds missing joints or items |

## 5. Re-render an SG2 sim episode

**Why:** to compare how the two renderers draw the same motion. It does not simulate again.

The episode comes from [sim demonstrations](sim-data.md). Needs the container with both `mujoco_venv` and `issac_venv`, 12 GB free GPU memory and 25 GB free RAM.

```bash
HANDOVER_SCENE=room bash sim/handover/isaac/run.sh <episode-folder> full
```

```bash linenums="31" title="sim/handover/isaac/run.sh, lines 31-39 (the steps)"
--8<-- "sim/handover/isaac/run.sh:31:39"
```

Expected: `guard: ...` and `render: ...` lines, then `report: .../sim/out/handover/isaac/<episode>/full/report`.
The guard stops the render if the GPU or RAM runs out:

```python linenums="16" title="sim/handover/isaac/guard.py, lines 16-19 (limits, MiB)"
--8<-- "sim/handover/isaac/guard.py:16:19"
```

## 6. What was measured, and what was not

| Item | Result (2026-12-03, `workbench_pick_place`, BG2) |
|---|---|
| Parity with MuJoCo | 100 values compared, 0 differences |
| Camera rate | 3.0 frames/s on each of 4 cameras (3 asked) |
| Real-time factor | 1.0 |
| Behaviour suite | 10/10 |
| Paired commands from the ready pose | 8 of 8 same status and code |

| Not verified |
|---|
| Isaac with the SG2 |
| The URDF path, GUI mode, a pip install in a fresh container |
| The numbers above in the current shared container |
| Contact and friction tuning for grasping, in either simulator |
| Training data made with Isaac, and whether it helps a policy |

## 7. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `SIM=issac not available` | `mk/issac.mk` missing | use a full checkout |
| `ISSAC_SPEC is not set` | humble has no pins | `ROS_DISTRO=jazzy`, or give `ISSAC_SPEC` and `ISSAC_PYTHON` |
| GPU not free | another process computes on it | stop your own job, or `GPU_SHARE=1` |
| `check` ends `FAILED` while `run` is up | one Isaac at a time | `make terminate-issac` first |
| `run` seems stuck | shader compile | wait; see `make logs SIM=issac` |
| start fails naming differences | stage differs from the MuJoCo model | run `make fetch-models`; report the names |
| guard: `only ... MiB of GPU memory free` | re-render needs 12 GB | wait for the other job |
