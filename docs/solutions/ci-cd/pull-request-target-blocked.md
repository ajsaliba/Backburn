---
title: Labeler and Contributor trust end in "startup_failure" on every PR ("This run likely failed because of a workflow file issue")
date: 2026-12-08
component: HANGAR
problem_type: ci-failure
tags: [actions, pull_request_target, labeler, public-repo]
---

## Symptom

Every run of `label.yml` (and of the first version of `contributor-trust.yml`) ended in `startup_failure` with no job,
and `gh run view` said only "This run likely failed because of a workflow file issue". `actionlint` found nothing.

## Cause

The run page's annotation (not shown by `gh`; read it on github.com) said:

```text
GitHub restricts `pull_request_target` on public repositories by default. To allow the event trigger, configure an
Actions policy.
```

Both workflows used `pull_request_target`. The repository went public on 2026-12-08.

## Fix

D251: `label.yml` uses `pull_request` and skips Dependabot and fork PRs (read-only token). Contributor trust became
two workflows: a read-only `pull_request` stage that records the PR number, and a `workflow_run` stage that labels,
treating the artifact as untrusted. Do not reintroduce `pull_request_target`; if a new workflow seems to need it, use
the same two-stage pattern. When `gh` gives no reason for a `startup_failure`, open the run page: the annotation is
there.
