# One name per everyday command (D250, World Monitor's Makefile pattern). Every target only calls a script or tool
# the repository already documents, so `make <target>` and the long command always do the same thing.
# Needs GNU make (Linux/macOS; on Windows: Git Bash with make, or run the command shown by `make -n <target>`).
#
#   make help        this list
#   make setup       install everything (core + training + maps + Numba)
#   make hooks       turn on the git hooks in .githooks/ (pre-commit + pre-push)
#   make lint        ruff + unicode safety + Markdown ratchet (the Lint and CI workflows)
#   make test        pytest
#   make check       contract sync + locked architecture + component docs (the gates CI requires)
#   make verify      lint + check + test: run before pushing a PR
#   make ci-health   the weekly CI health scan, printed only (no issues touched)

.PHONY: help setup hooks lint test check verify ci-health

PY ?= uv run python

help:
	@sed -n 's/^#   make /make /p' Makefile

setup:
	uv sync --extra rl --extra gis --extra speed

hooks:
	git config core.hooksPath .githooks
	@echo "Git hooks on: pre-commit (unicode, ruff, merged-PR guard) and pre-push (base guard, contract, architecture)."

lint:
	uv run ruff check .
	$(PY) scripts/check_unicode_safety.py
	python .github/scripts/markdown_ratchet.py --base origin/main

test:
	uv run pytest -q

check:
	$(PY) scripts/check_contract_sync.py
	$(PY) scripts/check_architecture.py
	$(PY) scripts/check_component_docs.py

verify: lint check test

ci-health:
	python .github/scripts/check_ci_health.py --dry-run
