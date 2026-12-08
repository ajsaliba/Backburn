---
title: Every GitHub Actions job refused ("recent account payments have failed or your spending limit needs to be increased")
date: 2026-11-25
component: HANGAR
problem_type: ci-failure
tags: [actions, billing, required-checks, branch-protection]
---

## Symptom

On PR #61 every job failed in seconds without running a step, with the annotation:

```text
The job was not started because recent account payments have failed or your spending limit needs to be increased.
```

The required checks (`Team rules`, `Title + description`, `Architecture / *`) never turned green, so the PR could not
merge, and the tag-triggered container publishes did not run.

## Cause

An account billing problem on GitHub, not the workflows: nothing in the repository can fix it.

## Fix

The owner fixes it under GitHub → Settings → Billing and plans (payment method or spending limit), then re-runs the
failed jobs (`gh run rerun <id> --failed`). Until then, report the PR as **blocked**, never as passing; run the same
checks locally (`make verify`) and say so in the PR. The weekly CI health scan (`ci-health.yml`) shows such a period
as `failing-main` issues.
