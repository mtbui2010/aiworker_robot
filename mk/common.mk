# Shared variables and checks of the Makefile: which sim, which ROS 2 release, which robot (docs/commands.md).
# Pattern taken from kcare_sim/Makefile (own names; nothing here is shared with that repo).

# the sims this Makefile can drive; mk/<name>.mk holds the targets of each
SIM_MODES := mujoco issac
# goals other than help need valid settings; `make help` always works, even with a wrong value
CHECK_GOALS := $(filter-out help,$(MAKECMDGOALS))

# SIM: empty = the REAL robot (no launcher in this repo yet: run/terminate/status/logs refuse); mujoco|issac = a simulator.
# The sim starts only with SIM=<mode> or through the sim goals (they mean SIM=mujoco unless SIM is given).
# ROS_DISTRO no longer implies a sim: the SIM must be named.
SIM_GOALS := sim sim-terminate sim-status sim-logs
RUN_GOALS := run terminate status logs
NO_LAUNCHER := real robot: no launcher wired yet (needs robot_body HardwareBackend transport); use SIM=mujoco or make sim
ifeq ($(origin SIM),undefined)
  # a sim goal selects the MuJoCo sim; any other goal leaves SIM empty (the real robot)
  SIM := $(if $(filter $(SIM_GOALS),$(MAKECMDGOALS)),mujoco)
endif
# the real robot has no launcher: stop before any recipe runs (no docker, no port, no kill by name)
ifeq ($(SIM),)
  ifneq ($(filter $(RUN_GOALS),$(MAKECMDGOALS)),)
    $(error $(NO_LAUNCHER))
  endif
endif
ifneq ($(CHECK_GOALS),)
  ifneq ($(SIM),)
    ifeq ($(filter $(SIM),$(SIM_MODES)),)
      $(error unknown SIM=$(SIM): use one of: $(SIM_MODES)$(if $(filter isaac isaaclab,$(SIM)), (spelled issac here)))
    endif
  endif
endif

# ROS 2 release: one file sim/docker/ros/<ROS_DISTRO>.env, read into ROSENV_<KEY> variables below
ROS_DISTRO ?= humble
ROS_ENV    := sim/docker/ros/$(ROS_DISTRO).env
ROS_KNOWN  := $(basename $(notdir $(wildcard sim/docker/ros/*.env)))
ifeq ($(wildcard $(ROS_ENV)),)
  ifneq ($(CHECK_GOALS),)
    $(error unknown ROS_DISTRO=$(ROS_DISTRO): no $(ROS_ENV) (known: $(ROS_KNOWN)))
  endif
else
  # every KEY=value line (comments skipped) becomes ROSENV_KEY := value
  $(foreach kv,$(shell grep -v '^[[:space:]]*\#' $(ROS_ENV)),$(eval ROSENV_$(firstword $(subst =, ,$(kv))) := $(patsubst $(firstword $(subst =, ,$(kv)))=%,%,$(kv))))
endif
export ROS_DISTRO

# robot: its facts live in profile/<ROBOT>.yaml (PROFILE_DIR is a variable so tests can point it at a made-up folder)
ROBOT       ?= ffw_bg2
PROFILE_DIR ?= profile
ifneq ($(filter run terminate status logs,$(MAKECMDGOALS)),)
  ifeq ($(wildcard $(PROFILE_DIR)/$(ROBOT).yaml),)
    $(error unknown ROBOT=$(ROBOT): no $(PROFILE_DIR)/$(ROBOT).yaml (known: $(basename $(notdir $(wildcard $(PROFILE_DIR)/*.yaml)))))
  endif
endif

# run settings: the scene, the API port and the ROS domain id (defaults come from the release file)
SCENE   ?= workbench_pick_place
PORT    ?= $(ROSENV_RUN_PORT)
ROS_ID  ?= $(ROSENV_RUN_DOMAIN_ID)
# the container tool; tests set DOCKER=echo so that `make -n` and real runs touch no container
DOCKER  ?= docker
PY      ?= python3
VENV    ?= .venv
