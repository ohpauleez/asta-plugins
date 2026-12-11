.PHONY: test lint check model spec-check
PYTHON ?= python3

test:
	$(PYTHON) -m pytest

lint:
	ruff check .
	ruff format --check .

check: lint test

model:
	$(PYTHON) -m pytest tests/differential

spec-check:
	$(PYTHON) scripts/snapshot-spec.py --check
