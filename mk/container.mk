# The container family of the robot: ONE container aiworker_<ROS_DISTRO> (image aiworker:<ROS_DISTRO>) serves the
# robot software and the simulators (docs/containers.md). The image, the compose file and the container script are
# robot_body's (its docs/container_contract.md); this file only declares. Included by the root Makefile.
#
#   make install                  image + container aiworker_<distro> if missing, then aiworker_venv (the robot software)
#   make install SIM=mujoco       the same, then mujoco_venv; SIM=issac: issac_venv
#   make check-deps [SIM=<mode>]  what the venvs have and miss; changes nothing
#   make run SIM=mujoco|issac     the simulator in the same container (mk/mujoco.mk, mk/issac.mk)
#
# ROS_DISTRO, DOCKER and the ROSENV_* values of sim/docker/ros/<ROS_DISTRO>.env come from mk/common.mk (included first).

# --- the names: image and container (one family, one name per release) ---
# one name: SIM_CONTAINER (the shared flow's hook); AIWORKER_SIM_CONTAINER is its older spelling.
# A typed one is kept by the printed stop line (SIM_STOP_ALSO, robot_body mk/sim_flow.mk)
SIM_CONTAINER          ?= $(or $(AIWORKER_SIM_CONTAINER),aiworker_$(ROS_DISTRO))
# resolved once: the two names would refer to each other
SIM_CONTAINER          := $(SIM_CONTAINER)
AIWORKER_SIM_CONTAINER ?= $(SIM_CONTAINER)
IMAGE                  ?= aiworker:$(ROS_DISTRO)
SIM_STOP_ALSO           = AIWORKER_SIM_CONTAINER

# --- what the shared image and venvs get ---
BOX_APT         = sim/docker/ros/common.apt sim/docker/ros/$(ROS_DISTRO).apt
BOX_VENV        = aiworker_venv
BOX_VENV_mujoco = mujoco_venv
BOX_PIP         = sim/requirements/robot.txt
BOX_PIP_mujoco  = sim/requirements/mujoco.txt

# --- data folder on the host (default: next to the checkouts), and the settings of the container ---
# BOX_WORKDIR is robot_body's mk/container.mk: the folder that holds the main checkout (recursive on purpose)
AIWORKER_DATA_ROOT ?= $(BOX_WORKDIR)/aiworker_data
# the parent of the repo is writable in the box, so vla_bin log=True can write ../vla_bin_runs (robot_body default: ro)
BOX_WORKDIR_MODE ?= rw
BOX_DATA = $(AIWORKER_DATA_ROOT):/nas $(AIWORKER_DATA_ROOT)/hf_cache:/hf_cache
BOX_ENV  = MUJOCO_GL=egl RMW_IMPLEMENTATION=$(or $(ROSENV_RMW_IMPLEMENTATION),rmw_fastrtps_cpp) \
  AIWORKER_DATA=/nas/datasets AIWORKER_CKPT=/nas/checkpoints HF_LEROBOT_HOME=/nas/datasets HF_HUB_CACHE=/hf_cache

# sizes said before a build or an install (on disk; Isaac's: robot_body's pins)
SIM_IMAGE_SIZE ?= about 3 GB
SIM_SIZE_mujoco ?= about 0.5 GB (aiworker_venv and mujoco_venv)

# --- USE_CURRENT=1 | PYTHON=<path>: install into a python you already have, then this repo itself ---
# the robot list is robot_body's default SIM_PIP (BOX_PIP); the Isaac pins are its mk/isaac.mk
SIM_PIP_mujoco = ROS_DISTRO=$(ROS_DISTRO) bash sim/scripts/install_pkgs.sh mujoco
SIM_PIP_issac = $(ISSAC_PIP_INTO)
# two recipe lines: link the code folders the robot imports, then this repo itself
define SIM_PIP_AFTER
ROS_DISTRO=$(ROS_DISTRO) bash sim/scripts/install_pkgs.sh link $(SIM_INSTALL_PY)
@if [ -f pyproject.toml ]; then $(SIM_INSTALL_PY) -m pip install -q -e .; else echo "nothing to install yet: no pyproject.toml"; fi
endef

# --- one-line targets over the shared script ---
.PHONY: container-image container-up venv-aiworker venv-mujoco venv-issac container-check
container-image: ## build the image aiworker:<distro> when it is missing or its declaration changed
	@$(CONTAINER_CALL) image
container-up: ## make or start the container aiworker_<distro> (image first)
	@$(CONTAINER_CALL) up
venv-aiworker: ## container first, then aiworker_venv inside it (what plain `make install` does)
	@$(CONTAINER_CALL) install
venv-mujoco venv-issac: venv-%: ## the same as make install SIM=<mode>
	@$(CONTAINER_CALL) install-$*
# target-specific, so that the mode's setup list and size reach the script
venv-mujoco: override SIM := mujoco
venv-issac: override SIM := issac
container-check:
	@$(CONTAINER_CALL) check
