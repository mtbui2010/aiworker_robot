# Shared variables and checks of the Makefile: which sim, which ROS 2 release, which robot (docs/commands.md).
# Pattern taken from kcare_sim/Makefile (own names; nothing here is shared with that repo).

# the sims this Makefile can drive; mk/<name>.mk holds the targets of each
SIM_MODES := mujoco issac
# goals other than help need valid settings; `make help` always works, even with a wrong value
CHECK_GOALS := $(filter-out help,$(MAKECMDGOALS))

# SIM defaults to mujoco; naming ROS_DISTRO on the command line for a run-type goal implies it (said once, like kcare_sim)
ifeq ($(origin SIM),undefined)
  SIM := mujoco
  ifneq ($(and $(filter run terminate status logs,$(MAKECMDGOALS)),$(filter command line,$(origin ROS_DISTRO))),)
    ifeq ($(MAKELEVEL),0)
      $(info SIM=mujoco (implied by ROS_DISTRO=$(ROS_DISTRO); SIM=issac selects the Isaac sim))
    endif
  endif
endif
ifneq ($(CHECK_GOALS),)
  ifeq ($(filter $(SIM),$(SIM_MODES)),)
    $(error unknown SIM=$(SIM): use one of: $(SIM_MODES)$(if $(filter isaac isaaclab,$(SIM)), (spelled issac here)))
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
