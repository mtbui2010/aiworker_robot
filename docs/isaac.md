# Isaac Lab flow (`make check SIM=issac`)

`make run SIM=<mode>` always means a live service with the robot's HTTP interface. Isaac has none yet, so
`make run SIM=issac` ends with `FAILED ... live Isaac service not built yet` and a non-zero exit. What `run` did
before (the view, also with `ISSAC_ARGS=--gui`) is the one-shot `make check SIM=issac`: it ends with `FINISHED`.

**Status.** The MJCF path below (`--scene`, `--mjcf`) was run for real in the container `aiworker_jazzy` (2026-12-03): conversion, spawn,
200 headless steps, names checked against the MJCF (numbers in the CHANGELOG). The URDF path, the GUI mode, the pip install and the
`make check SIM=issac` wrapper itself were not run in that proof (the wrapper only in dry-run). Tests (`tests/test_isaac_files.py`,
`tests/test_isaac_mjcf.py`): make targets in dry-run (`DOCKER=echo`), the refusal without `ISSAC_SPEC`, `issac_view.py` imports without Isaac Lab,
and the names of Isaac and MuJoCo agree (host, pure python).
Our names are spelled `issac`; NVIDIA's package, module and products keep their own spelling.

## Commands

```bash
make check SIM=issac ROS_DISTRO=jazzy [SCENE=bin_sorting]            # installs what is missing, then loads the MJCF scene (default shelf_to_cart_box) headless; result sim/out/issac/view.json
make check SIM=issac ISSAC_URDF=/sim/<model>.urdf                     # a URDF instead of the scene (no scene, no name check)
make check SIM=issac ... AUTO_INSTALL=0                              # only checks (setup_issac.sh check); installs nothing
make install SIM=issac ROS_DISTRO=jazzy                            # the install alone: container (if missing), then issac_venv; make build-issac is the same
make status SIM=issac | make logs SIM=issac | make terminate-issac   (stops the headless view by its pid file; it has no listening port, so `make terminate 8212` does nothing)
```

**`make check SIM=issac` installs by itself** (like `SIM=mujoco`), step `ensure-issac` (`aiworker_container.sh ensure-issac`): the container
`aiworker_<distro>` (made when missing, as `make install` does), `aiworker_venv`, then `issac_venv`, installed ONLY when it is missing
or `import isaaclab` fails in it (so a second run installs nothing). When the install starts it prints one notice: about 29 GB, long,
needs the network and the NVIDIA GPU driver, skip with `AUTO_INSTALL=0`. NVIDIA's Omniverse EULA is accepted by default (the owner's standing choice, as in kcare_robot; `OMNI_KIT_ACCEPT_EULA=NO`
switches it off and `run` then starts nothing). `OMNI_KIT_ACCEPT_EULA` is passed
through as before. Dry run: `make -n check SIM=issac ROS_DISTRO=jazzy` shows the step and runs no docker command.

**Pins** (`ISSAC_TORCH_SPEC` + `ISSAC_TORCH_INDEX`, `ISSAC_SPEC`, `ISSAC_LAB_SPEC`, `ISSAC_PYTHON`): installed in that order (torch, Isaac
Sim, Isaac Lab). The command line or environment wins; otherwise the recorded defaults in `sim/docker/ros/jazzy.env` apply (data, with the
source written next to them: verified on kcare, NOT yet verified for aiworker). `humble.env` has none on purpose (python 3.10): on humble
`ISSAC_SPEC` stays required and the run stops with a message before any docker command. The Makefile reads `KEY=value` lines into
`ROSENV_<KEY>` (values with `=`, `[` and `]` survive: tested), `install_pkgs.sh` and `setup_issac.sh` read the same file when the variable is unset.

## Files

| file | what |
|---|---|
| `mk/issac.mk` | targets `build-issac`, `run-issac` (fails: no live service yet), `check-issac`, `terminate-issac`, `status-issac`, `logs-issac`; variables the root Makefile must set are listed at its top (`DOCKER`, `SIM_CONTAINER`) |
| `sim/isaac/setup_issac.sh` | in the container: checks python, glibc >= 2.35, GPU, Vulkan/EGL; creates `/venv/issac_venv` (inside the container, not a mount) and runs pip (`install_pkgs.sh issac`) only when `import isaaclab` fails |
| `sim/isaac/issac_view.py` | `--scene NAME` / `--mjcf FILE` / `--urdf FILE`: converts to USD, spawns on a ground plane, steps headless, writes `sim/out/issac/view.json`; Isaac is imported inside `main()` only |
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

Not shared yet: the gripper-item contact and friction (not tuned for either simulator), the cameras (MuJoCo adds `head_cam`, `wrist_*_cam` in
`scene_loader.py`; Isaac has none), the light and floor look, and the robot_agent bridge (Isaac has no API, only `view.json`).

## Not run

The URDF to USD conversion, GUI mode, the EULA prompt, the pip install in a fresh container, `make check SIM=issac` end to end (dry-run only).
