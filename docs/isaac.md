# Isaac Lab flow (`make run SIM=issac`)

**Status: UNVERIFIED.** Written on a machine with no Isaac Lab, no GPU and no docker. Nothing below has run: not the pip
install, not `import isaaclab`, not the URDF import, not `sim/isaac/issac_view.py`. What is tested (`tests/test_isaac_files.py`):
the make targets in dry-run (`DOCKER=echo`), the refusal without `ISSAC_SPEC`, and that `issac_view.py` imports without Isaac Lab.
Our names are spelled `issac`; NVIDIA's package, module and products keep their own spelling.

## Commands

```bash
make install SIM=issac ISSAC_SPEC='<exact pip spec>' [ISSAC_PYTHON=<x.y>]   # once: container (if missing), then issac_venv + Isaac Lab in it; make build-issac is the same
make run SIM=issac ISSAC_SPEC='<exact pip spec>' ISSAC_URDF=/sim/<model>.urdf   # headless; result sim/out/issac/view.json
make status SIM=issac | make logs SIM=issac | make terminate SIM=issac
```

`ISSAC_SPEC` is never guessed: Isaac Lab releases are tied to one python version and their wheels are several GB. Pick the
release in NVIDIA's installation guide and check the container python (`docker exec <container> python3 -V`).
`run-issac` and `build-issac` stop with a message when it is not set.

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
