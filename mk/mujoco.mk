# MuJoCo sim in a docker container (SIM=mujoco). Pattern taken from kcare_sim/mk/mujoco.mk, with own names:
# base image aiworker-base:<distro>, sim image aiworker-sim:<distro>, container aiworker_sim_<distro>.
# The scene itself is started INSIDE the container by sim/scripts/run_scene.sh (start|stop|status|logs).

IMAGE      ?= aiworker-sim:$(ROS_DISTRO)
BASE_IMAGE ?= aiworker-base:$(ROS_DISTRO)
AIWORKER_SIM_CONTAINER ?= aiworker_sim_$(ROS_DISTRO)
# the name mk/issac.mk uses for the same container (both sims run in the one container of the release)
SIM_CONTAINER ?= $(AIWORKER_SIM_CONTAINER)
COMPOSE_PROJECT ?= aiworker_sim_$(ROS_DISTRO)
# REBUILD=1 rebuilds images that already exist
REBUILD ?= 0
# data folder (datasets, checkpoints, HF cache) next to the checkout; mounted as /nas in the container
AIWORKER_DATA_ROOT ?= $(abspath $(CURDIR)/../aiworker_data)
AIWORKER_PARENT    ?= $(abspath $(CURDIR)/..)

# build args shared by both images: the release file decides the pins
BASE_ARGS := --build-arg ROS_DISTRO=$(ROS_DISTRO) --build-arg UID1000_USER=$(ROSENV_UID1000_USER)
SIM_ARGS  := --build-arg ROS_DISTRO=$(ROS_DISTRO) --build-arg BASE_IMAGE=$(BASE_IMAGE) --build-arg NUMPY_PIN=$(ROSENV_NUMPY_PIN) \
             --build-arg SCIPY_PIN=$(ROSENV_SCIPY_PIN) --build-arg SETUPTOOLS_PIN=$(ROSENV_SETUPTOOLS_PIN) \
             --build-arg "PIP_EXTRA_FLAGS=$(ROSENV_PIP_EXTRA_FLAGS)"
# environment handed to the scene script inside the container
SCENE_PORT ?= $(ROSENV_SCENE_PORT)
SCENE_ENV := -e SCENE=$(SCENE) -e ROBOT=$(ROBOT) -e PORT=$(PORT) -e SCENE_PORT=$(SCENE_PORT) -e ROS_DISTRO=$(ROS_DISTRO) -e ROS_DOMAIN_ID=$(ROS_ID)
# one call of the scene script inside the container (cwd /sim = the sim/ folder)
SCENE_CALL = $(DOCKER) exec -w /sim $(SCENE_ENV) $(AIWORKER_SIM_CONTAINER) bash scripts/run_scene.sh
# the compose call that creates the container (its variables in one place)
COMPOSE_UP = AIWORKER_SIM_CONTAINER=$(AIWORKER_SIM_CONTAINER) ROS_DISTRO=$(ROS_DISTRO) ROS_DOMAIN_ID=$(ROS_ID) \
             RMW_IMPLEMENTATION=$(ROSENV_RMW_IMPLEMENTATION) AIWORKER_DATA_ROOT=$(AIWORKER_DATA_ROOT) AIWORKER_PARENT=$(AIWORKER_PARENT) \
             $(DOCKER) compose -p $(COMPOSE_PROJECT) -f sim/docker-compose.local.yml up -d
# shell test: the container is running (exit 0) or not
IS_RUNNING = [ "$$($(DOCKER) container inspect -f '{{.State.Status}}' $(AIWORKER_SIM_CONTAINER) 2>/dev/null)" = running ]

.PHONY: build-mujoco mujoco-base mujoco-image mujoco-container data-dir run-mujoco terminate-mujoco status-mujoco logs-mujoco

build-mujoco: mujoco-base mujoco-image data-dir mujoco-container ## build the images and the container of the MuJoCo sim (steps skip what exists)

mujoco-base:
	@$(DOCKER) image inspect $(BASE_IMAGE) >/dev/null 2>&1 && [ "$(REBUILD)" != 1 ] \
	  && echo "base image $(BASE_IMAGE): exists, kept (REBUILD=1 rebuilds)" \
	  || $(DOCKER) build -t $(BASE_IMAGE) -f sim/docker/Dockerfile.base $(BASE_ARGS) sim/docker

mujoco-image:
	@$(DOCKER) image inspect $(IMAGE) >/dev/null 2>&1 && [ "$(REBUILD)" != 1 ] \
	  && echo "image $(IMAGE): exists, kept (REBUILD=1 rebuilds)" \
	  || $(DOCKER) build -t $(IMAGE) -f sim/docker/Dockerfile.sim $(SIM_ARGS) sim/docker

data-dir: ## create the data folder (AIWORKER_DATA_ROOT) so docker does not create it owned by root
	@mkdir -p "$(AIWORKER_DATA_ROOT)/hf_cache" && echo "data folder: $(AIWORKER_DATA_ROOT)"

mujoco-container: ## create the container (kept when it exists)
	@$(DOCKER) container inspect $(AIWORKER_SIM_CONTAINER) >/dev/null 2>&1 \
	  && echo "container $(AIWORKER_SIM_CONTAINER): exists, kept" \
	  || $(COMPOSE_UP)

# Only what is missing is built (every build step skips what exists), as kcare_sim's ensure-mujoco does.
# AUTO_INSTALL=0: `make run` skips it and only checks that the container exists.
AUTO_INSTALL ?= 1
# The robot model is a download (about 85 MB, Apache-2.0, into the git-ignored sim/third_party); the script clones it only when it is missing.
# FETCH_MODELS=0: ensure-mujoco does not download it (then the scene refuses to start without it).
FETCH_MODELS ?= 1
.PHONY: ensure-mujoco fetch-models setup-api

fetch-models: ## download the ROBOTIS MuJoCo robot models once (needs git and the network)
	bash sim/scripts/fetch_models.sh

# One call of the API environment script in the container (it needs the network for pip, once)
API_SETUP_CALL = $(DOCKER) exec -w /sim $(AIWORKER_SIM_CONTAINER) bash scripts/setup_api.sh
API_PYTHON = /sim/.aiworker_venv/bin/python

ensure-mujoco: build-mujoco $(if $(filter 0,$(FETCH_MODELS)),,fetch-models)
	@$(IS_RUNNING) || $(DOCKER) start $(AIWORKER_SIM_CONTAINER) >/dev/null
	@$(DOCKER) exec $(AIWORKER_SIM_CONTAINER) test -x $(API_PYTHON) >/dev/null 2>&1 \
	  || { echo "[ensure-mujoco] API venv missing in $(AIWORKER_SIM_CONTAINER): setup_api.sh (pip, network)"; $(API_SETUP_CALL) setup; }
	@echo "[ensure-mujoco] ready: image $(IMAGE), container $(AIWORKER_SIM_CONTAINER)"

setup-api: ## make (or complete) the API venv in the container: pip install + link robot_agent, embodiplan, aiworker_robot
	@$(IS_RUNNING) || $(DOCKER) start $(AIWORKER_SIM_CONTAINER) >/dev/null
	$(API_SETUP_CALL) setup

# start (or restart) the scene in the container; the missing image/container is built first (AUTO_INSTALL=0 skips that); a stopped container is started
run-mujoco: terminate-mujoco $(if $(filter 0,$(AUTO_INSTALL)),,ensure-mujoco)
	@$(IS_RUNNING) || { $(DOCKER) container inspect $(AIWORKER_SIM_CONTAINER) >/dev/null 2>&1 \
	  && $(DOCKER) start $(AIWORKER_SIM_CONTAINER) \
	  || { echo "no container $(AIWORKER_SIM_CONTAINER): run make build-mujoco ROS_DISTRO=$(ROS_DISTRO) first, or AUTO_INSTALL=1 (the default) builds it"; exit 1; }; }
	@$(SCENE_CALL) start

# stop only the scene this Makefile started (the script's pid file inside the container); the container is left alone
terminate-mujoco:
	@if $(IS_RUNNING); then $(SCENE_CALL) stop; else echo "container $(AIWORKER_SIM_CONTAINER) is not running: nothing to stop"; fi

status-mujoco:
	@if $(IS_RUNNING); then $(SCENE_CALL) status; else echo "container $(AIWORKER_SIM_CONTAINER) is not running"; fi

logs-mujoco:
	@if $(IS_RUNNING); then $(SCENE_CALL) logs; else echo "container $(AIWORKER_SIM_CONTAINER) is not running"; fi
