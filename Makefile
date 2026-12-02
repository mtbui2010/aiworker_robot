# make install | make run (includes make terminate) | make terminate | make test
-include env.local.mk
PY ?= python3
RUN_CMD ?=
RUN_ROOT ?= run
PID_FILE := $(RUN_ROOT)/.app.pid
.PHONY: install run terminate test help
SHELL := /bin/bash
.ONESHELL:

help:
	@sed -n '1p' Makefile

install:
	$(PY) -m venv .venv
	.venv/bin/python -m pip install -q --upgrade pip
	@if [ -f pyproject.toml ]; then .venv/bin/python -m pip install -q -e .; else echo "nothing to install yet: add dependencies here"; fi

# run includes terminate: a second `make run` restarts what this Makefile started (set RUN_CMD, e.g. RUN_CMD='.venv/bin/python -m NAME')
run: terminate
	@[ -n "$(RUN_CMD)" ] || { echo "nothing to run yet: set RUN_CMD (env.local.mk or make run RUN_CMD=...)"; exit 0; }
	mkdir -p $(RUN_ROOT)
	setsid nohup $(RUN_CMD) > $(RUN_ROOT)/app.log 2>&1 & echo $$! > $(PID_FILE)
	echo "started pid $$(cat $(PID_FILE)) (log: $(RUN_ROOT)/app.log)"

terminate:
	@if [ ! -f "$(PID_FILE)" ]; then echo "nothing started by this Makefile"; exit 0; fi
	pid=$$(cat "$(PID_FILE)"); if kill -0 $$pid 2>/dev/null; then kill $$pid; echo "stopped pid $$pid"; fi; rm -f "$(PID_FILE)"

test:
	python3 -B -m unittest discover -s tests -v
