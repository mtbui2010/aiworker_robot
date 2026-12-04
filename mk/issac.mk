# Isaac Lab in the container aiworker_<distro>, in its own venv issac_venv (docs/isaac.md); included by ../Makefile (-include mk/issac.mk), run from the repo root.
# `make run SIM=issac` = the live service (scene server on Isaac + API, as SIM=mujoco); `make check SIM=issac` = the one-shot view.
# Our names are spelled issac (the user's choice); NVIDIA's package, module and docs keep theirs.
#
# Variables the including Makefile must define (the tests define them in a tiny Makefile):
#   DOCKER         the docker command (docker; tests use echo)
#   SIM_CONTAINER  the container name (aiworker_<ROS_DISTRO>, mk/container.mk)
# Target the including Makefile provides: venv-issac (mk/container.mk: container first, then issac_venv; build-issac is its alias after the spec check)
# Variables set here (command line / env.local.mk wins): ISSAC_SPEC, ISSAC_TORCH_SPEC, ISSAC_TORCH_INDEX, ISSAC_LAB_SPEC, ISSAC_PYTHON (x.y):
#   their defaults are DATA in sim/docker/ros/<ROS_DISTRO>.env (jazzy only, with the source of each value); empty = no default (humble)
#   ISSAC_RUN_OUT (/tmp/aiworker_issac/<checkout path, "/" as "_">, in the container): pid files, logs, parity.json and
#     perf.json of the live service, and in view/ those of the one-shot view; a checkout stops only what it started
#   ROBOT_AGENT_DIR (mk/mujoco.mk: env or command line, else the importable one, else ../robot_agent): the robot_agent
#     the live service's API runs; it must lie under AIWORKER_PARENT
#   AUTO_INSTALL (1): `make run|check SIM=issac` makes what is missing first (container, aiworker_venv, issac_venv); AUTO_INSTALL=0 only checks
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
# Run folder in the container's own filesystem, one per checkout: the code folders are mounted read-only, /sim is the
# owner's main checkout, and every checkout shares the container, so a shared folder would let one stop another's run.
ISSAC_RUN_OUT ?= /tmp/aiworker_issac/$(subst /,_,$(CURDIR))
ISSAC_OUT    := $(ISSAC_RUN_OUT)/view
ISSAC_LOG    := $(ISSAC_OUT)/view.log
ISSAC_PID    := $(ISSAC_OUT)/view.pid
ISSAC_GUIDE  := https://docs.nvidia.com/isaaclab/isaac-lab/installation
# the view script: --urdf when ISSAC_URDF is given, otherwise the MJCF scene ISSAC_SCENE (the file MuJoCo loads)
ISSAC_CMD    := $(ISSAC_VENV)/bin/python isaac/issac_view.py --out $(ISSAC_OUT)/view.json $(if $(ISSAC_URDF),--urdf $(ISSAC_URDF),--scene $(ISSAC_SCENE)) $(ISSAC_ARGS)

# build-issac runs its steps in order, also under -j: the spec is checked before the first docker command
ifneq ($(filter build-issac,$(MAKECMDGOALS)),)
.NOTPARALLEL:
endif

.PHONY: build-issac issac-spec ensure-issac check-issac

# ----- the live service -----
# The scripts run from THIS checkout, as the container sees it: the folder that holds the checkouts is mounted at
# ISSAC_CONTAINER_PARENT (read-only), so a worktree runs its own code and nothing is written next to it.
ISSAC_CONTAINER_PARENT ?= /aiworker_parent
AIWORKER_PARENT ?= $(abspath $(CURDIR)/..)
in_container = $(patsubst $(abspath $(AIWORKER_PARENT))/%,$(ISSAC_CONTAINER_PARENT)/%,$(abspath $(1)))
ROBOT_BODY_DIR ?= $(abspath $(CURDIR)/../robot_body)
ROBOT_AGENT_DIR ?= $(AIWORKER_PARENT)/robot_agent
ISSAC_REPO_IN = $(call in_container,$(CURDIR))
ISSAC_BODY_IN = $(call in_container,$(ROBOT_BODY_DIR))
ISSAC_AGENT_IN = $(call in_container,$(ROBOT_AGENT_DIR))
ISSAC_MOTION = $(if $(filter undefined,$(origin MOTION)),1,$(MOTION))
ISSAC_LIVE_ENV = -e BACKEND=issac -e SCENE=$(SCENE) -e ROBOT=$(ROBOT) -e PORT=$(PORT) -e SCENE_PORT=$(SCENE_PORT) -e ROS_DISTRO=$(ROS_DISTRO) \
  -e ROS_DOMAIN_ID=$(ROS_ID) -e MOTION=$(ISSAC_MOTION)$(if $(GIVEN_API_HOST), -e API_HOST=$(GIVEN_API_HOST))$(if $(SAVED_API_HOST), -e API_SAVED_HOST=$(SAVED_API_HOST))$(if $(CONTAINER_API_FILE), -e ROBOT_API_FILE=$(CONTAINER_API_FILE)) -e OMNI_KIT_ACCEPT_EULA \
  -e RUN_OUT=$(ISSAC_RUN_OUT) -e AIWORKER_REPO=$(ISSAC_REPO_IN) -e ROBOT_BODY_DIR=$(ISSAC_BODY_IN) -e ROBOT_AGENT_DIR=$(ISSAC_AGENT_IN)
ISSAC_LIVE_CALL = $(DOCKER) exec $(ISSAC_LIVE_ENV) $(SIM_CONTAINER) bash $(ISSAC_REPO_IN)/sim/scripts/run_scene.sh
NVIDIA_SMI ?= nvidia-smi
ISSAC_EULA_CHECK = @case "$(OMNI_KIT_ACCEPT_EULA)" in YES|Y|1) echo "NVIDIA Omniverse EULA: accepted by this Makefile (OMNI_KIT_ACCEPT_EULA=$(OMNI_KIT_ACCEPT_EULA); =NO switches it off)";; *) echo "refused: Isaac Sim needs NVIDIA's Omniverse EULA accepted (OMNI_KIT_ACCEPT_EULA=YES); it is switched off here, nothing was started"; exit 1;; esac

# the three folders the live service runs must be inside the folder the container mounts
ISSAC_FOLDERS_CHECK = for d in "$(ISSAC_REPO_IN)" "$(ISSAC_BODY_IN)" "$(ISSAC_AGENT_IN)"; do case "$$d" in $(ISSAC_CONTAINER_PARENT)/*) ;; \
  *) echo "run SIM=issac: $$d is not under $(AIWORKER_PARENT), the folder the container mounts (ROBOT_BODY_DIR, ROBOT_AGENT_DIR)"; exit 1;; esac; done

# ----- hooks of robot_body's shared run flow (its docs/run_contract.md); EULA, release, GPU check and size: its mk/isaac.mk
ISSAC_BODY_IN_CONTAINER = $(ISSAC_BODY_IN)
SIM_SETUP_issac = /sim/scripts/setup_api.sh $(ISSAC_SETUP_SCRIPT)
SIM_CALL_issac = $(ISSAC_LIVE_CALL)
SIM_PORTS_issac = $(SCENE_PORT) $(PORT)
SIM_PRE_issac = $(if $(filter 0,$(FETCH_MODELS)),,fetch-models)
SIM_CHECK_issac = check-issac
SIM_REFUSE_MORE_issac = $(ISSAC_FOLDERS_CHECK)
SIM_WARN_issac = $(API_UNSEEN_NOTE)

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

# Without the shared flow (SIM_FLOW_MODES) the robot brings its own run|terminate|status|logs.
ifeq ($(filter issac,$(SIM_FLOW_MODES)),)
.PHONY: run-issac terminate-issac status-issac logs-issac declared-robot-issac

# as declared-robot of SIM=mujoco: the variant must load with backend issac and be supported, or nothing is touched
declared-robot-issac:
	@env PYTHONPATH=$(ROBOT_BODY_DIR) $(or $(PY),python3) -m robot_body.unified.declaration robot.yaml --robot $(ROBOT) --backend issac

# `make run` is the live service: stop the previous one, one Isaac at a time on a free GPU, then the same two servers
# and ports as SIM=mujoco (the API on PORT, the robot service on SCENE_PORT), both from this checkout.
run-issac: declared-robot-issac $(if $(filter 0,$(AUTO_INSTALL)),,ensure-issac $(if $(filter 0,$(FETCH_MODELS)),,fetch-models)) terminate-issac
	$(ISSAC_EULA_CHECK)
	@for d in "$(ISSAC_REPO_IN)" "$(ISSAC_BODY_IN)" "$(ISSAC_AGENT_IN)"; do case "$$d" in $(ISSAC_CONTAINER_PARENT)/*) ;; \
	  *) echo "run SIM=issac: $$d is not under $(AIWORKER_PARENT), the folder the container mounts (ROBOT_BODY_DIR, ROBOT_AGENT_DIR)"; exit 1;; esac; done
	NVIDIA_SMI=$(NVIDIA_SMI) bash sim/isaac/gpu_free.sh
	$(DOCKER) exec -e SIM_ROOT=$(ISSAC_REPO_IN)/sim $(SIM_CONTAINER) bash $(ISSAC_REPO_IN)/sim/isaac/setup_issac.sh check
	$(call PORT_GUARD,$(SCENE_PORT) $(PORT),the Isaac scene and the API)
	@$(API_UNSEEN_NOTE)
	$(ISSAC_LIVE_CALL) start

# the leading '-' (not shown by make -n): a stopped or missing container means nothing runs, which is not an error
terminate-issac:
	-$(ISSAC_LIVE_CALL) stop
	-$(DOCKER) exec $(SIM_CONTAINER) bash -c 'f=$(ISSAC_PID); [ -f $$f ] || { echo "no pid file: nothing started"; exit 0; }; p=$$(cat $$f); kill $$p 2>/dev/null && echo "stopped pid $$p" || echo "pid $$p was not running"; rm -f $$f'

status-issac:
	$(DOCKER) container inspect -f 'container $(SIM_CONTAINER): {{.State.Status}}' $(SIM_CONTAINER)
	$(DOCKER) exec $(SIM_CONTAINER) bash /sim/isaac/setup_issac.sh check
	$(DOCKER) exec $(SIM_CONTAINER) bash -c 'if [ -f $(ISSAC_PID) ] && kill -0 $$(cat $(ISSAC_PID)) 2>/dev/null; then echo "issac_view.py: running"; else echo "issac_view.py: not running"; fi'
	$(ISSAC_LIVE_CALL) status

logs-issac:
	$(ISSAC_LIVE_CALL) logs
	-$(DOCKER) exec $(SIM_CONTAINER) tail -n 40 $(ISSAC_LOG)
else
# The flow's own recipes call the live service only; these add the one-shot view of `make check SIM=issac` to them.
.PHONY: stop-issac-view status-issac-view logs-issac-view
terminate-issac: stop-issac-view
status-issac: status-issac-view
logs-issac: logs-issac-view

ISSAC_STOP_VIEW = if $(IS_RUNNING); then $(DOCKER) exec $(SIM_CONTAINER) bash -c 'f=$(ISSAC_PID); [ -f $$f ] || exit 0; p=$$(cat $$f); kill $$p 2>/dev/null && echo "stopped the view, pid $$p"; rm -f $$f'; fi
# `make run SIM=issac` stops a left-over view too: it holds the GPU the live service needs
SIM_STOP_MORE_issac = $(ISSAC_STOP_VIEW)

stop-issac-view:
	@$(ISSAC_STOP_VIEW)

status-issac-view:
	@if $(IS_RUNNING); then $(DOCKER) exec $(SIM_CONTAINER) bash -c 'if [ -f $(ISSAC_PID) ] && kill -0 $$(cat $(ISSAC_PID)) 2>/dev/null; then echo "issac_view.py: running"; else echo "issac_view.py: not running"; fi'; fi

logs-issac-view:
	@if $(IS_RUNNING); then $(DOCKER) exec $(SIM_CONTAINER) bash -c 'if [ -f $(ISSAC_LOG) ]; then tail -n 40 $(ISSAC_LOG); fi'; fi
endif

# the one-shot: load the scene in Isaac, write view.json and keep the view until terminate. AUTO_INSTALL=0 only checks the install.
check-issac: $(if $(filter 0,$(AUTO_INSTALL)),,ensure-issac)
	$(ISSAC_EULA_CHECK)
	@[ -n "$(strip $(ISSAC_SPEC))" ] || { echo "check-issac: ISSAC_SPEC is not set (no default in sim/docker/ros/$(ROS_DISTRO).env): make install SIM=issac ISSAC_SPEC=... first, then make check SIM=issac ISSAC_SPEC=..."; exit 1; }
	$(DOCKER) exec $(SIM_CONTAINER) bash /sim/isaac/setup_issac.sh check
	$(call PORT_GUARD,$(PORT),issac_view.py)
	$(DOCKER) exec -e DISPLAY -e OMNI_KIT_ACCEPT_EULA -e PORT=$(PORT) $(SIM_CONTAINER) bash -c 'mkdir -p $(ISSAC_OUT) && cd /sim && env -u PYTHONPATH -u LD_LIBRARY_PATH PYTHONDONTWRITEBYTECODE=1 setsid nohup $(ISSAC_CMD) > $(ISSAC_LOG) 2>&1 < /dev/null & echo $$! > $(ISSAC_PID)'
	@echo "started issac_view.py in $(SIM_CONTAINER); result $(SIM_CONTAINER):$(ISSAC_OUT)/view.json; log: make logs SIM=issac; stop: make terminate-issac"

# what `make run` checks before it says RUNNING: the API and the Isaac scene server answer
ifeq ($(filter check,$(MAKECMDGOALS)),)
define RUN_SPEC_issac
robot=aiworker
mode=issac
api=http://$(RUN_API_HOST):$(PORT)
check=http http://$(RUN_API_HOST):$(PORT)/skills
also=scene http://$(RUN_SCENE_HOST):$(SCENE_PORT)
check=http http://$(RUN_SCENE_HOST):$(SCENE_PORT)/health
note=$(RUN_MOTION_NOTE)
log=$(SIM_CONTAINER):$(ISSAC_RUN_OUT)/issac_scene_$(SCENE_PORT).log
stop=make terminate-issac
timeout=60
$(if $(API_ENFORCED),$(call API_REPORT,$(or $(GIVEN_API_HOST),$(SAVED_API_HOST),127.0.0.1)))
endef
else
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
endif
