---
title: The Claude guard hook blocks a Bash command that only QUOTES a forbidden git command
date: 2026-11-25
component: repo
problem_type: tooling
tags: [claude-hooks, guard, history, pr-body]
---

## Symptom

A `gh pr create --body "..."` (or a heredoc) whose text merely mentions a tag deletion or a force push is refused by
`.claude/hooks/guard.py` (rule 5, append-only history, D227), even though nothing destructive runs.

## Cause

The guard matches the command TEXT with a regular expression; it cannot tell a quoted example from a real command.
That is deliberate: a false refusal costs a minute, a missed real one rewrites history.

## Fix

Write long PR bodies or notes to a file with the Write tool, then pass the file (`gh pr create --body-file pr.md`).
Do not weaken the regex.
