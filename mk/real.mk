# The REAL robot (make run|status|logs without SIM): the ROBOTIS AI Worker FFW-SG2, ROS 2 Jazzy, middleware rmw_zenoh_cpp.
# Included by the Makefile before robot_body's mk/robot.mk, which turns the three hooks below into the recipes of run|status|logs.
# What runs, inside the container aiworker_jazzy (host network, so the robot's router 192.168.6.2:7447 is reachable):
#   By default (AIWORKER_MOTION=http): the motion service  python -m aiworker_robot.real  on 127.0.0.1:REAL_SERVICE_PORT (22020),
#   started DISARMED, then the robot_agent API  python -m aiworker_robot.serve  on PORT (21020) with AIWORKER_SCENE_URL
#   pointing at it (sim/scripts/run_real.sh). AIWORKER_MOTION=inproc: one process, the service inside the API.
# `make run` installs and builds nothing and sends no command: the container must already run (make container-up), the robot
# must be up (docs/real_robot.md). Everything is by our pid files (sim/scripts/run_real.sh); `make terminate 21020 22020` also works.

# the AI Worker is a Jazzy robot: a run|status|logs goal without SIM stops on any other release
ifeq ($(strip $(SIM)),)
  ifneq ($(filter run status logs,$(MAKECMDGOALS)),)
    ifneq ($(ROS_DISTRO),jazzy)
      $(error the real robot (no SIM) is ROS 2 jazzy, not ROS_DISTRO=$(ROS_DISTRO): unset ROS_DISTRO or give ROS_DISTRO=jazzy)
    endif
  endif
endif

# the values of the real robot: the command line wins, then the release file (jazzy.env, with its source), then the documented default
REAL_SERVICE_PORT ?= 22020
# what the robot's image lacks, and its wheels (robot_body mk/wheels.mk): in the workdir, which our container sees
REAL_DEPS ?= $(CURDIR)/sim/requirements/real_box.txt
REAL_WHEELS ?= $(abspath $(CURDIR)/..)/aiworker_data/wheels
REAL_PROFILE ?= ffw_sg2
REAL_RMW ?= $(or $(ROSENV_REAL_RMW_IMPLEMENTATION),rmw_zenoh_cpp)
REAL_DOMAIN_ID ?= $(or $(strip $(ROS_DOMAIN_ID)),$(ROSENV_REAL_DOMAIN_ID),30)
# what the user gave (command line, environment, env.local.mk): the robot PC changes only the default
REAL_ZENOH_GIVEN := $(REAL_ZENOH_ENDPOINT)
REAL_ZENOH_ENDPOINT ?= $(or $(ROSENV_REAL_ZENOH_ENDPOINT),tcp/192.168.6.2:7447)

# which runner: the container (lab PC) or this host (robot PC), by facts (sim/scripts/real_runner.sh: the container exists, else ROS 2 is here)
REAL_RUNNER := container
REAL_RUNNER_WHY :=
ifeq ($(strip $(SIM)),)
  ifneq ($(filter run status logs,$(MAKECMDGOALS)),)
    REAL_RUNNER_ANSWER := $(shell DOCKER='$(DOCKER)' SIM_CONTAINER='$(SIM_CONTAINER)' ROS_DISTRO='$(ROS_DISTRO)' ROS_SETUP='$(ROS_SETUP)' PY='$(PY)' bash sim/scripts/real_runner.sh)
    REAL_RUNNER := $(firstword $(REAL_RUNNER_ANSWER))
    REAL_RUNNER_WHY := $(wordlist 2,99,$(REAL_RUNNER_ANSWER))
    ifeq ($(REAL_RUNNER),none)
      $(error real robot: no runner: $(REAL_RUNNER_WHY). Start the container (make container-up) or run this on a PC with ROS 2 $(ROS_DISTRO) installed (ROS_SETUP=<setup.bash> if it is elsewhere))
    endif
    # on the robot PC the Zenoh router is this host
    ifeq ($(REAL_RUNNER),robot)
      ifeq ($(strip $(REAL_ZENOH_GIVEN)),)
        REAL_ZENOH_ENDPOINT := tcp/127.0.0.1:7447
      endif
    endif
  endif
endif
# the first line of run|status|logs: the runner chosen, why, and the robot settings it uses
REAL_BANNER = @echo "aiworker real: runner=$(REAL_RUNNER) ($(REAL_RUNNER_WHY)); domain $(REAL_DOMAIN_ID)$(if $(strip $(ROS_DOMAIN_ID)), (ROS_DOMAIN_ID is set)), $(REAL_RMW), router $(REAL_ZENOH_ENDPOINT)"

# the code folders and settings handed to the container script (mk/mujoco.mk names the folders the same way)
REAL_CODE_ENV = -e AIWORKER_REPO=$(BOX_CHECKOUT_IN) -e ROBOT_BODY_DIR=$(BOX_BODY_IN) -e ROBOT_AGENT_DIR=$(call in_box,$(ROBOT_AGENT_DIR))
REAL_ENV = -e PORT=$(PORT) -e SERVICE_PORT=$(REAL_SERVICE_PORT) -e ROS_DISTRO=$(ROS_DISTRO) -e RMW_IMPLEMENTATION=$(REAL_RMW) \
  -e ROS_DOMAIN_ID=$(REAL_DOMAIN_ID) -e REAL_ZENOH_ENDPOINT=$(REAL_ZENOH_ENDPOINT) -e AIWORKER_PROFILE=$(REAL_PROFILE) -e API_HOST=$(REAL_API_HOST)$(if $(AIWORKER_MOTION), -e AIWORKER_MOTION=$(AIWORKER_MOTION))
# one call of the script inside the container, with the code of THIS checkout
REAL_CALL = $(DOCKER) exec $(BOX_EXEC) $(REAL_CODE_ENV) $(REAL_ENV) $(SIM_CONTAINER) bash sim/scripts/run_real.sh
# the same script run on this host (the robot PC): the same settings as plain environment, the code folders of this checkout;
# PY (when given) is the python of both servers (the script has no venv on the host), ROS_SETUP the ROS setup file
REAL_HOST_CALL = env REAL_RUNNER=host AIWORKER_REPO=$(CURDIR) ROBOT_BODY_DIR=$(ROBOT_BODY_DIR) ROBOT_AGENT_DIR=$(ROBOT_AGENT_DIR) \
  PORT=$(PORT) SERVICE_PORT=$(REAL_SERVICE_PORT) ROS_DISTRO=$(ROS_DISTRO) RMW_IMPLEMENTATION=$(REAL_RMW) ROS_DOMAIN_ID=$(REAL_DOMAIN_ID) \
  REAL_ZENOH_ENDPOINT=$(REAL_ZENOH_ENDPOINT) AIWORKER_PROFILE=$(REAL_PROFILE) API_HOST=$(REAL_API_HOST)$(if $(PY), PYTHON=$(PY))$(if $(ROS_SETUP), ROS_SETUP=$(ROS_SETUP))$(if $(AIWORKER_MOTION), AIWORKER_MOTION=$(AIWORKER_MOTION)) \
  bash sim/scripts/run_real.sh
# the robot PC: the host call inside our own container there (same paths); its pid files and logs apart from the lab PC's, because
# both PCs share the checkout over NFS
REAL_BOX_OUT = $(CURDIR)/sim/out/robot_pc
REAL_BOX_CALL = $(DOCKER) exec -w $(CURDIR) $(SIM_CONTAINER) $(patsubst env,env RUN_OUT=$(REAL_BOX_OUT),$(REAL_HOST_CALL))
# one action, only when the container runs (IS_RUNNING and DOCKER_ANSWERS are robot_body's mk/sim_guard.mk)
REAL_GUARDED = if $(IS_RUNNING); then $(REAL_CALL) $(1); else $(DOCKER_ANSWERS); echo "container $(SIM_CONTAINER) is not running"; fi

# hooks of robot_body's mk/robot.mk: the lines of one recipe each (a failing line ends the run)
ifeq ($(REAL_RUNNER),host)
define REAL_RUN
$(REAL_BANNER)
$(REAL_HOST_CALL) stop
$(call SIM_PORT_GUARD,$(PORT) $(REAL_SERVICE_PORT),aiworker real)
$(REAL_HOST_CALL) start
endef
define REAL_STATUS
$(REAL_BANNER)
$(REAL_HOST_CALL) status
endef
define REAL_LOGS
$(REAL_BANNER)
$(REAL_HOST_CALL) logs
endef
else ifeq ($(REAL_RUNNER),robot)
define REAL_RUN
$(REAL_BANNER)
@bash sim/scripts/step_time.sh
DOCKER='$(DOCKER)' SIM_CONTAINER='$(SIM_CONTAINER)' bash sim/scripts/real_box.sh $(abspath $(CURDIR)/..)
@bash sim/scripts/step_time.sh "container check"
DOCKER='$(DOCKER)' bash $(ROBOT_BODY_DIR)/mk/sh/offline_deps.sh install $(SIM_CONTAINER) $(REAL_DEPS) $(REAL_WHEELS)
@bash sim/scripts/step_time.sh "library check"
$(REAL_BOX_CALL) stop
$(call SIM_PORT_GUARD,$(PORT) $(REAL_SERVICE_PORT),aiworker real)
$(REAL_BOX_CALL) start
@bash sim/scripts/step_time.sh "stop and start"
endef
define REAL_STATUS
$(REAL_BANNER)
@$(REAL_BOX_CALL) status
endef
define REAL_LOGS
$(REAL_BANNER)
@$(REAL_BOX_CALL) logs
endef
else
define REAL_RUN
$(REAL_BANNER)
@if $(IS_RUNNING); then :; else $(DOCKER_ANSWERS); echo "container $(SIM_CONTAINER) is not running: make container-up first (make run of the real robot installs nothing)" >&2; exit 1; fi
$(REAL_CALL) stop
$(call SIM_PORT_GUARD,$(PORT) $(REAL_SERVICE_PORT),aiworker real)
$(REAL_CALL) start
endef
define REAL_STATUS
$(REAL_BANNER)
@$(call REAL_GUARDED,status)
endef
define REAL_LOGS
$(REAL_BANNER)
@$(call REAL_GUARDED,logs)
endef
endif

# what the verdict checks: the API answers, and with AIWORKER_MOTION=http the service's own port too (the addresses run_real.sh
# binds), then RUNNING aiworker real: API ...[, scene ...]
REAL_HTTP = $(if $(filter inproc,$(AIWORKER_MOTION)),,http)
define RUN_SPEC_real
$(call RUN_SPEC_API,aiworker,real)
$(if $(REAL_HTTP),$(call RUN_SPEC_SERVICE,scene,http://127.0.0.1:$(REAL_SERVICE_PORT)))
$(call API_REPORT,$(REAL_API_HOST))
note=real robot ($(REAL_PROFILE), $(REAL_RMW), domain $(REAL_DOMAIN_ID), router $(REAL_ZENOH_ENDPOINT)): API on $(REAL_API_HOST), the service starts DISARMED on loopback, motion $(or $(AIWORKER_MOTION),http)
log=$(if $(filter host,$(REAL_RUNNER)),$(CURDIR)/sim/out,$(if $(filter robot,$(REAL_RUNNER)),$(REAL_BOX_OUT),$(SIM_CONTAINER):$(BOX_SIM_OUT)))/real_api_$(PORT).log
stop=$(if $(filter robot,$(REAL_RUNNER)),docker stop $(SIM_CONTAINER),make terminate $(PORT)$(if $(REAL_HTTP), $(REAL_SERVICE_PORT)))
timeout=60
endef
