# MuJoCo sim in the container aiworker_<distro> (SIM=mujoco). The names and the declaration are in mk/container.mk;
# the scene server runs with mujoco_venv and the API with aiworker_venv, both under /venv in the container (docs/containers.md).
# The scene itself is started INSIDE the container by sim/scripts/run_scene.sh (start|stop|status|logs).

# environment handed to the scene script inside the container
# the service port follows the MODE (registry): SIM, else the mode a goal names (terminate-issac), else mujoco
SCENE_MODE = $(or $(strip $(SIM)),$(if $(filter %-issac,$(MAKECMDGOALS)),issac,mujoco))
SCENE_PORT ?= $(call PORTS_SHOW,scene,--mode $(SCENE_MODE))
SCENE_ENV = -e SCENE=$(SCENE) -e ROBOT=$(ROBOT) -e PORT=$(PORT) -e SCENE_PORT=$(SCENE_PORT) -e ROS_DISTRO=$(ROS_DISTRO) -e ROS_DOMAIN_ID=$(SIM_ROS_ID)$(SCENE_ROS)$(if $(SCENE_MOTION), -e MOTION=$(SCENE_MOTION))$(if $(GIVEN_API_HOST), -e API_HOST=$(GIVEN_API_HOST))$(if $(SAVED_API_HOST), -e API_SAVED_HOST=$(SAVED_API_HOST))$(if $(CONTAINER_API_FILE), -e ROBOT_API_FILE=$(CONTAINER_API_FILE))
SCENE_MOTION = $(MOTION)
# ROS=0|1 (rule R14, docs/real_robot.md): handed to the sim, which publishes ROS by default (the SG2 service and the BG2 scene server); only when given
SCENE_ROS = $(if $(filter undefined,$(origin ROS)),, -e ROS=$(ROS))
# API_HOST counts only when given on the make command line or in env.local.mk: one exported in the shell for something
# else must not open the motion API to the network
GIVEN_API_HOST = $(if $(filter command file,$(origin API_HOST)),$(API_HOST))
# who may command (make api-*, robot_body's mk/dashboards.mk): the robot_agent checkout follows the rule of
# ROBOT_BODY_DIR: the env or command-line value, else where `import robot_agent` finds it, else the mounted one
FIND_AGENT := import os, importlib.util as u; s = u.find_spec("robot_agent"); print(os.path.dirname(os.path.dirname(s.origin)) if s and s.origin else "")
MOUNTED_AGENT_DIR = $(abspath $(BOX_WORKDIR))/robot_agent
ROBOT_AGENT_DIR ?= $(or $(shell $(or $(PY),python3) -c '$(FIND_AGENT)'),$(MOUNTED_AGENT_DIR))
API_AGENT_DIR ?= $(ROBOT_AGENT_DIR)
# the container sees only BOX_WORKDIR (as /workdir): a file of another checkout is named to its API
API_FILE_SEEN = $(filter $(abspath $(BOX_WORKDIR))/%,$(abspath $(API_FILE)))
CONTAINER_API_FILE = $(if $(API_ENFORCED),$(patsubst $(abspath $(BOX_WORKDIR))/%,/workdir/%,$(filter-out $(RUNNING_AGENT_DIR)/api.local,$(API_FILE_SEEN))))
# the agent whose code the API runs: the checkout of ROBOT_AGENT_DIR, chosen per run
RUNNING_AGENT_DIR = $(abspath $(ROBOT_AGENT_DIR))
# the host remembered by `make api-set HOST=0.0.0.0` opens the API (never the scene server) when no API_HOST is given,
# and only when the container can enforce the list: it reads that file and its agent has the list at all
API_HOST_SAVED = 1
API_ENFORCED = $(and $(API_FILE_SEEN),$(wildcard $(RUNNING_AGENT_DIR)/robot_agent/api/trusted_dashboards.py))
SAVED_API_HOST = $(if $(GIVEN_API_HOST),,$(if $(API_ENFORCED),$(filter 0.0.0.0,$(API_HOST_NOW))))
# said before a start: edits of an unseen file would not reach the running robot
API_UNSEEN_NOTE = $(if $(and $(wildcard $(API_TOOL)),$(if $(API_FILE_SEEN),,unseen)),echo "WARNING: the container cannot read $(API_FILE) (outside BOX_WORKDIR=$(BOX_WORKDIR)): make api-* changes do not reach this robot" >&2)
# one call of the scene script inside the container, with the code of THIS checkout (robot_body's BOX_EXEC)
SCENE_CODE_ENV = -e AIWORKER_REPO=$(BOX_CHECKOUT_IN) -e ROBOT_BODY_DIR=$(BOX_BODY_IN) -e ROBOT_AGENT_DIR=$(call in_box,$(ROBOT_AGENT_DIR))
# SIM_RATE reaches the sim as ROBOT_BODY_SIM_RATE only when set (robot_body docs/sim_rate.md): unset = the sim's own default
SCENE_RATE_ENV = $(if $(strip $(SIM_RATE)),-e ROBOT_BODY_SIM_RATE=$(strip $(SIM_RATE)))
SCENE_CALL = $(DOCKER) exec $(BOX_EXEC) $(SCENE_CODE_ENV) $(SCENE_RATE_ENV) $(SCENE_ENV) $(SIM_CONTAINER) bash sim/scripts/run_scene.sh
# IS_RUNNING (the container is running: exit 0) and SIM_GUARDED come from robot_body's mk/sim_guard.mk (included by the Makefile)

# The goals run|terminate|status|logs of this mode are the shared flow's (robot_body mk/sim_flow.mk); here: its hooks
.PHONY: build-mujoco check-mujoco declared-robot

# robot.yaml with the variant ROBOT must load and be supported, or nothing is touched (a skeleton is a FAILED line)
declared-robot:
	@env PYTHONPATH=$(ROBOT_BODY_DIR) $(PY) -m robot_body.unified.declaration robot.yaml --robot $(ROBOT) --backend mujoco

# the one-shot check on this host (no docker; needs a python with mujoco: PY=<path>): start the service on a loopback port,
# one move, one rejected move, cancel, stop it (tests/live_smoke.py). CHECK_PORT=0 takes any free port.
CHECK_PORT ?= 0
check-mujoco: declared-robot
	$(call SIM_NEED_MODULE,$(PY),mujoco,check)
	env PYTHONPATH=$(CURDIR):$(ROBOT_BODY_DIR) $(PY) tests/live_smoke.py --port $(CHECK_PORT)

# the SG2 in MuJoCo on this host (no docker; PY=<a python with mujoco>): the ONE motion service of the real robot on the sim link,
# DISARMED, loopback only, with the scene routes (/scene, /rgbd, /camera/<name>.png). Ctrl-C stops it. docs/commands.md
SG2_PORT ?= 9013
SG2_SCENE ?= sg2/workbench_pick_place
.PHONY: sim-sg2
sim-sg2: ## the SG2 in MuJoCo on this host: the real motion service on --link mujoco (PY=<python with mujoco>, SG2_PORT=9013)
	env PYTHONPATH=$(CURDIR):$(ROBOT_BODY_DIR) $(PY) -m aiworker_robot.real --link mujoco --profile ffw_sg2 --host 127.0.0.1 --port $(SG2_PORT) --scene $(SG2_SCENE)

build-mujoco: venv-mujoco ## the same as make install SIM=mujoco: container first, then mujoco_venv (and aiworker_venv when absent)

# The robot model is a download (about 240 MB on disk, Apache-2.0, into the git-ignored sim/third_party); the script clones it only when it is missing.
# FETCH_MODELS=0: `make run` does not download it (then the scene refuses to start without it). AUTO_INSTALL=0 skips it too.
FETCH_MODELS ?= 1
.PHONY: fetch-models

fetch-models: ## download the ROBOTIS MuJoCo robot models once (needs git and the network)
	bash sim/scripts/fetch_models.sh

# hooks of the shared run flow: one action of the scene script, the host ports it serves on, the host download before the
# container step, the warning before the start and the target of `make check` (mounts and setup lists: robot_body)
SIM_CALL_mujoco = $(SCENE_CALL)
SIM_PORTS_mujoco = $(SCENE_PORT) $(PORT)
SIM_PRE_mujoco = $(if $(filter 0,$(FETCH_MODELS)),,fetch-models)
SIM_WARN_mujoco = $(API_UNSEEN_NOTE)
SIM_CHECK_mujoco = check-mujoco

# MOTION: `make run` serves joint states and moves (loopback only: run_scene.sh binds 127.0.0.1 unless API_HOST is given);
# MOTION=0 turns it off. Only this target: run_scene.sh and scene_server.py called by hand keep their default (off).
RUN_MOTION = $(if $(filter undefined,$(origin MOTION)),1,$(MOTION))
run-mujoco: private SCENE_MOTION = $(RUN_MOTION)

# what `make run` checks before it says RUNNING: the API and the scene server answer (the addresses run_scene.sh binds)
RUN_API_HOST = $(or $(filter-out 0.0.0.0,$(GIVEN_API_HOST)),127.0.0.1)
RUN_SCENE_HOST = $(if $(filter 1,$(RUN_MOTION)),127.0.0.1,$(RUN_API_HOST))
# motion off with API_HOST=0.0.0.0 opens the scene server too: the note says so (the address shown stays 127.0.0.1)
RUN_OPEN_NOTE = $(if $(filter 1,$(RUN_MOTION)),,$(if $(filter 0.0.0.0,$(GIVEN_API_HOST)), (also on the network)))
RUN_MOTION_NOTE = motion $(if $(filter 1,$(RUN_MOTION)),on,off)$(if $(or $(GIVEN_API_HOST),$(SAVED_API_HOST)),$(RUN_OPEN_NOTE), (loopback only))
# the sim (ROBOT=ffw_sg2 or ffw_bg2) says `ROS: on domain N` / `ROS: off (reason)` in the RUNNING line: the service or scene server writes the
# words into the container's sim/out and make reads them from there (robot_body's ros_cmd key); job AB gave the BG2 the same line as the SG2.
RUN_SPEC_ROS_mujoco = ros_cmd=$(DOCKER) exec $(SIM_CONTAINER) cat $(BOX_SIM_OUT)/ros_status_$(SCENE_PORT).txt
define RUN_SPEC_mujoco
$(call RUN_SPEC_API,aiworker,mujoco)
$(call RUN_SPEC_SERVICE,scene,http://$(RUN_SCENE_HOST):$(SCENE_PORT))
note=$(RUN_MOTION_NOTE)
$(RUN_SPEC_ROS_mujoco)
log=$(SIM_CONTAINER):$(BOX_SIM_OUT)/api_$(PORT)_$(ROS_DISTRO).log
stop=$(call SIM_STOP_WORDS,mujoco)
timeout=30
$(if $(API_ENFORCED),$(call API_REPORT,$(or $(GIVEN_API_HOST),$(SAVED_API_HOST),127.0.0.1)))
endef
