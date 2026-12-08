---
title: README star chart shows "Repo not included in the dataset yet"
date: 2026-12-08
component: repo
problem_type: docs
tags: [readme, star-history]
---

## Symptom

The star-history image in `README.md` rendered an error card instead of a chart.

## Cause

The image came from the `star-history.dera.page` mirror, which has no data for this repository.

## Fix

Use `https://api.star-history.com/svg?repos=ajsaliba/wildfire-multi-agent&type=Date` (repository name in lower case),
PR #74.
