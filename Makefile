# aiworker_robot: install, simulate (MuJoCo in docker, or Isaac), test. `make help` lists the targets; docs/commands.md has the details.
.DEFAULT_GOAL := help
SHELL := /bin/bash
.PHONY: help install test ci check

# per-machine settings (kept out of git)
-include env.local.mk
# ROBOT_BODY_DIR = the folder that holds the package: the env value, else where `import robot_body` finds it
# (PYTHONPATH or an install), else ../robot_body next to this checkout
FIND_BODY := import os, importlib.util as u; s = u.find_spec("robot_body"); print(os.path.dirname(os.path.dirname(s.origin)) if s else "")
ROBOT_BODY_DIR ?= $(or $(shell $(or $(PY),python3) -c '$(FIND_BODY)'),$(abspath $(CURDIR)/../robot_body))
# `make run` ends with RUNNING or FAILED: robot_body's mk/run_verdict.mk runs `run` again under its verdict tool (docs/commands.md)
RUN_ROBOT = aiworker
RUN_VERDICT_MODE = $(or $(strip $(SIM)),$(if $(filter sim,$(MAKECMDGOALS)),mujoco,real))
# the Isaac one-shot (`make check SIM=issac`) ends with a verdict line too: it returns before the view is up
RUN_VERDICT_GOALS = run sim $(if $(filter issac,$(SIM)),check)
-include $(ROBOT_BODY_DIR)/mk/run_verdict.mk
ifndef RUN_VERDICT_WRAP
include mk/common.mk
# the container family aiworker_<distro> (image, compose, venvs under /venv; docs/containers.md); needs the variables of common.mk
include mk/container.mk
# the shared robot commands (run|status|logs, SIM, sim*, refusals; terminate PORT=<n>) are robot_body's mk/robot.mk.
ROBOT_BODY_MK ?= $(ROBOT_BODY_DIR)/mk/robot.mk
# only the goals that use it need robot_body (`make help`, `install`, `test` work without it)
ifneq ($(filter run check terminate status logs sim sim-terminate sim-status sim-logs %-mujoco,$(MAKECMDGOALS)),)
  ifeq ($(wildcard $(ROBOT_BODY_MK)),)
    $(error mk/robot.mk not found in ROBOT_BODY_DIR=$(ROBOT_BODY_DIR): set ROBOT_BODY_DIR=<folder that holds the package robot_body>)
  endif
endif

# what robot.mk needs: the robot name, the sims and their own targets (run-<mode> ... in mk/<mode>.mk); the real robot has no launcher yet
SIM_DEFAULT = mujoco
SIM_OWN_MODES = mujoco issac
# no REAL_RUN / REAL_STATUS / REAL_LOGS yet (REAL_TERMINATE is unused: terminate is by PORT): run|status|logs without SIM are refused by robot.mk
# (this warning goes first so the refusal also names where the real robot's API will be: port 8210 of slot 1)
ifeq ($(strip $(SIM)),)
  ifneq ($(filter run status logs,$(MAKECMDGOALS)),)
    $(warning the real robot's API port will be $(REAL_PORT) (robot_body ports, slot 1, every distro))
  endif
endif

include mk/mujoco.mk
# the Isaac sim lives in its own file; ISSAC_MK is a variable so a test can point it at a missing file
ISSAC_MK ?= mk/issac.mk
-include $(ISSAC_MK)
ifeq ($(wildcard $(ISSAC_MK)),)
run-issac check-issac terminate-issac status-issac logs-issac build-issac:
	@echo "SIM=issac not available: $(ISSAC_MK) is missing"; exit 1
endif
# robot.mk goes after the mode files: for any non-own SIM (even a wrong one under `make help SIM=x`) it demands SIM_CONTAINER (mujoco.mk sets it)
-include $(ROBOT_BODY_MK)
# a second `make check SIM=issac` restarts the first view
check-issac: terminate-issac

# the one-shot test of a sim mode (`make run` is always the live service)
check: ## make check SIM=mujoco|issac: the one-shot test of that sim
	@$(if $(filter $(SIM),$(SIM_OWN_MODES)),:,echo "make check needs SIM=mujoco or SIM=issac" >&2; exit 2)
ifneq ($(filter $(SIM),$(SIM_OWN_MODES)),)
check: check-$(SIM)
endif

help: ## show this list
	@echo "make run|status|logs = the REAL robot (no launcher yet: refused; its API port will be 8210); the simulator: SIM=mujoco|issac or make sim|sim-status|sim-logs"
	@echo "make terminate <port> = stop whatever listens on TCP port <n> (real 8210, mujoco 8211, scene 9011 humble / 9012 jazzy; issac 8212 is reserved and nothing listens there: stop the Isaac view with make terminate-issac); a port is required (PORT=<n> also works), SIM is ignored, ANY process on that port is stopped, not only ours"
	@echo "  make run SIM=mujoco starts two servers: stop both with make terminate 8211 9011 (or 9012 on jazzy)"
	@echo "make <target> [SIM=mujoco|issac] [ROS_DISTRO=humble|jazzy] [ROBOT=...] [SCENE=...] [PORT=...] [ROS_ID=...]"
	@echo "API port (PORT): real 8210, SIM=mujoco 8211, SIM=issac 8212 (same for humble and jazzy); scene port 9011 humble / 9012 jazzy"
	@grep -h -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/^([a-zA-Z_-]+):.*## (.*)$$/  \1\t\2/'

# install target: by default the container aiworker_<distro> with aiworker_venv in it (mk/container.mk); USE_CURRENT=1 / PYTHON= install into a python you already have
# (the same words as kcare_robot). USE_CURRENT never creates anything; the conda base env and the system python
# are refused unless FORCE=1, because forgetting `conda activate` is how packages land there.
USE_CURRENT ?= 0
PYTHON      ?=
FORCE       ?= 0
CONDA_BASE  ?= $(shell conda info --base 2>/dev/null)
ifneq ($(PYTHON),)
  # an explicit interpreter means "that one", not a new venv (no comment after the value: make keeps the blanks)
  USE_CURRENT := 1
endif
ifeq ($(USE_CURRENT),1)
  INSTALL_PY := $(or $(PYTHON),$(shell command -v python3 2>/dev/null))
else
  INSTALL_PY := $(VENV)/bin/python
endif

# USE_CURRENT installs the robot packages, plus those of the sim when SIM is given: no container, image or venv, no container tool.
# the one script that lists the pip packages of each kind (robot, mujoco, issac); the Isaac spec is never guessed
INSTALL_PKGS = sim/scripts/install_pkgs.sh
INSTALL_ENV  = ROS_DISTRO=$(ROS_DISTRO) $(ISSAC_ENV)

install: ## container aiworker_<distro> + aiworker_venv in it (SIM=mujoco|issac: that sim's venv too); USE_CURRENT=1 | PYTHON=<path> = the current python, no container (FORCE=1 for conda base / system python)
ifeq ($(USE_CURRENT),1)
	@if [ -z "$(INSTALL_PY)" ] || [ ! -x "$(INSTALL_PY)" ]; then \
		echo "[aiworker_robot] USE_CURRENT=1 but no usable python found ($(if $(PYTHON),PYTHON=$(PYTHON),python3 not on PATH))"; exit 1; fi
	@prefix=$$($(INSTALL_PY) -c 'import sys; print(sys.prefix)'); \
	echo "[aiworker_robot] using current python: $(INSTALL_PY) (prefix $$prefix)"; \
	risky=""; \
	if [ -n "$(CONDA_BASE)" ] && [ "$$prefix" = "$(CONDA_BASE)" ]; then risky="the conda BASE env"; fi; \
	case "$(INSTALL_PY)" in /usr/bin/*|/bin/*) risky="the SYSTEM python";; esac; \
	if [ -n "$$risky" ] && [ "$(FORCE)" != "1" ]; then \
		echo "  ! $(INSTALL_PY) is $$risky: installing there is hard to undo. If you mean it: make install USE_CURRENT=1 FORCE=1"; \
		echo "    Otherwise activate the env you want first (conda activate <env>, or source .venv/bin/activate)."; exit 1; fi
	@$(if $(filter-out $(SIM_OWN_MODES),$(SIM)),echo "[aiworker_robot] unknown SIM=$(SIM) (known: $(SIM_OWN_MODES))"; exit 1)
	bash $(INSTALL_PKGS) robot $(INSTALL_PY)
	$(if $(SIM),$(INSTALL_ENV) bash $(INSTALL_PKGS) $(SIM) $(INSTALL_PY))
	@if [ -f pyproject.toml ]; then $(INSTALL_PY) -m pip install -q -e .; else echo "nothing to install yet: no pyproject.toml"; fi
else
	@$(INSTALL_CALL)
endif

test: ## unit tests (no docker, no ROS)
	@[ -f $(ROBOT_BODY_MK) ] || echo "NOTE: robot_body not found at $(ROBOT_BODY_DIR): the tests that run make or the door are SKIPPED. Set ROBOT_BODY_DIR=<folder that holds the package robot_body>."
	env -u AUTO_INSTALL python3 -B -m unittest discover -s tests # AUTO_INSTALL=0 on this command line must not leak into the tests that run make

ci: ## what runs before a commit (a missing robot_body is a failure here, not a skip)
	REQUIRE_ROBOT_BODY=1 $(MAKE) test

# what the verdict checks: RUN_SPEC_<mode> of mk/<mode>.mk (written only inside the verdict tool); end of the unwrapped part
RUN_SPEC = $(RUN_SPEC_$(SIM))
$(RUN_VERDICT_WRITE)
endif
