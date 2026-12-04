# The container family of the robot: ONE container aiworker_<ROS_DISTRO> (image aiworker:<ROS_DISTRO>) serves the robot software and the
# simulators (docs/containers.md). Included by the root Makefile, so the names and variables below are the same everywhere.
# Same pattern as kcare_robot/mk/container.mk, with own names (robot aiworker, slot 1, parent mount /aiworker_parent).
#
#   make install                  image + container aiworker_<distro> if missing, then aiworker_venv inside it (the robot software and the sim API)
#   make install SIM=mujoco       container first (made if missing), then ONLY mujoco_venv (+ aiworker_venv when absent); SIM=issac: ONLY issac_venv
#   make run SIM=mujoco|issac     the simulator in the same container (mk/mujoco.mk, mk/issac.mk); no SIM = the real robot: no launcher yet
#
# The mechanics are one script, sim/scripts/aiworker_container.sh (testable with a fake docker: DOCKER=<program>); this file is the
# variables and the one-line targets.
# ROS_DISTRO, ROS_ID, DOCKER and the ROSENV_* values of sim/docker/ros/<ROS_DISTRO>.env come from mk/common.mk (included first)

# --- the three names: image, container, compose project (one family, one name per release) -----------------------------------
# one name: SIM_CONTAINER (the shared flow's hook); AIWORKER_SIM_CONTAINER is its older spelling
SIM_CONTAINER          ?= $(or $(AIWORKER_SIM_CONTAINER),aiworker_$(ROS_DISTRO))
SIM_CONTAINER          := $(SIM_CONTAINER)
override AIWORKER_SIM_CONTAINER := $(SIM_CONTAINER)
IMAGE                  ?= aiworker:$(ROS_DISTRO)
# the compose project = the container name made one that compose accepts (lowercase letters, digits, - and _)
COMPOSE_PROJECT        := $(shell printf %s '$(AIWORKER_SIM_CONTAINER)' | tr A-Z a-z | tr -c a-z0-9_- _ | sed 's/^[^a-z0-9]*//')

# --- folders: the checkout's parent (read-only in the container), the data folder, the venv root -----------------------------
AIWORKER_DATA_ROOT ?= $(abspath $(CURDIR)/../aiworker_data)
AIWORKER_PARENT    ?= $(abspath $(CURDIR)/..)
# ONE venv root, INSIDE the container's filesystem (no mount): recreating the container means `make install` again
VENV_ROOT          ?= /venv
# AIWORKER_GPU: auto = the GPU overlay (docker-compose.gpu.yml) only when the host has the nvidia runtime; 1 = always; 0 = never
AIWORKER_GPU       ?= auto
# REBUILD=1 builds an image that exists again; RECREATE=1 recreates a container that mounts other code
REBUILD            ?= 0
RECREATE           ?= 0

# every value the script reads, spelled out so that `make -n` shows them (ROS_ID, DOCKER, ROSENV_* come from mk/common.mk)
CONTAINER_ENV = DOCKER="$(DOCKER)" ROS_DISTRO="$(ROS_DISTRO)" AIWORKER_SIM_CONTAINER="$(AIWORKER_SIM_CONTAINER)" IMAGE="$(IMAGE)" \
  COMPOSE_PROJECT="$(COMPOSE_PROJECT)" RUN_DOMAIN_ID="$(ROS_ID)" RMW_IMPLEMENTATION="$(ROSENV_RMW_IMPLEMENTATION)" \
  AIWORKER_PARENT="$(AIWORKER_PARENT)" AIWORKER_DATA_ROOT="$(AIWORKER_DATA_ROOT)" VENV_ROOT="$(VENV_ROOT)" AIWORKER_GPU="$(AIWORKER_GPU)" \
  REBUILD="$(REBUILD)" RECREATE="$(RECREATE)" UID1000_USER="$(ROSENV_UID1000_USER)"
CONTAINER_SH = $(CONTAINER_ENV) bash sim/scripts/aiworker_container.sh

# --- the hooks of robot_body's shared flow (its docs/run_contract.md, mk/container.mk) ------------------------------------------
# the mounts that carry code: a container that reads another checkout is refused (RECREATE=1 recreates it)
SIM_MOUNTS = /sim:$(abspath $(CURDIR)/sim) /aiworker_parent:$(abspath $(AIWORKER_PARENT))
# setup scripts inside the container (setup | check): the robot software's venv first, then the sim's own
SIM_SETUP = /sim/scripts/setup_api.sh
SIM_SETUP_mujoco = /sim/scripts/setup_mujoco.sh
# sizes said before a build or an install (on disk, measured 2026-12-04; Isaac: robot_body's pins)
SIM_IMAGE_SIZE ?= about 3 GB
SIM_SIZE_mujoco ?= about 0.5 GB (aiworker_venv and mujoco_venv)
# what sim/scripts/aiworker_container.sh needs beyond the shared words
SIM_CONTAINER_ENV = $(CONTAINER_ENV) $(if $(filter issac,$(SIM)),$(ISSAC_ENV))
# USE_CURRENT=1 | PYTHON=<path>: the one pip list per kind, then this repo itself (no comment after a value)
SIM_PIP = ROS_DISTRO=$(ROS_DISTRO) bash sim/scripts/install_pkgs.sh robot
SIM_PIP_mujoco = ROS_DISTRO=$(ROS_DISTRO) bash sim/scripts/install_pkgs.sh mujoco
SIM_PIP_issac = ROS_DISTRO=$(ROS_DISTRO) ROBOT_BODY_DIR="$(ROBOT_BODY_DIR)" $(ISSAC_ENV) bash sim/scripts/install_pkgs.sh issac
SIM_PIP_AFTER = @if [ -f pyproject.toml ]; then $(SIM_INSTALL_PY) -m pip install -q -e .; else echo "nothing to install yet: no pyproject.toml"; fi

# what `make install` (the root Makefile) calls without USE_CURRENT: the venv that SIM names (no SIM = the robot's own); recursive on
# purpose, SIM is only final after robot_body's robot.mk
INSTALL_VENV = $(if $(strip $(SIM)),$(or $(filter $(SIM),mujoco issac),$(error unknown SIM=$(SIM): valid: mujoco issac)),aiworker)
# the Isaac pins, setup list and size (robot_body mk/isaac.mk) handed to the script, also for the targets that run without SIM
ISSAC_ENV = SIM_SETUP_issac="$(SIM_SETUP_issac)" SIM_SIZE_issac="$(SIM_SIZE_issac)" ISSAC_SPEC="$(ISSAC_SPEC)" ISSAC_PYTHON="$(ISSAC_PYTHON)" ISSAC_TORCH_SPEC="$(ISSAC_TORCH_SPEC)" \
  ISSAC_TORCH_INDEX="$(ISSAC_TORCH_INDEX)" ISSAC_LAB_SPEC="$(ISSAC_LAB_SPEC)"
INSTALL_CALL = $(if $(filter issac,$(INSTALL_VENV)),$(ISSAC_ENV) )$(CONTAINER_SH) venv-$(INSTALL_VENV)

.PHONY: container-image container-up venv-aiworker venv-mujoco venv-issac container-check
container-image: ## build the image aiworker:<distro> when it is missing
	@$(CONTAINER_SH) image
container-up: ## make or start the container aiworker_<distro> (image first)
	@$(CONTAINER_SH) up
venv-aiworker: ## container first, then aiworker_venv inside it (what plain `make install` does)
	@$(CONTAINER_SH) venv-aiworker
venv-mujoco: ## container first, then mujoco_venv (+ aiworker_venv when absent): what `make install SIM=mujoco` does
	@$(CONTAINER_SH) venv-mujoco
venv-issac: ## container first, then issac_venv (+ aiworker_venv when absent): what `make install SIM=issac` does (needs ISSAC_SPEC)
	@$(ISSAC_ENV) $(CONTAINER_SH) venv-issac
container-check:
	@$(CONTAINER_SH) check
