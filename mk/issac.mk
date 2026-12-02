# Isaac Lab in the sim container, in its own venv (docs/isaac.md); included by ../Makefile (-include mk/issac.mk), run from the repo root.
# UNVERIFIED: nothing here has run against a real Isaac Lab (no Isaac Lab, GPU or docker on the machine this was written on).
# Our names are spelled issac (the user's choice); NVIDIA's package, module and docs keep theirs.
#
# Variables the including Makefile must define (the tests define them in a tiny Makefile):
#   DOCKER         the docker command (docker; tests use echo)
#   SIM_CONTAINER  the running sim container name (aiworker_sim_<ROS_DISTRO>)
# Target the including Makefile provides: mujoco-container (named by ISSAC_CONTAINER_TARGET; build-issac runs it before the setup)
# Variables set here (command line / env.local.mk): ISSAC_SPEC (exact pip spec, never guessed), ISSAC_PYTHON (optional x.y),
#   ISSAC_URDF (robot model path inside the container, /sim/...), ISSAC_ARGS (extra args of sim/isaac/issac_view.py)

ISSAC_SPEC   ?=
ISSAC_PYTHON ?=
ISSAC_URDF   ?=
ISSAC_ARGS   ?=
ISSAC_VENV   := /sim/.issac_venv
ISSAC_OUT    := /sim/out/issac
ISSAC_LOG    := $(ISSAC_OUT)/view.log
ISSAC_PID    := $(ISSAC_OUT)/view.pid
ISSAC_CONTAINER_TARGET ?= mujoco-container
ISSAC_GUIDE  := https://docs.nvidia.com/isaaclab/isaac-lab/installation
# the view script: --urdf only when ISSAC_URDF is given (otherwise the script says what is missing)
ISSAC_CMD    := $(ISSAC_VENV)/bin/python isaac/issac_view.py --out $(ISSAC_OUT)/view.json $(if $(ISSAC_URDF),--urdf $(ISSAC_URDF)) $(ISSAC_ARGS)

# build-issac runs its steps in order, also under -j: the spec is checked before the first docker command
ifneq ($(filter build-issac,$(MAKECMDGOALS)),)
.NOTPARALLEL:
endif

.PHONY: build-issac issac-spec issac-setup run-issac terminate-issac status-issac logs-issac

# every recipe line is one self-contained shell command, so it works with or without .ONESHELL
build-issac: issac-spec $(ISSAC_CONTAINER_TARGET) issac-setup
	@echo "[build-issac] ready: Isaac Lab in $(ISSAC_VENV) of the container $(SIM_CONTAINER); next: make run SIM=issac"

# Isaac Lab is version-specific (python of the container) and its wheels are several GB: the spec is never guessed.
issac-spec:
	@if [ -n "$(strip $(ISSAC_SPEC))" ]; then echo "[build-issac] ISSAC_SPEC=$(ISSAC_SPEC)"; exit 0; fi; \
	echo "[build-issac] nothing done: set ISSAC_SPEC, the exact Isaac Lab pip spec (the version is not guessed), for example:"; \
	echo "        make build-issac ISSAC_SPEC='<exact pip spec of the release you chose>' ISSAC_PYTHON=<x.y>"; \
	echo "        the release must support the python of the container: $(DOCKER) exec $(SIM_CONTAINER) python3 -V"; \
	echo "        guide of each release: $(ISSAC_GUIDE)   (more: docs/isaac.md)"; \
	exit 1

# In the container: venv + Isaac Lab (sim/isaac/setup_issac.sh; pip only when import isaaclab fails).
issac-setup:
	@echo "[build-issac] in $(SIM_CONTAINER): setup_issac.sh setup"
	$(DOCKER) exec -e ISSAC_SPEC="$(ISSAC_SPEC)" -e ISSAC_PYTHON="$(ISSAC_PYTHON)" $(SIM_CONTAINER) bash /sim/isaac/setup_issac.sh setup

run-issac:
	@[ -n "$(strip $(ISSAC_SPEC))" ] || { echo "run-issac: ISSAC_SPEC is not set (the exact Isaac Lab pip spec, never guessed): make build-issac ISSAC_SPEC=... first, then make run SIM=issac ISSAC_SPEC=..."; exit 1; }
	$(DOCKER) exec $(SIM_CONTAINER) bash /sim/isaac/setup_issac.sh check
	$(DOCKER) exec -e DISPLAY -e OMNI_KIT_ACCEPT_EULA -e PORT=$(PORT) $(SIM_CONTAINER) bash -c 'mkdir -p $(ISSAC_OUT) && cd /sim && env -u PYTHONPATH -u LD_LIBRARY_PATH setsid nohup $(ISSAC_CMD) > $(ISSAC_LOG) 2>&1 < /dev/null & echo $$! > $(ISSAC_PID)'
	@echo "started issac_view.py in $(SIM_CONTAINER); result sim/out/issac/view.json; log: make logs SIM=issac; stop: make terminate SIM=issac"

# the leading '-' (not shown by make -n): a stopped or missing container means nothing runs, which is not an error
terminate-issac:
	-$(DOCKER) exec $(SIM_CONTAINER) bash -c 'f=$(ISSAC_PID); [ -f $$f ] || { echo "no pid file: nothing started"; exit 0; }; p=$$(cat $$f); kill $$p 2>/dev/null && echo "stopped pid $$p" || echo "pid $$p was not running"; rm -f $$f'

status-issac:
	$(DOCKER) container inspect -f 'container $(SIM_CONTAINER): {{.State.Status}}' $(SIM_CONTAINER)
	$(DOCKER) exec $(SIM_CONTAINER) bash /sim/isaac/setup_issac.sh check
	$(DOCKER) exec $(SIM_CONTAINER) bash -c 'if [ -f $(ISSAC_PID) ] && kill -0 $$(cat $(ISSAC_PID)) 2>/dev/null; then echo "issac_view.py: running"; else echo "issac_view.py: not running"; fi'

logs-issac:
	$(DOCKER) exec $(SIM_CONTAINER) tail -n 40 $(ISSAC_LOG)
