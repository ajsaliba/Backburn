---
title: Git hooks fail on Windows with "Python was not found; run without arguments to install from the Microsoft Store"
date: 2026-12-08
component: repo
problem_type: tooling
tags: [windows, git-hooks, python]
---

## Symptom

```text
Python was not found; run without arguments to install from the Microsoft Store, or disable this shortcut ...
```

from `.githooks/pre-commit` in a checkout (or worktree) without a `.venv`.

## Cause

On Windows, `python3` / `python` on PATH can be the Microsoft Store "app execution alias": it exists, so
`command -v python3` finds it, but it only prints an install hint and exits non-zero.

## Fix

`.githooks/_python.sh` tries each candidate by actually running it (`$WILDFIRE_PYTHON`, `.venv`, `python3`, `python`,
`py`) and keeps the first Python ≥ 3.11 that works. In a fresh worktree run `uv sync` first, or point
`WILDFIRE_PYTHON` at another checkout's `.venv` interpreter. Turning the alias off (Settings → Apps → Advanced app
settings → App execution aliases) also works.
