---
verified_at:
  repo: 9602372
---
# Isaac simulation

**Level: Use.** For users with an NVIDIA GPU. Read [MuJoCo](mujoco.md) first.

**In one sentence:** Run the same scene and HTTP interface on NVIDIA Isaac Sim, and re-render SG2 sim episodes with it.

| I want to | Section |
|---|---|
| see the differences | 1 |
| install and start | 3 |
| re-render an episode | 5 |

Install first: [Set up the AI Worker package](../30-software/setup.md). Read [MuJoCo](mujoco.md) first: this page gives **only the differences**.

!!! note "Not run"
    No command on this page was run while writing it. Measured numbers are quoted from `docs/isaac.md`.

This repository spells it `issac` in make variables (`SIM=issac`). NVIDIA's names keep their spelling.

## 1. What differs from MuJoCo

=== "Idea"

    **In one line:** Isaac loads the MuJoCo scene, with the BG2 and port 21022.

    ![Isaac uses the MuJoCo scene file](img/sim-isaac-run.svg)

    | Point | MuJoCo | Isaac |
    |---|---|---|
    | Robot | SG2 (default) | **BG2** (`SIM=issac` picks `ffw_bg2`) |
    | Ports | API 21021 | API **21022**; scene 22021 mujoco / 22022 issac |
    | ROS distro | humble or jazzy | jazzy (picked by itself) |
    | Safety | SG2: Arm needed | BG2: no Arm; over-limit rejected, cancel and latched e-stop work |
    | ROS camera topics | yes | **none**: cameras are polled over HTTP |
    | `GET /rgbd` | yes | 501 (no depth) |
    | Speed | many episodes in parallel on CPU | one instance, one GPU |
    | Install size | about 0.5 GB of Python packages | about **29 GB**, NVIDIA driver needed |

    The stage is built from the compiled MuJoCo scene, and the start **fails** if the stage differs from it.

=== "Real code"

    ```python linenums="16" title="aiworker_robot/isaac_driver.py, lines 16-25 (same scene choice as MuJoCo)"
    --8<-- "aiworker_robot/isaac_driver.py:16:25"
    ```

    ```python linenums="187" title="sim/isaac/issac_view.py, lines 187-199 (names checked against the MJCF)"
    --8<-- "sim/isaac/issac_view.py:187:199"
    ```

## 2. Requirements

<!-- no-code: hardware and licence needs; the version pins live in robot_body -->

| Need | Value | Status |
|---|---|---|
| NVIDIA GPU and driver | measured on an RTX PRO 5000 | minimum GPU **not verified** |
| Free disk | about 29 GB plus the image | from the install notice |
| Isaac and Isaac Lab versions | pins in `robot_body` `mk/isaac/pins.env` (jazzy only) | versions not listed here: **not verified** |
| EULA | NVIDIA's Omniverse EULA is accepted by default; `OMNI_KIT_ACCEPT_EULA=NO` refuses it | read it first |
| Free GPU | only the speech and LLM servers may use it | `GPU_SHARE=1` overrides |

Vendor guide: <https://docs.nvidia.com/isaaclab/isaac-lab/installation> (not checked on this PC).

## 3. Install and start

=== "Idea"

    **In one line:** Install once, check the scene headless, then run the live service.

    <!-- no-diagram: the step table shows the order -->

    | Step | Why | Command | Expected |
    |---|---|---|---|
    | 1 | make `issac_venv` | `make install SIM=issac ROS_DISTRO=jazzy` | a size notice, then `ready` |
    | 2 | load the scene once, headless | `make check SIM=issac ROS_DISTRO=jazzy SCENE=workbench_pick_place` | ends `FINISHED`; writes `view/view.json` |
    | 3 | stop a live MuJoCo sim | `make terminate-mujoco` | they share the GPU |
    | 4 | live service | `make run SIM=issac ROS_DISTRO=jazzy` | `RUNNING aiworker issac: API ..., scene ...` |
    | 5 | check | `make status SIM=issac`, `make logs SIM=issac` | both listed |
    | 6 | stop | `make terminate-issac` | both servers and the view |

    The first start in a new container compiles shaders for minutes; `run` waits up to 900 s.

    | Variable | Meaning |
    |---|---|
    | `SCENE` | scene for `run` (default `workbench_pick_place`) and `check` (default `shelf_to_cart_box`) |
    | `AUTO_INSTALL=0` | only check the install, install nothing |
    | `ISSAC_ARGS=--gui` | a window for `check` (**not run**) |
    | `ISSAC_URDF=/workdir/...` | load a URDF instead (**not run**) |
    | `ISSAC_SPEC=...` | exact Isaac Lab package; required on humble |

=== "Real code"

    ```make linenums="19" title="mk/issac.mk, lines 19-23 (settings)"
    --8<-- "mk/issac.mk:19:23"
    ```

    ```make linenums="77" title="mk/issac.mk, lines 77-80 (install what is missing)"
    --8<-- "mk/issac.mk:77:80"
    ```

## 4. Use it

=== "Idea"

    **In one line:** The same HTTP calls work; `issac_view.py` adds what Isaac lacks to match MuJoCo.

    <!-- no-diagram: the table shows what is added -->

    ```bash
    curl -s http://127.0.0.1:22022/scene
    python3 tests/live_smoke.py --url http://127.0.0.1:22022 --agent http://127.0.0.1:21022    # MOVES the sim robot
    ```

    Expected: check lines `ok ...`, then `ok live smoke`. Skills and the dashboard work as in [MuJoCo](mujoco.md#6-drive-it-and-run-a-skill), with API port 21022.

    | What `issac_view.py` adds so Isaac matches MuJoCo | Why |
    |---|---|
    | joint stiffness and damping from MuJoCo's compile | the importer cannot read them; the arms would fall |
    | the ready pose | same start as MuJoCo |
    | a drive on `lift_joint` | PhysX does not treat it as a joint of the robot; the torso would sink |
    | name check in `view.json` | finds missing joints or items |

=== "Real code"

    ```python linenums="86" title="sim/isaac/issac_view.py, lines 86-110 (joint drives from MuJoCo)"
    --8<-- "sim/isaac/issac_view.py:86:110"
    ```

    ```python linenums="113" title="sim/isaac/issac_view.py, lines 113-123 (drive on lift_joint)"
    --8<-- "sim/isaac/issac_view.py:113:123"
    ```

## 5. Re-render an SG2 sim episode

=== "Idea"

    **In one line:** Replay a saved episode's poses through Isaac's renderer.

    ![Re-render an episode](img/sim-isaac-render.svg)

    **Why:** to compare how the two renderers draw the same motion. It does not simulate again.

    The episode comes from [sim demonstrations](sim-data.md). Needs the container with both `mujoco_venv` and `issac_venv`, 12 GB free GPU memory and 25 GB free RAM.

    ```bash
    HANDOVER_SCENE=room bash sim/handover/isaac/run.sh <episode-folder> full
    ```

    Expected: `guard: ...` and `render: ...` lines, then `report: .../sim/out/handover/isaac/<episode>/full/report`.
    The guard stops the render if the GPU or RAM runs out.

=== "Real code"

    ```bash linenums="31" title="sim/handover/isaac/run.sh, lines 31-39 (the steps)"
    --8<-- "sim/handover/isaac/run.sh:31:39"
    ```

    ```python linenums="16" title="sim/handover/isaac/guard.py, lines 16-19 (limits, MiB)"
    --8<-- "sim/handover/isaac/guard.py:16:19"
    ```

## 6. What was measured, and what was not

<!-- no-code: results table -->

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

<!-- no-code: symptom table -->

| Symptom | Cause | Fix |
|---|---|---|
| `SIM=issac not available` | `mk/issac.mk` missing | use a full checkout |
| `ISSAC_SPEC is not set` | humble has no pins | `ROS_DISTRO=jazzy`, or give `ISSAC_SPEC` and `ISSAC_PYTHON` |
| GPU not free | another process computes on it | stop your own job, or `GPU_SHARE=1` |
| `check` ends `FAILED` while `run` is up | one Isaac at a time | `make terminate-issac` first |
| `run` seems stuck | shader compile | wait; see `make logs SIM=issac` |
| start fails naming differences | stage differs from the MuJoCo model | run `make fetch-models`; report the names |
| guard: `only ... MiB of GPU memory free` | re-render needs 12 GB | wait for the other job |

## Sources and status

<!-- no-code: sources list -->

| What | Where |
|---|---|
| Files read | `mk/issac.mk`, `sim/isaac/issac_view.py`, `sim/handover/isaac/run.sh`, `guard.py`, `aiworker_robot/isaac_driver.py`, `docs/isaac.md` |
| **Not run** | every command on this page; measured numbers are quoted from `docs/isaac.md` |
