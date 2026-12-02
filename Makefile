# aiworker_robot: install, simulate (MuJoCo in docker, or Isaac), test. `make help` lists the targets; docs/commands.md has the details.
.DEFAULT_GOAL := help
SHELL := /bin/bash
.PHONY: help install run terminate status logs test ci

# per-machine settings (kept out of git)
-include env.local.mk
include mk/common.mk
include mk/mujoco.mk
# the Isaac sim lives in its own file; ISSAC_MK is a variable so a test can point it at a missing file
ISSAC_MK ?= mk/issac.mk
-include $(ISSAC_MK)
ifeq ($(wildcard $(ISSAC_MK)),)
run-issac terminate-issac status-issac logs-issac build-issac:
	@echo "SIM=issac not available: $(ISSAC_MK) is missing"; exit 1
endif

help: ## show this list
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

test: ## unit tests (no docker, no ROS)
	env -u AUTO_INSTALL python3 -B -m unittest discover -s tests # AUTO_INSTALL=0 on this command line must not leak into the tests that run make

ci: test ## what runs before a commit
