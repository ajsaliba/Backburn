# Wildfire project v0.1.0: the plan, contract v1 and the tooling

**Tag:** `project-v0.1.0` on 0ae2058 (merge of `feat/contract-and-configs` into `main`) · **Date:** 2026-10-13 · **Track:** project (the whole repository) · **Contract:** v1 (frozen this day) ·
**Tagged:** 2026-11-25, after the fact (D227). The commit is from the date above.

The repository was created on 2026-10-09 with a two-line README. This first version holds everything the team agreed
before any engine code was written. There is no simulator yet.

## What is in it
- **`PROJECT.md`:** the full spec and plan (environment, units, observation, action, reward, learning, evaluation,
  scope, viewer, roadmap, sanity tests, decision log §16). **`CLAUDE.md`:** the rules for the AI assistant.
- **Contract v1, frozen 2026-10-13:**
  - `src/contract.py` holds the cell states, the 14 observation channels in their fixed order, the units' modes, the
    action vector and `CONTRACT_VERSION = 1`.
  - `web/src/contract.ts` is the TypeScript mirror for the viewer.
- **Configs:** `configs/*.yaml` and `src/config.py`. Every assumed number lives in a config file, never in code.
- **Project tooling:** `.claude/` skills, subagents and hooks; `pyproject.toml` + `uv.lock` (Python 3.11).

**Compare:** [`634ddb8...project-v0.1.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/634ddb8...project-v0.1.0)
