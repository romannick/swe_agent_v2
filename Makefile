CONFIG ?= config.yaml
TASK ?= Add or improve unit tests for authentication endpoints
VENV := .venv
PYTHON := $(VENV)/bin/python

$(VENV):
	python3 -m venv $(VENV)

install: $(VENV)
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -r requirements.txt

pull:
	$(PYTHON) -m scripts.pull_repositories --config $(CONFIG)

index:
	$(PYTHON) -m scripts.index_repositories --config $(CONFIG)

dry-run:
	$(PYTHON) -m scripts.execute_task --config $(CONFIG) --task "$(TASK)" --dry-run

execute:
	$(PYTHON) -m scripts.execute_task --config $(CONFIG) --task "$(TASK)"

test:
	$(PYTHON) pytest

syntax:
	$(PYTHON) -m py_compile $$(find . -name '*.py' -not -path './workspaces/*')
