.PHONY: setup test demo eval lint audit

PYTHON := .venv/Scripts/python.exe

setup:
	python -m venv --system-site-packages .venv
	$(PYTHON) -m pip install -e .
	$(PYTHON) scripts/generate_datasets.py

test:
	$(PYTHON) -m pytest -q

lint:
	$(PYTHON) -m ruff check src tests scripts
	$(PYTHON) -m mypy src/specripple

demo:
	$(PYTHON) scripts/run_demo.py

eval:
	$(PYTHON) scripts/run_evaluation.py

audit:
	$(PYTHON) scripts/audit_hardcoding.py
