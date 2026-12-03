# MuJoCo sim in the container aiworker_<distro> (SIM=mujoco). The names, folders and the container script are in mk/container.mk;
# the scene server runs with mujoco_venv and the API with aiworker_venv, both under /venv in the container (docs/containers.md).
# The scene itself is started INSIDE the container by sim/scripts/run_scene.sh (start|stop|status|logs).

# environment handed to the scene script inside the container
SCENE_PORT ?= $(ROSENV_SCENE_PORT)
SCENE_ENV = -e SCENE=$(SCENE) -e ROBOT=$(ROBOT) -e PORT=$(PORT) -e SCENE_PORT=$(SCENE_PORT) -e ROS_DISTRO=$(ROS_DISTRO) -e ROS_DOMAIN_ID=$(ROS_ID)$(if $(MOTION), -e MOTION=$(MOTION))
# one call of the scene script inside the container (cwd /sim = the sim/ folder)
SCENE_CALL = $(DOCKER) exec -w /sim $(SCENE_ENV) $(AIWORKER_SIM_CONTAINER) bash scripts/run_scene.sh
# IS_RUNNING (the container is running: exit 0) and SIM_GUARDED come from robot_body's mk/sim_guard.mk (included by the Makefile)

.PHONY: build-mujoco run-mujoco terminate-mujoco status-mujoco logs-mujoco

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

# start (or restart) the scene in the container; the missing container and venvs are made first (AUTO_INSTALL=0 skips that); a stopped container is started
run-mujoco: terminate-mujoco $(if $(filter 0,$(AUTO_INSTALL)),,ensure-mujoco)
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
