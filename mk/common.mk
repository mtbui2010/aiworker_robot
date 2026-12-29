# Shared variables and checks of the Makefile: which ROS 2 release, which robot (docs/commands.md).
# The run/status/logs dispatch (SIM, the sim* goals, the no-launcher refusal, the SIM and ROS_DISTRO checks)
# and `make terminate <port>` (stops whatever listens on that port) are robot_body's mk/robot.mk, included by the Makefile. Pattern taken from kcare_sim/Makefile.

# the sims this Makefile can drive (robot.mk reads it); mk/<name>.mk holds the targets of each
SIM_MODES := mujoco issac
# goals other than help need valid settings; `make help` always works, even with a wrong value
CHECK_GOALS := $(filter-out help,$(MAKECMDGOALS))

# ROS 2 release: one file sim/docker/ros/<ROS_DISTRO>.env, read into ROSENV_<KEY> variables below
# SIM=issac picks jazzy by itself (robot_body mk/distro.mk, before the release file is read); else humble
# The REAL robot (a run|status|logs goal without SIM) is ROS 2 Jazzy too: the AI Worker is a Jazzy robot (mk/real.mk)
ifeq ($(strip $(SIM)),)
  ifneq ($(filter run status logs,$(MAKECMDGOALS)),)
    ROS_DISTRO ?= jazzy
  endif
endif
-include $(ROBOT_BODY_DIR)/mk/distro.mk
# READ_ROS_ENV (KEY=value -> ROSENV_KEY), ROS_UNKNOWN, PORT_DEFAULT_GOALS, BODY_PORT
-include $(ROBOT_BODY_DIR)/mk/repo.mk
ROS_DISTRO ?= humble
ROS_ENV    := sim/docker/ros/$(ROS_DISTRO).env
ifeq ($(wildcard $(ROS_ENV)),)
  ifneq ($(CHECK_GOALS),)
    $(error $(or $(call ROS_UNKNOWN,$(ROS_ENV)),unknown ROS_DISTRO=$(ROS_DISTRO): no $(ROS_ENV)))
  endif
else
  $(call READ_ROS_ENV,$(ROS_ENV))
endif
export ROS_DISTRO

# robot: ROBOT names a variant of the family (variants/<ROBOT>.yaml; robot.yaml is the declaration) and its facts live in
# profile/<ROBOT>.yaml (PROFILE_DIR is a variable so tests can point it at a made-up folder). A variant without a profile of
# its own is a skeleton: `make run` refuses it (mk/mujoco.mk declared-robot) and the family's ports come from FAMILY_PROFILE.
# the default robot is the SG2; the Isaac driver is the BG2's, so SIM=issac keeps the BG2 unless ROBOT is named
ROBOT       ?= $(if $(filter issac,$(SIM)),ffw_bg2,ffw_sg2)
PROFILE_DIR ?= profile
FAMILY_PROFILE = $(PROFILE_DIR)/ffw_bg2.yaml
PORT_PROFILE = $(or $(wildcard $(PROFILE_DIR)/$(ROBOT).yaml),$(FAMILY_PROFILE))
ifneq ($(filter run status logs check,$(MAKECMDGOALS)),)
  ifeq ($(wildcard $(PROFILE_DIR)/$(ROBOT).yaml variants/$(ROBOT).yaml),)
    $(error unknown ROBOT=$(ROBOT): no variants/$(ROBOT).yaml (known: $(basename $(notdir $(wildcard variants/*.yaml)))))
  endif
endif

# API ports: ONE source, robot_body's registry (docs/ports.md there) read through the robot's profile slot.
# The sim API port follows the sim MODE (mujoco 21021, issac 21022), not the distro; the real robot has 21020.
# Recursive on purpose: SIM is only final after robot.mk; ROBOT_BODY_DIR is set by the Makefile.
PORTS_SHOW = $(or $(call BODY_PORT,--profile $(PORT_PROFILE),$(1),$(2)),$(error cannot read the $(1) port from robot_body ports (ROBOT_BODY_DIR=$(ROBOT_BODY_DIR), profile $(PORT_PROFILE)): set PORT=<n>))
REAL_PORT = $(call PORTS_SHOW,real,)

# run settings: the scene, the API port and the ROS domain id (domain: the release file; scene port: the registry, mk/mujoco.mk)
SCENE   ?= workbench_pick_place
# no default for a pure `make terminate`: that goal has NO default port (robot_body mk/robot.mk), the default below is for run|status|logs
# (the ports are positional goals: `make terminate 21021`, so numeric goals do not count either)
ifneq ($(PORT_DEFAULT_GOALS),)
PORT    ?= $(if $(SIM),$(call PORTS_SHOW,api,--mode $(SIM)),$(REAL_PORT))
endif
ROS_ID  ?= $(ROSENV_RUN_DOMAIN_ID)
# ROS_DOMAIN_ID typed on the make line also chooses the sim's domain (robot_body mk/ros_domain.mk)
-include $(ROBOT_BODY_DIR)/mk/ros_domain.mk
SIM_ROS_ID ?= $(ROS_ID)
# the container tool; tests set DOCKER=echo so that `make -n` and real runs touch no container
DOCKER  ?= docker
PY      ?= python3
VENV    ?= .venv
