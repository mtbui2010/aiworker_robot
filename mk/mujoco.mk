# MuJoCo sim in the container aiworker_<distro> (SIM=mujoco). The names, folders and the container script are in mk/container.mk;
# the scene server runs with mujoco_venv and the API with aiworker_venv, both under /venv in the container (docs/containers.md).
# The scene itself is started INSIDE the container by sim/scripts/run_scene.sh (start|stop|status|logs).

# environment handed to the scene script inside the container
SCENE_PORT ?= $(ROSENV_SCENE_PORT)
SCENE_ENV = -e SCENE=$(SCENE) -e ROBOT=$(ROBOT) -e PORT=$(PORT) -e SCENE_PORT=$(SCENE_PORT) -e ROS_DISTRO=$(ROS_DISTRO) -e ROS_DOMAIN_ID=$(ROS_ID)$(if $(SCENE_MOTION), -e MOTION=$(SCENE_MOTION))$(if $(GIVEN_API_HOST), -e API_HOST=$(GIVEN_API_HOST))$(if $(SAVED_API_HOST), -e API_SAVED_HOST=$(SAVED_API_HOST))
SCENE_MOTION = $(MOTION)
# API_HOST counts only when given on the make command line or in env.local.mk: one exported in the shell for something
# else must not open the motion API to the network
GIVEN_API_HOST = $(if $(filter command file,$(origin API_HOST)),$(API_HOST))
# who may command (make api-*, robot_body's mk/dashboards.mk): the file of the robot_agent the container mounts; the host
# remembered there by `make api-set HOST=0.0.0.0` opens the API (never the scene server) when no API_HOST is given
API_AGENT_DIR = $(AIWORKER_PARENT)/robot_agent
API_HOST_SAVED = 1
SAVED_API_HOST = $(if $(GIVEN_API_HOST),,$(filter 0.0.0.0,$(API_HOST_NOW)))
# one call of the scene script inside the container (cwd /sim = the sim/ folder)
SCENE_CALL = $(DOCKER) exec -w /sim $(SCENE_ENV) $(AIWORKER_SIM_CONTAINER) bash scripts/run_scene.sh
# IS_RUNNING (the container is running: exit 0) and SIM_GUARDED come from robot_body's mk/sim_guard.mk (included by the Makefile)

.PHONY: build-mujoco run-mujoco terminate-mujoco status-mujoco logs-mujoco check-mujoco declared-robot

# robot.yaml with the variant ROBOT must load and be supported, or nothing is touched (a skeleton is a FAILED line)
declared-robot:
	@env PYTHONPATH=$(ROBOT_BODY_DIR) $(PY) -m robot_body.unified.declaration robot.yaml --robot $(ROBOT) --backend mujoco

# the one-shot check on this host (no docker; needs a python with mujoco: PY=<path>): start the service on a loopback port,
# one move, one rejected move, cancel, stop it (tests/live_smoke.py). CHECK_PORT=0 takes any free port.
CHECK_PORT ?= 0
check-mujoco: declared-robot
	env PYTHONPATH=$(CURDIR):$(ROBOT_BODY_DIR) $(PY) tests/live_smoke.py --port $(CHECK_PORT)

build-mujoco: venv-mujoco ## the same as make install SIM=mujoco: container first, then mujoco_venv (and aiworker_venv when absent)

# Only what is missing is made (the script skips what exists).
# AUTO_INSTALL=0: `make run SIM=mujoco` skips it and only checks that the container exists.
AUTO_INSTALL ?= 1
# The robot model is a download (about 85 MB, Apache-2.0, into the git-ignored sim/third_party); the script clones it only when it is missing.
# FETCH_MODELS=0: ensure-mujoco does not download it (then the scene refuses to start without it).
FETCH_MODELS ?= 1
.PHONY: ensure-mujoco fetch-models

fetch-models: ## download the ROBOTIS MuJoCo robot models once (needs git and the network)
	bash sim/scripts/fetch_models.sh

ensure-mujoco: $(if $(filter 0,$(FETCH_MODELS)),,fetch-models)
	@$(CONTAINER_SH) ensure-mujoco
	@echo "[ensure-mujoco] ready: image $(IMAGE), container $(AIWORKER_SIM_CONTAINER)"

# MOTION: `make run` serves joint states and moves (loopback only: run_scene.sh binds 127.0.0.1 unless API_HOST is given);
# MOTION=0 turns it off. Only this target: run_scene.sh and scene_server.py called by hand keep their default (off).
RUN_MOTION = $(if $(filter undefined,$(origin MOTION)),1,$(MOTION))
run-mujoco: private SCENE_MOTION = $(RUN_MOTION)

# start (or restart) the scene in the container; the missing container and venvs are made first (AUTO_INSTALL=0 skips that); a stopped container is started
run-mujoco: declared-robot terminate-mujoco $(if $(filter 0,$(AUTO_INSTALL)),,ensure-mujoco)
	@$(IS_RUNNING) || { $(DOCKER) container inspect $(AIWORKER_SIM_CONTAINER) >/dev/null 2>&1 \
	  && $(DOCKER) start $(AIWORKER_SIM_CONTAINER) \
	  || { echo "no container $(AIWORKER_SIM_CONTAINER): run make install SIM=mujoco ROS_DISTRO=$(ROS_DISTRO) first, or AUTO_INSTALL=1 (the default) makes it"; exit 1; }; }
	$(call PORT_GUARD,$(SCENE_PORT) $(PORT),the scene and the API)
	@$(SCENE_CALL) start

# stop only the scene this Makefile started (the script's pid file inside the container); the container is left alone
terminate-mujoco:
	@$(call SIM_GUARDED,stop,container $(AIWORKER_SIM_CONTAINER) is not running: nothing to stop)

status-mujoco:
	@$(call SIM_GUARDED,status,container $(AIWORKER_SIM_CONTAINER) is not running)

logs-mujoco:
	@$(call SIM_GUARDED,logs,container $(AIWORKER_SIM_CONTAINER) is not running)

# what `make run` checks before it says RUNNING: the API and the scene server answer (the addresses run_scene.sh binds)
RUN_API_HOST = $(or $(filter-out 0.0.0.0,$(GIVEN_API_HOST)),127.0.0.1)
RUN_SCENE_HOST = $(if $(filter 1,$(RUN_MOTION)),127.0.0.1,$(RUN_API_HOST))
# motion off with API_HOST=0.0.0.0 opens the scene server too: the note says so (the address shown stays 127.0.0.1)
RUN_OPEN_NOTE = $(if $(filter 1,$(RUN_MOTION)),,$(if $(filter 0.0.0.0,$(GIVEN_API_HOST)), (also on the network)))
RUN_MOTION_NOTE = motion $(if $(filter 1,$(RUN_MOTION)),on,off)$(if $(or $(GIVEN_API_HOST),$(SAVED_API_HOST)),$(RUN_OPEN_NOTE), (loopback only))
define RUN_SPEC_mujoco
robot=aiworker
mode=mujoco
api=http://$(RUN_API_HOST):$(PORT)
check=http http://$(RUN_API_HOST):$(PORT)/skills
also=scene http://$(RUN_SCENE_HOST):$(SCENE_PORT)
check=http http://$(RUN_SCENE_HOST):$(SCENE_PORT)/health
note=$(RUN_MOTION_NOTE)
log=$(AIWORKER_SIM_CONTAINER):/sim/out/api_$(PORT).log
stop=make terminate $(PORT) $(SCENE_PORT)
timeout=30
$(call API_REPORT,$(or $(GIVEN_API_HOST),$(SAVED_API_HOST),127.0.0.1))
endef
