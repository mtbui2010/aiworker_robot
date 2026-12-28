# The aiworker_robot site (MkDocs). `make help` lists the commands; `make run` opens the site on this computer.
# MkDocs runs from the repository root, so a page embeds real code with a repo-relative path.
.DEFAULT_GOAL := help
SHELL := /bin/bash
.ONESHELL:
.PHONY: help install run terminate status logs check build test diagrams

PYTHON ?= python3
PORT ?= 8781
HOST := 127.0.0.1
ROOT := $(abspath $(CURDIR)/..)
RUN_ROOT := run
PID_FILE := $(RUN_ROOT)/serve.pid
MKDOCS := $(CURDIR)/.venv/bin/mkdocs
URL := http://$(HOST):$(PORT)/aiworker_robot/
# kernel start time of a pid: tells our process from a later one that reused the pid
START_STAMP := sh -c 'sed "s/.*) //" /proc/$$1/stat | cut -d" " -f20' --

help: ## list the commands
	@grep -E '^[a-z-]+:.*##' $(firstword $(MAKEFILE_LIST)) | sed 's/:.*## /\t/' | expand -t 12

install: ## create website/.venv with MkDocs
	$(PYTHON) -m venv .venv && .venv/bin/python -m pip install -q -r requirements.txt

$(MKDOCS):
	$(MAKE) --no-print-directory install

run: terminate $(MKDOCS) ## serve the site (stops the server started before)
	mkdir -p $(RUN_ROOT)
	cd $(ROOT)
	setsid nohup $(MKDOCS) serve -f website/mkdocs.yml -a $(HOST):$(PORT) > website/$(RUN_ROOT)/serve.log 2>&1 &
	pid=$$!
	cd website
	echo "$$pid $$($(START_STAMP) $$pid)" > $(PID_FILE)
	for i in $$(seq 90); do
	  if ! kill -0 $$pid 2>/dev/null; then
	    echo "FAILED site: the server exited (is port $(PORT) taken? try PORT=<n>)"; tail -n 8 $(RUN_ROOT)/serve.log; rm -f $(PID_FILE); exit 1
	  fi
	  # the page must be ours, not whatever else listens on this port
	  if curl -fsSL $(URL) 2>/dev/null | grep -q "aiworker_robot"; then
	    echo "RUNNING site: $(URL) (pid $$pid, log website/$(RUN_ROOT)/serve.log)"; exit 0
	  fi
	  sleep 1
	done
	echo "FAILED site: no answer after 90 s"; tail -n 15 $(RUN_ROOT)/serve.log; exit 1

terminate: ## stop the server this Makefile started
	@if [ ! -f "$(PID_FILE)" ]; then echo "nothing started by this Makefile"; exit 0; fi
	read pid stamp < "$(PID_FILE)"
	if ! kill -0 $$pid 2>/dev/null; then echo "pid $$pid already gone"
	elif [ "$$($(START_STAMP) $$pid)" != "$$stamp" ]; then echo "pid $$pid is not the process this Makefile started: left alone"
	else kill $$pid; echo "stopped pid $$pid"; fi
	rm -f "$(PID_FILE)"

status: ## is the server running?
	@if [ -f "$(PID_FILE)" ] && read pid stamp < "$(PID_FILE)" && kill -0 $$pid 2>/dev/null; then
	  echo "site: running, pid $$pid, $(URL)"
	else echo "site: not running"; exit 1; fi

logs: ## last lines of the server log
	@tail -n 40 $(RUN_ROOT)/serve.log

check: ## ask the running server for the home page
	@curl -fsSL $(URL) 2>/dev/null | grep -q "aiworker_robot" && echo "OK the site answers on port $(PORT)" || { echo "FAILED no answer on port $(PORT)"; exit 1; }

build: $(MKDOCS) ## build the static site into website/site/
	cd $(ROOT) && $(MKDOCS) build -f website/mkdocs.yml

test: $(MKDOCS) ## strict build, then check every embedded code range
	cd $(ROOT) && $(MKDOCS) build --strict -f website/mkdocs.yml && $(PYTHON) -B website/tools/check_refs.py

diagrams: ## rebuild every SVG from tools/diagrams/*.json
	bash tools/diagrams/build.sh
