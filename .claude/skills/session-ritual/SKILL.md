---
name: session-ritual
description: Start-of-session and end-of-session ritual for the wildfire RL project — find this week's tasks, pick the right skill, and write the tracker log entry before stopping. Use at the start of any work session, when the user says "let's start", "what's next", "wrap up", "end session", or asks for a log entry.
---

# Session ritual (PROJECT.md §17)

## Start (keep it cheap)
1. The SessionStart hook already printed branch, contract version and roadmap week. Do **not** re-read
   all of PROJECT.md; read only the section for the area you'll touch (map in CLAUDE.md).
2. Ask which tracker tasks the human is on (Claude Code cannot read the claude.ai tracker unless artifact
   tools are present; if `ArtifactData` exists, read collection `tasks` of
   https://claude.ai/artifact/AdnwnqpiFXV5EaT57Heu6G filtered to the current week).
3. Make sure you are on a feature branch (`/feature-branch`), never on `main`.
4. Load the matching skill: physics → `/fire-physics` · env/units/obs/reward → `/env-dev` ·
   maps → `/map-tiles` · viewer → `/viewer-dev` · training/eval → `/experiment-run`.

## During
- Small steps; explain *why* (students must defend every line).
- Run tests through the `test-runner` subagent (returns only failures → saves context).
- New assumption/number? → config YAML + a row in `docs/knowledge/assumptions.md`.

## End — produce this block for the human to paste into the tracker
```
date: YYYY-MM-DD · role: A|B · type: Work|Decision|Roadblock|Fix|Learned
what: <one line>
why/result: <one line, include test status / numbers WITH baselines>
tasks done: <tracker task titles>
```
If something broke or taught you something, also add a row to PROJECT.md §19.
If a decision was made, add a §16 row (status "🟡 proposed" until both teammates agree).
