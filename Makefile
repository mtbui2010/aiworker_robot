# aiworker_robot: install, simulate (MuJoCo in docker, or Isaac), test. `make help` lists the targets; docs/commands.md has the details.
.DEFAULT_GOAL := help
SHELL := /bin/bash
.PHONY: help install run terminate status logs sim sim-terminate sim-status sim-logs test ci

# per-machine settings (kept out of git)
-include env.local.mk
include mk/common.mk
# robot_body holds the shared guarded container call (mk/sim_guard.mk). ROBOT_BODY_DIR = the folder that holds the package:
# the env value, else where `import robot_body` finds it (PYTHONPATH or an install), else ../robot_body next to this checkout
FIND_BODY := import os, importlib.util as u; s = u.find_spec("robot_body"); print(os.path.dirname(os.path.dirname(s.origin)) if s else "")
ROBOT_BODY_DIR ?= $(or $(shell $(PY) -c '$(FIND_BODY)'),$(abspath $(CURDIR)/../robot_body))
ROBOT_BODY_MK ?= $(ROBOT_BODY_DIR)/mk/sim_guard.mk
-include $(ROBOT_BODY_MK)
# only the goals that use the fragment need it (`make help` works without robot_body)
ifneq ($(filter run terminate status logs $(SIM_GOALS) %-mujoco,$(MAKECMDGOALS)),)
  ifeq ($(wildcard $(ROBOT_BODY_MK)),)
    $(error mk/sim_guard.mk not found in ROBOT_BODY_DIR=$(ROBOT_BODY_DIR): set ROBOT_BODY_DIR=<folder that holds the package robot_body>)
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

help: ## show this list
	@echo "make run|terminate|status|logs = the REAL robot (no launcher yet: refused); the simulator: SIM=mujoco|issac or make sim|sim-terminate|sim-status|sim-logs"
	@echo "make <target> [SIM=mujoco|issac] [ROS_DISTRO=humble|jazzy] [ROBOT=...] [SCENE=...] [PORT=...] [ROS_ID=...]"
	@grep -h -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/^([a-zA-Z_-]+):.*## (.*)$$/  \1\t\2/'

install: ## create .venv (own virtual environment) and install this package into it
	$(PY) -m venv $(VENV)
	$(VENV)/bin/python -m pip install -q --upgrade pip
	@if [ -f pyproject.toml ]; then $(VENV)/bin/python -m pip install -q -e .; else echo "nothing to install yet: no pyproject.toml"; fi

# run includes terminate first, so a second `make run` restarts what the first one started
run: terminate run-$(SIM) ## stop the previous scene, then start SCENE in the sim chosen by SIM

terminate: terminate-$(SIM) ## stop only what make run started (pid file / container name, never by process name)

status: status-$(SIM) ## is the scene running

logs: logs-$(SIM) ## tail the scene log

# the sim goals: the same commands with SIM=mujoco (or the SIM you name); without SIM, run/terminate/status/logs stop in mk/common.mk
sim: run ## start the sim (= make run SIM=mujoco)

sim-terminate: terminate ## stop the sim (= make terminate SIM=mujoco)

sim-status: status ## is the sim running

sim-logs: logs ## tail the sim log

test: ## unit tests (no docker, no ROS)
	@[ -f $(ROBOT_BODY_MK) ] || echo "NOTE: robot_body not found at $(ROBOT_BODY_DIR): the tests that run make or the door are SKIPPED. Set ROBOT_BODY_DIR=<folder that holds the package robot_body>."
	env -u AUTO_INSTALL python3 -B -m unittest discover -s tests # AUTO_INSTALL=0 on this command line must not leak into the tests that run make

ci: ## what runs before a commit (a missing robot_body is a failure here, not a skip)
	REQUIRE_ROBOT_BODY=1 $(MAKE) test
