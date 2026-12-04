# Shared variables and checks of the Makefile: which ROS 2 release, which robot (docs/commands.md).
# The run/status/logs dispatch (SIM, the sim* goals, the no-launcher refusal, the SIM and ROS_DISTRO checks)
# and `make terminate <port>` (stops whatever listens on that port) are robot_body's mk/robot.mk, included by the Makefile. Pattern taken from kcare_sim/Makefile.

# the sims this Makefile can drive (robot.mk reads it); mk/<name>.mk holds the targets of each
SIM_MODES := mujoco issac
# goals other than help need valid settings; `make help` always works, even with a wrong value
CHECK_GOALS := $(filter-out help,$(MAKECMDGOALS))

# ROS 2 release: one file sim/docker/ros/<ROS_DISTRO>.env, read into ROSENV_<KEY> variables below
# SIM=issac picks jazzy by itself (robot_body mk/distro.mk, before the release file is read); else humble
-include $(ROBOT_BODY_DIR)/mk/distro.mk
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

# robot: ROBOT names a variant of the family (variants/<ROBOT>.yaml; robot.yaml is the declaration) and its facts live in
# profile/<ROBOT>.yaml (PROFILE_DIR is a variable so tests can point it at a made-up folder). A variant without a profile of
# its own is a skeleton: `make run` refuses it (mk/mujoco.mk declared-robot) and the family's ports come from FAMILY_PROFILE.
ROBOT       ?= ffw_bg2
PROFILE_DIR ?= profile
FAMILY_PROFILE = $(PROFILE_DIR)/ffw_bg2.yaml
PORT_PROFILE = $(or $(wildcard $(PROFILE_DIR)/$(ROBOT).yaml),$(FAMILY_PROFILE))
ifneq ($(filter run status logs check,$(MAKECMDGOALS)),)
  ifeq ($(wildcard $(PROFILE_DIR)/$(ROBOT).yaml variants/$(ROBOT).yaml),)
    $(error unknown ROBOT=$(ROBOT): no variants/$(ROBOT).yaml (known: $(basename $(notdir $(wildcard variants/*.yaml)))))
  endif
endif

# API ports: ONE source, robot_body's registry (docs/ports.md there) read through the robot's profile slot.
# The sim API port follows the sim MODE (mujoco 8211, issac 8212), not the distro; the real robot has 8210.
# Recursive on purpose: SIM is only final after robot.mk; ROBOT_BODY_DIR is set by the Makefile.
PORTS_SHOW = $(or $(shell PYTHONPATH=$(ROBOT_BODY_DIR) $(PY) -m robot_body.ports show --profile $(PORT_PROFILE) --distro $(ROS_DISTRO) $(2) --field $(1) 2>/dev/null),$(error cannot read the $(1) port from robot_body ports (ROBOT_BODY_DIR=$(ROBOT_BODY_DIR), profile $(PORT_PROFILE)): set PORT=<n>))
REAL_PORT = $(call PORTS_SHOW,real,)

# run settings: the scene, the API port and the ROS domain id (the scene port and domain come from the release file)
SCENE   ?= workbench_pick_place
# no default for a pure `make terminate`: that goal has NO default port (robot_body mk/robot.mk), the default below is for run|status|logs
# (the ports are positional goals: `make terminate 8211`, so numeric goals do not count either)
ifneq ($(filter-out terminate sim-terminate 0% 1% 2% 3% 4% 5% 6% 7% 8% 9%,$(or $(MAKECMDGOALS),none)),)
PORT    ?= $(if $(SIM),$(call PORTS_SHOW,api,--mode $(SIM)),$(REAL_PORT))
endif
ROS_ID  ?= $(ROSENV_RUN_DOMAIN_ID)
# the container tool; tests set DOCKER=echo so that `make -n` and real runs touch no container
DOCKER  ?= docker
PY      ?= python3
VENV    ?= .venv

# "port busy" guard of the run flows (docs/commands.md): on the HOST, before the container starts a server, ask robot_body's owner tool who holds
# the port. Free = exit 0 and run goes on; a stranger = it lists the process, asks on a tty (YES=1 stops it without asking); no tty = refuse.
# A previous run of this repo is stopped before this (terminate-<mode>, pid files), so it never reaches this question. run_scene.sh refuses too.
# $(call PORT_GUARD,<ports>,<what is not started>)
PORT_ASK = env PYTHONPATH=$(ROBOT_BODY_DIR) $(PY) -m robot_body.ports.owner kill --ask --port
PORT_GUARD = @for p in $(1); do $(PORT_ASK) $$p || { echo "port $$p is held by another process: $(2) not started (that process is left alone)" >&2; exit 1; }; done
ifdef YES
export YES
endif
