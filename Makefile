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
# only the goals that use it need robot_body (`make help`, `test` work without it)
ifneq ($(filter install run check check-deps container-% terminate status logs sim sim-terminate sim-status sim-logs %-aiworker %-mujoco %-issac,$(MAKECMDGOALS)),)
  ifeq ($(wildcard $(ROBOT_BODY_MK)),)
    $(error mk/robot.mk not found in ROBOT_BODY_DIR=$(ROBOT_BODY_DIR): set ROBOT_BODY_DIR=<folder that holds the package robot_body>)
  endif
  # an older robot_body has robot.mk but no container format: install and check would say "Nothing to be done"
  ifeq ($(wildcard $(dir $(ROBOT_BODY_MK))container.mk),)
    $(error robot_body in ROBOT_BODY_DIR=$(ROBOT_BODY_DIR) is too old (no mk/container.mk): update it, or set ROBOT_BODY_DIR=<newer robot_body>)
  endif
  # one without mk/repo.mk would leave the ports and the release values empty
  ifeq ($(wildcard $(dir $(ROBOT_BODY_MK))repo.mk),)
    $(error robot_body in ROBOT_BODY_DIR=$(ROBOT_BODY_DIR) is too old (no mk/repo.mk): update it, or set ROBOT_BODY_DIR=<newer robot_body>)
  endif
endif

# what robot.mk needs: the sims and their hooks (mk/<mode>.mk); the real robot has no launcher yet
SIM_DEFAULT = mujoco
# the real robot (run|status|logs without SIM): its hooks REAL_RUN / REAL_STATUS / REAL_LOGS are mk/real.mk (REAL_TERMINATE is
# unused: terminate is by PORT). REAL_API_PORT is the real robot's API port (21020 of slot 1), as on the other robots.
REAL_API_PORT = $(REAL_PORT)

include mk/mujoco.mk
# after mujoco.mk: it reads the API and code-folder variables of that file; before robot.mk, which reads the hooks
include mk/real.mk
# the Isaac sim lives in its own file; ISSAC_MK is a variable so a test can point it at a missing file
ISSAC_MK ?= mk/issac.mk
# the sims of the shared run flow, set before the Isaac file because that file reads it. Without the file Isaac
# stays a mode of our own, whose goals only say that it is missing.
ifeq ($(wildcard $(ISSAC_MK)),)
  SIM_FLOW_MODES = mujoco
  SIM_OWN_MODES = issac
  SIM_CHECK_issac = check-issac
run-issac check-issac terminate-issac status-issac logs-issac build-issac:
	@echo "SIM=issac not available: $(ISSAC_MK) is missing"; exit 1
else
  SIM_FLOW_MODES = mujoco issac
endif
-include $(ISSAC_MK)
# `make test` (so `ci`) may run in robot_body's shared sim box (its docs/container_behaviour.md): IN=auto|box|host, part
# `container` of makekit. A robot_body without that wiring leaves the goals as they were.
BOX_WIRING := $(wildcard $(dir $(ROBOT_BODY_MK))box_part.mk)
ifneq ($(BOX_WIRING),)
MAKEKIT_MIN = 0.2.0
MAKEKIT_GOALS = test
MAKEKIT_PARTS += container
endif

# robot.mk goes after the mode files: it makes run|terminate|status|logs|check of the flow modes from their hooks
-include $(ROBOT_BODY_MK)
help: ## show this list
	@echo "make run|status|logs = the REAL robot FFW-SG2 (container aiworker_jazzy, rmw_zenoh_cpp, API 21020, motion service 22020, starts DISARMED; docs/real_robot.md); the simulator: SIM=mujoco|issac or make sim|sim-status|sim-logs"
	@echo "make terminate <port> = stop whatever listens on TCP port <n> (real 21020, mujoco 21021, issac 21022, scene 22021 mujoco / 22022 issac); a port is required (PORT=<n> also works), SIM is ignored, ANY process on that port is stopped, not only ours"
	@echo "  make run SIM=<mode> starts two servers: stop both with make terminate-<mode>; it installs what is missing first (AUTO_INSTALL=0 only checks)"
	@echo "make check [SIM=mujoco|issac] = the one-shot test of that sim (no SIM = mujoco); SIM=issac picks ROS_DISTRO=jazzy by itself"
	@echo "make <target> [SIM=mujoco|issac] [ROS_DISTRO=humble|jazzy] [ROBOT=...] [SCENE=...] [PORT=...] [ROS_DOMAIN_ID=...]"
	@echo "defaults: SIM=mujoco only with make sim*/SIM=; ROS_DISTRO=humble (the real robot: jazzy); ROBOT=ffw_sg2 (the SG2; ROBOT=ffw_bg2 selects the BG2; SIM=issac keeps the BG2); SG2 and BG2 share ports 21020/22020/21021/22021 and two ROS domains (the sim's rclpy nodes 40+slot = 41 for slot 1; the container/scene domain comes from the ports reader, 51 humble / 52 jazzy for slot 1), never run both"
	@echo "ROS domain: ROS_DOMAIN_ID=<n>. Real robot: typed or exported, else 30. Sim: typed only, never 30, else RUN_DOMAIN_ID of sim/docker/ros/<distro>.env (old names ROS_ID, REAL_DOMAIN_ID still work)"
	@echo "API port (PORT): real 21020, SIM=mujoco 21021, SIM=issac 21022 (same for humble and jazzy); scene port 22021 mujoco / 22022 issac"
	@echo "quickest sim: make sim (MuJoCo; stop: make terminate-mujoco). No SIM = the REAL robot (starts DISARMED)."
	@echo ""
	@echo "shared by every robot (robot_body; docs/makefile.md, docs/shadow.md):"
	@echo "  SIM=<mode>       run|status|logs in that simulator; no SIM = the REAL robot (its REAL_* commands)"
	@echo "  VIEW=1           with SIM=<mode>: open the sim window (needs DISPLAY; a real robot ignores it)"
	@echo "  SHADOW=mujoco    real robot: also run a MuJoCo shadow that follows it (with SIM=mujoco: a test setup)"
	@echo "  SHADOW_GUARD=1   the shadow refuses a command that ends in self-collision; 0 = only a warning"
	@echo "  RECON=1          the shadow also checks the surroundings (spheres, point cloud); needs SHADOW"
	@echo "  RECON_MODE=warn  warn = log only | block = refuse the command"
	@echo "  make terminate <port>...   stop whatever listens on those ports (with SHADOW=mujoco: the shadow too)"
	@echo ""
	@grep -h -E '^[a-zA-Z_-]+:.*## ' $(filter-out $(MAKEKIT_CORE) %/robot_goals_fallback.mk,$(MAKEFILE_LIST)) | sed -E 's/^([a-zA-Z_-]+):.*## (.*)$$/  \1\t\2/'

# `make install` is robot_body's (mk/container.mk, included by its robot.mk); this robot's part is the hooks in mk/container.mk

# the tests import the robot_body of ROBOT_BODY_DIR; when it is one, the variable itself is dropped so that it does not
# override the made-up folders of the tests
TEST_UNSET = -u AUTO_INSTALL $(if $(wildcard $(ROBOT_BODY_DIR)/robot_body),-u ROBOT_BODY_DIR)
define TEST_CMD
@[ -f $(ROBOT_BODY_MK) ] || echo "NOTE: robot_body not found at $(ROBOT_BODY_DIR): the tests that run make or the door are SKIPPED. Set ROBOT_BODY_DIR=<folder that holds the package robot_body>."
env $(TEST_UNSET) PYTHONPATH="$(ROBOT_BODY_DIR)$${PYTHONPATH:+:$$PYTHONPATH}" python3 -B -m unittest discover -s tests # AUTO_INSTALL=0 on this command line must not leak into the tests that run make
endef
# with the box wiring the recipe of `test` is makekit's (it runs TEST_CMD, here or in the box)
test: ## unit tests (no docker, no ROS)
ifeq ($(BOX_WIRING),)
	$(TEST_CMD)
endif

# the joints of one arm mirrored to the other: make joints-mirror J="23.62,46.34,4.1,-129.12,32.39,24.72,-20" [FROM=left|right] [UNIT=deg|rad]
joints-mirror: ## the 7 joints of one arm (J="..." in deg; FROM=left default, or right; UNIT=rad) mirrored to the other arm
	@[ -n "$(J)" ] || { echo 'usage: make joints-mirror J="a,b,c,d,e,f,g" [FROM=left|right] [UNIT=deg|rad]'; exit 2; }
	@python3 -B -m aiworker_robot.joints_mirror "$(J)" --from $(or $(FROM),left) --unit $(or $(UNIT),deg)

# a cleaned copy <name>_clean of raw bin episodes (the source is only read; docs/vla_bin.md): make bin-data-clean DATA=<name|folder>
# one variable per rule, unset = the tool's default, 0 = that rule off (SPEED: 1 = off, try 1.25; CAMERA_FPS: default 15, 0 = as recorded)
CLEAN_VARS = IDLE_S IDLE_RAD IDLE_KEEP_S LOOP_S LOOP_RAD DIP_CM RIGHT_LOW_CM SMOOTH_CM SPEED JOIN_RAD CAMERA_FPS
CLEAN_FLAGS = $(foreach v,$(CLEAN_VARS),$(if $($(v)),--$(shell echo $(v) | tr 'A-Z_' 'a-z-') $($(v))))
bin-data-clean: ## cleaned copy of raw bin episodes: DATA=<name|folder> [REPORT=1] [OUT=] [EPISODES=] [CAMERA_FPS=15] [SPEED=1.25] [<RULE>=0]
	@[ -n "$(DATA)" ] || { echo 'usage: make bin-data-clean DATA=<dataset name or folder> [REPORT=1] [OUT=folder] [EPISODES=day/ep_0001,...]'; echo '  rules (0 = off): $(CLEAN_VARS)'; exit 2; }
	@OMP_NUM_THREADS=1 nice python3 -B tools/bin_data_clean.py "$(DATA)" $(CLEAN_FLAGS) $(if $(filter 1,$(REPORT)),--report) $(if $(OUT),--out "$(OUT)") $(if $(EPISODES),--episodes "$(EPISODES)")

ci: ## what runs before a commit (a missing robot_body is a failure here, not a skip)
	REQUIRE_ROBOT_BODY=1 $(MAKE) test

# what the verdict checks: RUN_SPEC_<mode> of mk/<mode>.mk (written only inside the verdict tool); end of the unwrapped part
# (no SIM = the real robot: RUN_SPEC_real of mk/real.mk)
RUN_SPEC = $(RUN_SPEC_$(or $(strip $(SIM)),real))
$(RUN_VERDICT_WRITE)
endif
