# aiworker_robot: install, simulate (MuJoCo in docker, or Isaac), test. `make help` lists the targets; docs/commands.md has the details.
.DEFAULT_GOAL := help
SHELL := /bin/bash
.PHONY: help install test ci

# per-machine settings (kept out of git)
-include env.local.mk
include mk/common.mk
# the shared robot commands (run|terminate|status|logs, SIM, sim*, refusals) are robot_body's mk/robot.mk.
# ROBOT_BODY_DIR = the folder that holds the package: the env value, else where `import robot_body` finds it
# (PYTHONPATH or an install), else ../robot_body next to this checkout
FIND_BODY := import os, importlib.util as u; s = u.find_spec("robot_body"); print(os.path.dirname(os.path.dirname(s.origin)) if s else "")
ROBOT_BODY_DIR ?= $(or $(shell $(PY) -c '$(FIND_BODY)'),$(abspath $(CURDIR)/../robot_body))
ROBOT_BODY_MK ?= $(ROBOT_BODY_DIR)/mk/robot.mk
# only the goals that use it need robot_body (`make help`, `install`, `test` work without it)
ifneq ($(filter run terminate status logs sim sim-terminate sim-status sim-logs %-mujoco,$(MAKECMDGOALS)),)
  ifeq ($(wildcard $(ROBOT_BODY_MK)),)
    $(error mk/robot.mk not found in ROBOT_BODY_DIR=$(ROBOT_BODY_DIR): set ROBOT_BODY_DIR=<folder that holds the package robot_body>)
  endif
endif

# what robot.mk needs: the robot name, the sims and their own targets (run-<mode> ... in mk/<mode>.mk); the real robot has no launcher yet
SIM_DEFAULT = mujoco
SIM_OWN_MODES = mujoco issac
# no REAL_RUN / REAL_TERMINATE / REAL_STATUS / REAL_LOGS yet: run|terminate|status|logs without SIM are refused by robot.mk
# (this warning goes first so the refusal also names where the real robot's API will be: port 8210 of slot 1)
ifeq ($(strip $(SIM)),)
  ifneq ($(filter run terminate status logs,$(MAKECMDGOALS)),)
    $(warning the real robot's API port will be $(REAL_PORT) (robot_body ports, slot 1, every distro))
  endif
endif

include mk/mujoco.mk
# the Isaac sim lives in its own file; ISSAC_MK is a variable so a test can point it at a missing file
ISSAC_MK ?= mk/issac.mk
-include $(ISSAC_MK)
ifeq ($(wildcard $(ISSAC_MK)),)
run-issac terminate-issac status-issac logs-issac build-issac:
	@echo "SIM=issac not available: $(ISSAC_MK) is missing"; exit 1
endif
# robot.mk goes after the mode files: for any non-own SIM (even a wrong one under `make help SIM=x`) it demands SIM_CONTAINER (mujoco.mk sets it)
-include $(ROBOT_BODY_MK)
# a second `make run SIM=issac` restarts the first one (the mujoco run-target does this itself)
run-issac: terminate-issac

help: ## show this list
	@echo "make run|terminate|status|logs = the REAL robot (no launcher yet: refused; its API port will be 8210); the simulator: SIM=mujoco|issac or make sim|sim-terminate|sim-status|sim-logs"
	@echo "make <target> [SIM=mujoco|issac] [ROS_DISTRO=humble|jazzy] [ROBOT=...] [SCENE=...] [PORT=...] [ROS_ID=...]"
	@echo "API port (PORT): real 8210, SIM=mujoco 8211, SIM=issac 8212 (same for humble and jazzy); scene port 9011 humble / 9012 jazzy"
	@grep -h -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/^([a-zA-Z_-]+):.*## (.*)$$/  \1\t\2/'

install: ## create .venv (own virtual environment) and install this package into it
	$(PY) -m venv $(VENV)
	$(VENV)/bin/python -m pip install -q --upgrade pip
	@if [ -f pyproject.toml ]; then $(VENV)/bin/python -m pip install -q -e .; else echo "nothing to install yet: no pyproject.toml"; fi

test: ## unit tests (no docker, no ROS)
	@[ -f $(ROBOT_BODY_MK) ] || echo "NOTE: robot_body not found at $(ROBOT_BODY_DIR): the tests that run make or the door are SKIPPED. Set ROBOT_BODY_DIR=<folder that holds the package robot_body>."
	env -u AUTO_INSTALL python3 -B -m unittest discover -s tests # AUTO_INSTALL=0 on this command line must not leak into the tests that run make

ci: ## what runs before a commit (a missing robot_body is a failure here, not a skip)
	REQUIRE_ROBOT_BODY=1 $(MAKE) test
