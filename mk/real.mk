# The REAL robot (make run|status|logs without SIM): the ROBOTIS AI Worker FFW-SG2, ROS 2 Jazzy, middleware rmw_zenoh_cpp.
# Included by the Makefile before robot_body's mk/robot.mk, which turns the three hooks below into the recipes of run|status|logs.
# What runs, inside the container aiworker_jazzy (host network, so the robot's router 192.168.6.2:7447 is reachable):
#   the real motion service  python -m aiworker_robot.real  on 127.0.0.1:REAL_SERVICE_PORT (9010), started DISARMED
#   the robot_agent API      python -m aiworker_robot.serve  on PORT (8210), with AIWORKER_SCENE_URL pointing at the service
# `make run` installs and builds nothing and sends no command: the container must already run (make container-up), the robot
# must be up (docs/real_robot.md). Everything is by our pid files (sim/scripts/run_real.sh); `make terminate 8210 9010` also works.

# the AI Worker is a Jazzy robot: a run|status|logs goal without SIM stops on any other release
ifeq ($(strip $(SIM)),)
  ifneq ($(filter run status logs,$(MAKECMDGOALS)),)
    ifneq ($(ROS_DISTRO),jazzy)
      $(error the real robot (no SIM) is ROS 2 jazzy, not ROS_DISTRO=$(ROS_DISTRO): unset ROS_DISTRO or give ROS_DISTRO=jazzy)
    endif
  endif
endif

# the values of the real robot: the command line wins, then the release file (jazzy.env, with its source), then the documented default
REAL_SERVICE_PORT ?= 9010
REAL_PROFILE ?= ffw_sg2
REAL_RMW ?= $(or $(ROSENV_REAL_RMW_IMPLEMENTATION),rmw_zenoh_cpp)
REAL_DOMAIN_ID ?= $(or $(ROSENV_REAL_DOMAIN_ID),30)
REAL_ZENOH_ENDPOINT ?= $(or $(ROSENV_REAL_ZENOH_ENDPOINT),tcp/192.168.6.2:7447)

# the code folders and settings handed to the container script (mk/mujoco.mk names the folders the same way)
REAL_CODE_ENV = -e AIWORKER_REPO=$(BOX_CHECKOUT_IN) -e ROBOT_BODY_DIR=$(BOX_BODY_IN) -e ROBOT_AGENT_DIR=$(call in_box,$(ROBOT_AGENT_DIR))
REAL_ENV = -e PORT=$(PORT) -e SERVICE_PORT=$(REAL_SERVICE_PORT) -e ROS_DISTRO=$(ROS_DISTRO) -e RMW_IMPLEMENTATION=$(REAL_RMW) \
  -e ROS_DOMAIN_ID=$(REAL_DOMAIN_ID) -e REAL_ZENOH_ENDPOINT=$(REAL_ZENOH_ENDPOINT) -e AIWORKER_PROFILE=$(REAL_PROFILE)$(if $(GIVEN_API_HOST), -e API_HOST=$(GIVEN_API_HOST))
# one call of the script inside the container, with the code of THIS checkout
REAL_CALL = $(DOCKER) exec $(BOX_EXEC) $(REAL_CODE_ENV) $(REAL_ENV) $(SIM_CONTAINER) bash sim/scripts/run_real.sh
# one action, only when the container runs (IS_RUNNING and DOCKER_ANSWERS are robot_body's mk/sim_guard.mk)
REAL_GUARDED = if $(IS_RUNNING); then $(REAL_CALL) $(1); else $(DOCKER_ANSWERS); echo "container $(SIM_CONTAINER) is not running"; fi

# hooks of robot_body's mk/robot.mk: the lines of one recipe each (a failing line ends the run)
define REAL_RUN
@if $(IS_RUNNING); then :; else $(DOCKER_ANSWERS); echo "container $(SIM_CONTAINER) is not running: make container-up first (make run of the real robot installs nothing)" >&2; exit 1; fi
$(REAL_CALL) stop
$(call SIM_PORT_GUARD,$(PORT) $(REAL_SERVICE_PORT),aiworker real)
$(REAL_CALL) start
endef
define REAL_STATUS
@$(call REAL_GUARDED,status)
endef
define REAL_LOGS
@$(call REAL_GUARDED,logs)
endef

# what the verdict checks: the API and the real service answer (the addresses run_real.sh binds), then RUNNING aiworker real: API ..., scene ...
define RUN_SPEC_real
$(call RUN_SPEC_API,aiworker,real)
$(call RUN_SPEC_SERVICE,scene,http://127.0.0.1:$(REAL_SERVICE_PORT))
note=real robot ($(REAL_PROFILE), $(REAL_RMW), domain $(REAL_DOMAIN_ID), router $(REAL_ZENOH_ENDPOINT)): the service starts DISARMED, loopback only
log=$(SIM_CONTAINER):$(BOX_SIM_OUT)/real_api_$(PORT).log
stop=make terminate $(PORT) $(REAL_SERVICE_PORT)
timeout=60
endef
