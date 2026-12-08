---
title: Site deploy fails before starting and the "production" deployment stays "queued" (concurrency deadlock)
date: 2026-12-08
component: HANGAR
problem_type: ci-failure
tags: [actions, concurrency, deploy-site, environments]
---

## Symptom

After the D250 merge (`b987a1e`), the `Deploy to Cloudflare (main)` job of `deploy-site.yml` failed in under a second:
no runner, no steps, no log (`gh run view --log-failed` says "log not found"). The repository's Deployments panel
showed `production` as **queued**: GitHub had created the deployment for the job's `environment:` but the job never
ran, so no status was ever posted.

## Cause

D250 added a workflow-level group to every workflow. In `deploy-site.yml` it was
`deploy-site-${{ github.event.pull_request.number || 'production' }}`, which on a push to `main` is
`deploy-site-production`: exactly the name of the production job's own `concurrency.group`. The job then waits for
the group its own run already holds; GitHub detects the deadlock and fails the job before it starts.

## Fix

Remove the workflow-level `concurrency:` from `deploy-site.yml`; the two jobs keep their own groups (PR previews
cancel older ones, production deploys queue). Rule: a workflow whose jobs declare `concurrency:` gets no
workflow-level group, or one whose name can never equal a job's group.

## Check

```bash
grep -n "group:" .github/workflows/*.yml   # no workflow group may equal a job group in the same file
```

The next push to `main` touching `site/` or `web/`, or Actions → Deploy site → Run workflow, deploys and moves
`production` out of "queued".
