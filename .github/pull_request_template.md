## What
<!-- One or two sentences: what this PR changes. Title format: type(scope): summary, e.g. feat(fire): 16 spread directions -->

## Why
<!-- The reason: brief / tracker task id (e.g. w2-01) / issue ("Closes #12") / decision row (PROJECT.md §16 Dxx). -->

## How it was tested
<!-- Commands and numbers: pytest counts, benchmark (date + machine), viewer check, before → after. -->

## Checklist
- [ ] Every new assumed number is in `configs/*.yaml` and flagged (🔴/🟡)
- [ ] `PROJECT.md` §16 row for each decision (rule 7) · contract unchanged, or `/contract-change` followed
- [ ] `docs/how-<module>-works.md` updated if behaviour changed
- [ ] No test-set data touched · experiment folders have config + seed + commit
