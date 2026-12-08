# Documented solutions

One file per problem that cost real time to solve, so nobody (human or agent) solves it twice. Ported from World
Monitor's `docs/solutions/` (D250). Read the matching folder before working on an area with a prior fix; add a file
when you fix something non-obvious.

## Layout

```text
docs/solutions/
  ci-cd/      GitHub Actions, branch protection, releases, containers
  tooling/    hooks, scripts, local setup, agents
  docs/       documentation, README, site content
  physics/    fire engine and unit behaviour (add when the first one appears)
  security/   vulnerabilities and hardening (add when the first one appears)
```

## File format

File name: `<short-kebab-summary>.md`. Front matter is grep-able, so keep the keys:

```markdown
---
title: One line, the symptom in the words someone would search for
date: YYYY-MM-DD
component: HANGAR            # the owning component in docs/system/components.yaml, or "repo"
problem_type: ci-failure     # ci-failure | wrong-result | slow | crash | tooling | docs | security
tags: [actions, billing]
---

## Symptom
What you saw (exact error text in a code block).

## Cause
What was actually wrong, and how it was proven.

## Fix
What was changed (PR / commit / decision Dnnn), and what to do if it happens again.
```

Find one: `rg -l "tags:.*billing" docs/solutions` or `rg -l "component: EMBER" docs/solutions`.

These files are a record: correct a wrong one with an `## Update YYYY-MM-DD` section instead of rewriting it.
