# Isaac Lab flow (`make run SIM=issac`, `make check SIM=issac`)

## The live service: `make run SIM=issac`

The same two servers, ports and HTTP interface as `SIM=mujoco`: the robot service (`sim/scripts/scene_server.py` with
`BACKEND=issac`, in `issac_venv`, port `SCENE_PORT`: 22022, one port for both releases) and the robot_agent API the dashboard
talks to (port `PORT`, 21022). Over-limit is rejected, cancel and the latched emergency stop work, success is judged
from the measured state. The stage is DERIVED from the compiled MuJoCo scene (`SCENE`, default `workbench_pick_place`;
backend `issac` of `robot.yaml`, driver `aiworker_robot/isaac_driver.py`; robot_body `docs/isaac_service.md`): the start
fails, naming the differences, when the stage differs from the model.

```bash
make run SIM=issac ROS_DISTRO=jazzy                  # ends with RUNNING aiworker issac: ... or FAILED ...
make status SIM=issac | make logs SIM=issac | make terminate-issac      # or: make terminate 21022 22022
# from a worktree, with other code folders and free ports (all must lie in the folder the container mounts):
make run SIM=issac ROS_DISTRO=jazzy AUTO_INSTALL=0 PORT=8141 SCENE_PORT=8142 ROS_ID=72 ROBOT_BODY_DIR=<..> ROBOT_AGENT_DIR=<..>
python3 tests/live_smoke.py --url http://127.0.0.1:<SCENE_PORT> --agent http://127.0.0.1:<PORT>     # MOVES the sim robot
```

- One Isaac at a time: `run` stops the previous live service and view, then robot_body's `mk/isaac/gpu_free.sh`
  refuses to start while another compute process than speaches/ollama uses the GPU (`GPU_SHARE=1` overrides).
- The scripts run from the checkout `make` was called in, as the container sees it (`/workdir/<folder>`). Pid files,
  logs, `parity.json`, `perf.json` and the scene manifest are in `ISSAC_RUN_OUT`, default `$SIM_OUT/issac`: ONE folder
  of the repo for every checkout, so `status` and `terminate` of any checkout see the same service. The view writes to
  its `view/` folder.
- No ROS camera topics: the API polls the cameras over HTTP (`--camera-kind http`).
- The first start in a new container compiles shaders for minutes; `run` waits up to 900 s.

Evidence files (every number from a file the live process wrote):

```bash
RUN_OUT=sim/out/issac      # ISSAC_RUN_OUT, in the main checkout
python3 sim/isaac/evidence.py live --dest <dir> --url http://127.0.0.1:<SCENE_PORT> --run-dir $RUN_OUT/issac_<SCENE_PORT>
make terminate-issac && python3 sim/isaac/evidence.py behaviour --dest <dir> --run-dir $RUN_OUT/suite --port 8173 --robot-body <..>
```

`behaviour` runs `sim/isaac/live_suite.py`: robot_body's shared suite on the same live service built in one process (the
suite injects faults into the driver, which cannot be done over HTTP).

Measured 2026-12-03 (aiworker_jazzy, RTX PRO 5000, `workbench_pick_place`, head moving, cameras polled 45 s): parity 100
compared / 0 differences, 3.0 frames/s on each of the 4 cameras (3 asked), real-time factor 1.0, behaviour suite 10/10.
Since the ready pose is clear of the bench (lift -0.1, 2026-12-04) the paired MuJoCo/Isaac commands from it end with the
same status and code (8 of 8, and 9 of 9 including presses into the bench; some messages differ), parity 100 / 0 and
the behaviour suite 10/10. Before, with the hands inside the bench, a wrist move and a gripper close differed.

## The one-shot view: `make check SIM=issac`

What `run` did before the live service (also with `ISSAC_ARGS=--gui`): load, step, write `view.json`; ends with `FINISHED`.
It never stops the live service: it restarts only its own old view, then wants a free GPU (robot_body's
`mk/isaac/gpu_free.sh`, as `run`; `GPU_SHARE=1` starts anyway). With the live service running it ends with `FAILED`
before anything is installed or started: `make terminate-issac` first if you want the view.

**Status.** The MJCF path below (`--scene`, `--mjcf`) was run for real in the container `aiworker_jazzy` (2026-12-03): conversion, spawn,
200 headless steps, names checked against the MJCF (numbers in the CHANGELOG). The URDF path, the GUI mode, the pip install and the
`make check SIM=issac` wrapper itself were not run in that proof (the wrapper only in dry-run). Tests (`tests/test_isaac_files.py`,
`tests/test_isaac_mjcf.py`): make targets in dry-run (`DOCKER=echo`), the refusal without `ISSAC_SPEC`, `issac_view.py` imports without Isaac Lab,
and the names of Isaac and MuJoCo agree (host, pure python).
Our names are spelled `issac`; NVIDIA's package, module and products keep their own spelling.

## Commands

```bash
make check SIM=issac ROS_DISTRO=jazzy [SCENE=bin_sorting]            # installs what is missing, then loads the MJCF scene (default shelf_to_cart_box) headless; result $ISSAC_RUN_OUT/view/view.json in the container
make check SIM=issac ISSAC_URDF=/workdir/aiworker_robot/sim/<model>.urdf                     # a URDF instead of the scene (no scene, no name check)
make check SIM=issac ... AUTO_INSTALL=0                              # only checks (robot_body's setup_issac.sh check); installs nothing
make install SIM=issac ROS_DISTRO=jazzy                            # the install alone: container (if missing), then issac_venv; make build-issac is the same
make status SIM=issac | make logs SIM=issac | make terminate-issac   (stops the headless view by its pid file; it has no listening port, so `make terminate 21022` does nothing)
```

**`make check SIM=issac` installs by itself** (like `SIM=mujoco`), step `ensure-issac` (robot_body `mk/sh/container.sh ensure-issac`): the container
`aiworker_<distro>` (made when missing, as `make install` does), `aiworker_venv`, then `issac_venv`, installed ONLY when it is missing
or `import isaaclab` fails in it (so a second run installs nothing). When the install starts it prints one notice: about 29 GB, long,
needs the network and the NVIDIA GPU driver, skip with `AUTO_INSTALL=0`. NVIDIA's Omniverse EULA is accepted by default (the owner's standing choice, as in kcare_robot; `OMNI_KIT_ACCEPT_EULA=NO`
switches it off and `run` then starts nothing). `OMNI_KIT_ACCEPT_EULA` is passed
through as before. Dry run: `make -n check SIM=issac ROS_DISTRO=jazzy` shows the step and runs no docker command.

**Pins** (`ISSAC_TORCH_SPEC` + `ISSAC_TORCH_INDEX`, `ISSAC_SPEC`, `ISSAC_LAB_SPEC`, `ISSAC_PYTHON`): installed in that order (torch, Isaac
Sim, Isaac Lab). The command line or environment wins; otherwise robot_body's `mk/isaac/pins.env` applies (jazzy only; with the
source written next to them). There are no humble pins on purpose (python 3.10): on humble
`ISSAC_SPEC` stays required and the run stops with a message before any docker command. `sim/docker/ros/<distro>.env` may override a pin
(none does). `make install SIM=issac USE_CURRENT=1` installs the same pins with robot_body's `setup_issac.sh into`.

## Files

| file | what |
|---|---|
| `mk/issac.mk` | this robot's hooks of the shared run flow, `build-issac`, `check-issac` and the one-shot view's part of `terminate|status|logs`; variables the root Makefile must set are listed at its top (`DOCKER`, `SIM_CONTAINER`) |
| robot_body `mk/isaac/setup_issac.sh` | in the container: makes or checks `/venv/issac_venv` (a named volume shared by robots with the same pins), the shared setup script of every robot; `mk/isaac.mk` there holds the EULA, pins, GPU check and install size |
| `sim/isaac/issac_view.py` | `--scene NAME` / `--mjcf FILE` / `--urdf FILE`: converts to USD, spawns on a ground plane, steps headless, writes `view.json` to `--out` (make: `$ISSAC_RUN_OUT/view/`); Isaac is imported inside `main()` only |
| `sim/isaac/scene_source.py` | pure python: joint and item names an MJCF scene promises (includes resolved); the Isaac run and the tests compare against it |

The venv is separate (no system site packages), so ROS and the MuJoCo tools are not affected. Isaac Lab shares the GPU with
the MuJoCo sim: run one at a time.

## Robot model and scene source: the MJCF (shared with MuJoCo)

`make check SIM=issac` loads `sim/scenes/<SCENE>.xml`, the file MuJoCo's `scene_loader.py` loads: it includes the FFW-BG2 MJCF of the
menagerie (`sim/third_party`, `make fetch-models`), so robot, shelves, cart and items come from one place. `SCENE` is the variable MuJoCo uses; here the
default is `shelf_to_cart_box` when it is not set. `ISSAC_URDF` still wins when given.

Path that works (run for real): Isaac Lab's `MjcfConverter` reads the scene file directly and resolves `<include>` itself, so **no flatten step with
mujoco is needed** (an experiment with the plain file gave the robot and both items). Output: `<out>/usd/<scene>/<scene>.usda`.
What `issac_view.py` adds to make the result match MuJoCo:

- **Drives from MuJoCo's compile.** The importer cannot read the class-default `<position kp= dampratio=>` of this model (it logs "Gain and bias prm
  arrays are not in the expected format"), so the USD joints have no drive and the arms fall. The script compiles the same MJCF with `mujoco` (it is
  in `issac_venv`), reads kp, damping and armature per joint, and gives them to the Isaac Lab actuator.
- **Ready pose.** `READY_POSE` of `scene_loader.py` is the start pose and the target (the same pose MuJoCo starts in).
- **`lift_joint`.** In this MJCF it is a joint from the world to the root link; PhysX does not make that an articulation dof (24 dofs, not 25). It stays a
  joint in the USD; the script adds a USD drive on it, with the ready-pose target, so the torso does not sink. `view.json` lists it as `not_dof`.
- **Names.** `view.json` has `check`: joints and `pick_*` items on the stage against `scene_source.py` (`ok`, `*_missing`, `*_extra`). The 19 actuated
  joints equal `profile/ffw_bg2.yaml` (the other 6 are passive gripper linkage); `tests/test_isaac_mjcf.py` proves that on the host.
- **Drift.** `drift` in `view.json`: largest change per joint over the run and the root position.

Not shared yet in this one-shot view (the live service has all of it, from the compiled model): the gripper-item contact and friction (not tuned for either simulator), the cameras (MuJoCo adds `head_cam`, `wrist_*_cam` in
`scene_loader.py`; Isaac has none), the light and floor look, and the robot_agent bridge (the view has no API, only `view.json`).

In the shared container format (container `aiworker_jazzy`, 2026-12-04) `make run SIM=issac` ended `RUNNING`; the
numbers above were not measured again there.

## Not run

The URDF to USD conversion, GUI mode, the EULA prompt, the pip install in a fresh container, `make check SIM=issac` end to end (dry-run only).
