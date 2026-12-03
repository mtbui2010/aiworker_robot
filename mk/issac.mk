# Isaac Lab in the container aiworker_<distro>, in its own venv issac_venv (docs/isaac.md); included by ../Makefile (-include mk/issac.mk), run from the repo root.
# UNVERIFIED: nothing here has run against a real Isaac Lab (no Isaac Lab, GPU or docker on the machine this was written on).
# Our names are spelled issac (the user's choice); NVIDIA's package, module and docs keep theirs.
#
# Variables the including Makefile must define (the tests define them in a tiny Makefile):
#   DOCKER         the docker command (docker; tests use echo)
#   SIM_CONTAINER  the container name (aiworker_<ROS_DISTRO>, mk/container.mk)
# Target the including Makefile provides: venv-issac (mk/container.mk: container first, then issac_venv; build-issac is its alias after the spec check)
# Variables set here (command line / env.local.mk wins): ISSAC_SPEC, ISSAC_TORCH_SPEC, ISSAC_TORCH_INDEX, ISSAC_LAB_SPEC, ISSAC_PYTHON (x.y):
#   their defaults are DATA in sim/docker/ros/<ROS_DISTRO>.env (jazzy only, with the source of each value); empty = no default (humble)
#   AUTO_INSTALL (1): `make check SIM=issac` makes what is missing first (container, aiworker_venv, issac_venv); AUTO_INSTALL=0 only checks
#   ISSAC_URDF (robot model path inside the container, /sim/...), ISSAC_ARGS (extra args of sim/isaac/issac_view.py)

ISSAC_SPEC        ?= $(ROSENV_ISSAC_SPEC)
ISSAC_TORCH_SPEC  ?= $(ROSENV_ISSAC_TORCH_SPEC)
ISSAC_TORCH_INDEX ?= $(ROSENV_ISSAC_TORCH_INDEX)
ISSAC_LAB_SPEC    ?= $(ROSENV_ISSAC_LAB_SPEC)
ISSAC_PYTHON      ?= $(ROSENV_ISSAC_PYTHON)
AUTO_INSTALL      ?= 1
ISSAC_URDF   ?=
ISSAC_ARGS   ?=
# NVIDIA's Omniverse EULA: the owner's standing choice is that it is accepted by default (as in kcare_robot/mk/issac.mk).
# A value from the command line or the environment wins: OMNI_KIT_ACCEPT_EULA=NO (or empty) switches it off.
OMNI_KIT_ACCEPT_EULA ?= YES
export OMNI_KIT_ACCEPT_EULA     # `$(DOCKER) exec -e OMNI_KIT_ACCEPT_EULA` takes it from the environment of make
# the scene Isaac loads, the same name MuJoCo takes in SCENE: shelf_to_cart_box unless SCENE is set on the command line or in the environment
ISSAC_SCENE  := $(if $(filter command line environment,$(origin SCENE)),$(SCENE),shelf_to_cart_box)
# issac_venv lives in the container's own filesystem (VENV_ROOT, default /venv), not in a mounted folder
VENV_ROOT    ?= /venv
ISSAC_VENV   := $(VENV_ROOT)/issac_venv
ISSAC_OUT    := /sim/out/issac
ISSAC_LOG    := $(ISSAC_OUT)/view.log
ISSAC_PID    := $(ISSAC_OUT)/view.pid
ISSAC_GUIDE  := https://docs.nvidia.com/isaaclab/isaac-lab/installation
# the view script: --urdf when ISSAC_URDF is given, otherwise the MJCF scene ISSAC_SCENE (the file MuJoCo loads)
ISSAC_CMD    := $(ISSAC_VENV)/bin/python isaac/issac_view.py --out $(ISSAC_OUT)/view.json $(if $(ISSAC_URDF),--urdf $(ISSAC_URDF),--scene $(ISSAC_SCENE)) $(ISSAC_ARGS)

# build-issac runs its steps in order, also under -j: the spec is checked before the first docker command
ifneq ($(filter build-issac,$(MAKECMDGOALS)),)
.NOTPARALLEL:
endif

.PHONY: build-issac issac-spec ensure-issac run-issac check-issac terminate-issac status-issac logs-issac

# every recipe line is one self-contained shell command, so it works with or without .ONESHELL
build-issac: issac-spec venv-issac ## the same as make install SIM=issac: container first, then issac_venv (needs ISSAC_SPEC)
	@echo "[build-issac] ready: Isaac Lab in $(ISSAC_VENV) of the container $(SIM_CONTAINER); next: make check SIM=issac"

# Isaac Lab is version-specific (python of the container) and its wheels are several GB: the spec is never guessed here; it comes
# from the command line or from the recorded default of the release file (sim/docker/ros/jazzy.env, with its source).
issac-spec:
	@if [ -n "$(strip $(ISSAC_SPEC))" ]; then echo "[build-issac] ISSAC_SPEC=$(ISSAC_SPEC)"; exit 0; fi; \
	echo "[build-issac] nothing done: ISSAC_SPEC is not set, and sim/docker/ros/$(ROS_DISTRO).env has no default (Isaac Lab is jazzy only, python 3.12); set ISSAC_SPEC, the exact Isaac Lab pip spec, for example:"; \
	echo "        make install SIM=issac ISSAC_SPEC='<exact pip spec of the release you chose>' ISSAC_PYTHON=<x.y>"; \
	echo "        the release must support the python of the container: $(DOCKER) exec $(SIM_CONTAINER) python3 -V"; \
	echo "        guide of each release: $(ISSAC_GUIDE)   (more: docs/isaac.md)"; \
	exit 1

# what make check SIM=issac needs, made when missing: the spec is checked first (no docker command without it), then container,
# aiworker_venv and issac_venv (installed only when issac_venv is missing or import isaaclab fails; a notice says it is long)
ensure-issac: issac-spec
	@$(ISSAC_ENV) $(CONTAINER_SH) ensure-issac
	@echo "[ensure-issac] ready: container $(SIM_CONTAINER), aiworker_venv and issac_venv in $(VENV_ROOT)"

# `make run` always means a live service with the robot's HTTP interface. Isaac has none yet, so it says so and fails.
run-issac:
	@echo "run SIM=issac failed: live Isaac service not built yet; one-shot check: make check SIM=issac (ISSAC_ARGS=--gui to watch)"; exit 1

# the one-shot: load the scene in Isaac, write view.json and keep the view until terminate. AUTO_INSTALL=0 only checks the install.
check-issac: $(if $(filter 0,$(AUTO_INSTALL)),,ensure-issac)
	@case "$(OMNI_KIT_ACCEPT_EULA)" in YES|Y|1) echo "NVIDIA Omniverse EULA: accepted by this Makefile (OMNI_KIT_ACCEPT_EULA=$(OMNI_KIT_ACCEPT_EULA); =NO switches it off)";; *) echo "refused: Isaac Sim needs NVIDIA's Omniverse EULA accepted (OMNI_KIT_ACCEPT_EULA=YES); it is switched off here, nothing was started"; exit 1;; esac
	@[ -n "$(strip $(ISSAC_SPEC))" ] || { echo "check-issac: ISSAC_SPEC is not set (no default in sim/docker/ros/$(ROS_DISTRO).env): make install SIM=issac ISSAC_SPEC=... first, then make check SIM=issac ISSAC_SPEC=..."; exit 1; }
	$(DOCKER) exec $(SIM_CONTAINER) bash /sim/isaac/setup_issac.sh check
	$(call PORT_GUARD,$(PORT),issac_view.py)
	$(DOCKER) exec -e DISPLAY -e OMNI_KIT_ACCEPT_EULA -e PORT=$(PORT) $(SIM_CONTAINER) bash -c 'mkdir -p $(ISSAC_OUT) && cd /sim && env -u PYTHONPATH -u LD_LIBRARY_PATH setsid nohup $(ISSAC_CMD) > $(ISSAC_LOG) 2>&1 < /dev/null & echo $$! > $(ISSAC_PID)'
	@echo "started issac_view.py in $(SIM_CONTAINER); result sim/out/issac/view.json; log: make logs SIM=issac; stop: make terminate-issac"

# the leading '-' (not shown by make -n): a stopped or missing container means nothing runs, which is not an error
terminate-issac:
	-$(DOCKER) exec $(SIM_CONTAINER) bash -c 'f=$(ISSAC_PID); [ -f $$f ] || { echo "no pid file: nothing started"; exit 0; }; p=$$(cat $$f); kill $$p 2>/dev/null && echo "stopped pid $$p" || echo "pid $$p was not running"; rm -f $$f'

status-issac:
	$(DOCKER) container inspect -f 'container $(SIM_CONTAINER): {{.State.Status}}' $(SIM_CONTAINER)
	$(DOCKER) exec $(SIM_CONTAINER) bash /sim/isaac/setup_issac.sh check
	$(DOCKER) exec $(SIM_CONTAINER) bash -c 'if [ -f $(ISSAC_PID) ] && kill -0 $$(cat $(ISSAC_PID)) 2>/dev/null; then echo "issac_view.py: running"; else echo "issac_view.py: not running"; fi'

logs-issac:
	$(DOCKER) exec $(SIM_CONTAINER) tail -n 40 $(ISSAC_LOG)

# what `make check` looks at before it says FINISHED: the view has no port, so it must be alive AND have written view.json
# (robot_body's view_probe.sh, run inside the container); RUN_VERDICT_BODY comes from mk/run_verdict.mk
ISSAC_PROBE = $(DOCKER) exec $(SIM_CONTAINER) bash -c "$$(cat $(RUN_VERDICT_BODY)/robot_body/ports/view_probe.sh)" probe $(ISSAC_PID) $(ISSAC_OUT)/view.json $(ISSAC_LOG)
define RUN_SPEC_issac
robot=aiworker
mode=issac
note=Isaac is view only (no API, no control, no port)
check=probe $(ISSAC_PROBE)
log=$(SIM_CONTAINER):$(ISSAC_LOG)
stop=make terminate-issac
timeout=900
endef
