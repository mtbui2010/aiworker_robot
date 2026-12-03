# Isaac Lab flow (`make run SIM=issac`)

**Status: UNVERIFIED.** Written on a machine with no Isaac Lab, no GPU and no docker. Nothing below has run: not the pip
install, not `import isaaclab`, not the URDF import, not `sim/isaac/issac_view.py`. What is tested (`tests/test_isaac_files.py`):
the make targets in dry-run (`DOCKER=echo`), the refusal without `ISSAC_SPEC`, and that `issac_view.py` imports without Isaac Lab.
Our names are spelled `issac`; NVIDIA's package, module and products keep their own spelling.

## Commands

```bash
make run SIM=issac ROS_DISTRO=jazzy ISSAC_URDF=/sim/<model>.urdf   # installs what is missing, then runs headless; result sim/out/issac/view.json
make run SIM=issac ... AUTO_INSTALL=0                              # only checks (setup_issac.sh check); installs nothing
make install SIM=issac ROS_DISTRO=jazzy                            # the install alone: container (if missing), then issac_venv; make build-issac is the same
make status SIM=issac | make logs SIM=issac | make terminate-issac   (stops the headless view by its pid file; it has no listening port, so `make terminate 8212` does nothing)
```

**`make run SIM=issac` installs by itself** (like `SIM=mujoco`), step `ensure-issac` (`aiworker_container.sh ensure-issac`): the container
`aiworker_<distro>` (made when missing, as `make install` does), `aiworker_venv`, then `issac_venv`, installed ONLY when it is missing
or `import isaaclab` fails in it (so a second run installs nothing). When the install starts it prints one notice: about 29 GB, long,
needs the network and the NVIDIA GPU driver, skip with `AUTO_INSTALL=0`. The EULA is not accepted for you: `OMNI_KIT_ACCEPT_EULA` is passed
through as before. Dry run: `make -n run SIM=issac ROS_DISTRO=jazzy` shows the step and runs no docker command.

**Pins** (`ISSAC_TORCH_SPEC` + `ISSAC_TORCH_INDEX`, `ISSAC_SPEC`, `ISSAC_LAB_SPEC`, `ISSAC_PYTHON`): installed in that order (torch, Isaac
Sim, Isaac Lab). The command line or environment wins; otherwise the recorded defaults in `sim/docker/ros/jazzy.env` apply (data, with the
source written next to them: verified on kcare, NOT yet verified for aiworker). `humble.env` has none on purpose (python 3.10): on humble
`ISSAC_SPEC` stays required and the run stops with a message before any docker command. The Makefile reads `KEY=value` lines into
`ROSENV_<KEY>` (values with `=`, `[` and `]` survive: tested), `install_pkgs.sh` and `setup_issac.sh` read the same file when the variable is unset.

## Files

| file | what |
|---|---|
| `mk/issac.mk` | targets `build-issac`, `run-issac`, `terminate-issac`, `status-issac`, `logs-issac`; variables the root Makefile must set are listed at its top (`DOCKER`, `SIM_CONTAINER`) |
| `sim/isaac/setup_issac.sh` | in the container: checks python, glibc >= 2.35, GPU, Vulkan/EGL; creates `/venv/issac_venv` (inside the container, not a mount) and runs pip (`install_pkgs.sh issac`) only when `import isaaclab` fails |
| `sim/isaac/issac_view.py` | loads the robot URDF on a ground plane, steps headless, writes `sim/out/issac/view.json`; Isaac is imported inside `main()` only |

The venv is separate (no system site packages), so ROS and the MuJoCo tools are not affected. Isaac Lab shares the GPU with
the MuJoCo sim: run one at a time.

## Robot model source

The model comes from the profile / scenes streams (`ISSAC_URDF`); this flow does not choose it. The ROBOTIS-GIT/robotis_lab
page (read once on the web; it now presents itself under another repo name) describes RL/IL tasks for ROBOTIS robots in Isaac
and refers to the `ai_worker` repo for bring-up, but does not say where its USD/URDF assets come from. So the asset source for
Isaac is not confirmed: not run, not checked. Its pinned Isaac versions are in its own README; none is copied here.

## Not run

pip install, `import isaaclab`, URDF to USD conversion, articulation spawn, stepping, EULA prompt, GUI mode, any docker command.
