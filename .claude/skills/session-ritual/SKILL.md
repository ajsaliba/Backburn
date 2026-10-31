---
name: session-ritual
description: Start-of-session and end-of-session ritual for the wildfire RL project — find the current brief and tasks, pick the right skill, and before stopping update STATUS, the work log, the journal and report notes and print a tracker log entry. Use at the start of any work session, when the user says "let's start", "what's next", "wrap up", "end session", "before compaction", or asks for a log entry.
---

# Session ritual (start + close)

## Start (keep it cheap)
1. The SessionStart hook already printed the branch, contract version and roadmap week. Read `docs/log/STATUS.md` first,
   then only the brief named there (e.g. `docs/audit/SIMV2_BRIEF.md`) and the `PROJECT.md` section you'll touch.
2. Ask which tracker tasks the human is on (if `ArtifactData` is available, read collection `tasks` of
   https://claude.ai/artifact/AdnwnqpiFXV5EaT57Heu6G for the current week).
3. Be on a feature branch (`/feature-branch`), never on `main`.
4. Load the matching skill:
   - physics → `/fire-physics` + `/physics-acceptance`;
   - env/units/obs/reward → `/env-dev`;
   - maps → `/map-tiles`;
   - viewer → `/viewer-dev`;
   - realism → `/realism-audit`;
   - training/eval → `/experiment-run`;
   - freezing → `/sim-release`;
   - contract → `/contract-change`.

## During
- Small steps; explain *why* (both students must defend every line).
- Tests through the `test-runner` subagent. New number → config YAML + `docs/knowledge/assumptions.md` row.

## Close (do all of it, even if the session was short)
0. **`/docs-sync`:** every Markdown file that describes what changed this session is updated (not only `README.md`).
1. **`docs/log/STATUS.md`:** where we are, the checklist, the next step, open questions, traps learned. It's the first thing the next session reads.
2. **`docs/log/WORKLOG.md`:** one line per commit/result (date · who · type · what · result · commit).
3. **`docs/JOURNAL.md`:** one entry in the template at the top of that file (Who · Type · Commits · Tasks · What · Why ·
   How · Evidence · Decisions · For the report · Next). Append at the bottom, never rewrite old entries.
4. **`docs/REPORT_NOTES.md`:** if a result, figure or lesson appeared, add one line to the right section with its evidence.
5. **§16:** list the rows added this session (✅ team / 🟡 proposed).
6. Print this block for the human to paste into the tracker:
```
date: YYYY-MM-DD · role: A|B|Both · type: Work|Decision|Roadblock|Fix|Learned
what: <one line>
why/result: <one line, numbers with date + machine, baselines next to any result>
tasks done: <tracker task ids>
```
7. Commit the docs (`docs: session close <date>`). Ask before pushing.
