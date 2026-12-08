# 📚 Documentation map

> Start here. Every question has **one** file that answers it. If two files disagree, the one marked ✅ wins and the other
> is fixed the same day. Updated 2026-10-17 (`main` @ `806e4b3`).

## Non-technical (what and how to use)
| I want to… | Read |
|---|---|
| Understand the project in 5 minutes | [`../README.md`](../README.md) (landing page) · [`USER_GUIDE.md`](USER_GUIDE.md) Part A |
| Every version, command and directory in one file | [`../REPOSITORY.md`](../REPOSITORY.md) |
| Install, run, record, evaluate, view | [`USER_GUIDE.md`](USER_GUIDE.md) Part B ✅ commands |
| Follow the project story (what / when / who / why / how) | [`JOURNAL.md`](JOURNAL.md) |
| Prepare the final report and the defence | [`REPORT_NOTES.md`](REPORT_NOTES.md) |
| The final models: what each is, results with baselines, files, how to use them (D246) | [`FINAL_MODELS.md`](FINAL_MODELS.md) |

## Technical (how it is built)
| I want to… | Read |
|---|---|
| See all layers, languages, libraries, interfaces | [`ARCHITECTURE.md`](ARCHITECTURE.md) ✅ structure |
| See how all components work together from start to finish (six stages, hand-offs) | [`system/END_TO_END.md`](system/END_TO_END.md) |
| See the named components (ATLAS … HANGAR), how they communicate and where the time goes | [`system/SYSTEM_DESIGN.md`](system/SYSTEM_DESIGN.md) · plain language [`system/README.md`](system/README.md) · per component `system/components/<id>/` |
| The exact spec: env, obs, action, reward, scope, roadmap | [`../PROJECT.md`](../PROJECT.md) ✅ spec |
| Every decision and its status | `PROJECT.md` §16 ✅ decisions |
| Every assumed number (🔴) and its source | [`knowledge/assumptions.md`](knowledge/assumptions.md) ✅ numbers |
| Implementation choices D1–D29 in detail | [`knowledge/implementation-decisions.md`](knowledge/implementation-decisions.md) |
| How a module works inside | `how-fire-works.md` · `how-units-work.md` · `how-env-works.md` · `how-maps-work.md` · `how-eval-works.md` · `how-viewer-works.md` · `how-site-works.md` · `how-ci-works.md` · `how-training-works.md` · `how-containers-work.md` · `how-fleet-works.md` (+ the illustrated `FLEETWATCH_GUIDE.md`) |
| Show how the trained commander decides, decision by decision (Brain mode, D241) | [`USER_GUIDE.md`](USER_GUIDE.md) §6.1a · [`how-viewer-works.md`](how-viewer-works.md) "Brain mode" · [`how-training-works.md`](how-training-works.md) "Looking inside the trained network" |
| The rules for Claude Code | [`../CLAUDE.md`](../CLAUDE.md) ✅ AI rules |
| The rules for any AI agent, the git hooks, `make`, CodeQL, CI health, AI review (everything adopted from World Monitor, D250) | [`../AGENTS.md`](../AGENTS.md) · [`how-tooling-works.md`](how-tooling-works.md) |
| A problem that was already solved once · where untrusted input enters | [`solutions/`](solutions/README.md) · [`security/threat-model.md`](security/threat-model.md) |
| Where the last session stopped | [`log/STATUS.md`](log/STATUS.md) |
| Commit-level history | [`log/WORKLOG.md`](log/WORKLOG.md) · [`log/RELEASE-sim-v1.md`](log/RELEASE-sim-v1.md) |
| Which version is current, what each version changed, how to tag one | [`releases/README.md`](releases/README.md) ✅ versions (every track, rules) · [`../CHANGELOG.md`](../CHANGELOG.md) (project versions) · [`releases/UNRELEASED.md`](releases/UNRELEASED.md) (not released yet) · skill `/release-notes` |
| The rules that protect the history (append-only tags, notes, logs, records) | skill `/project-history` (D227) · [`../CLAUDE.md`](../CLAUDE.md) hard rule 11 |
| A check of every doc in the repo | skill `/docs-audit` (one change: `/docs-sync`) |
| Audits, briefs, reviews | [`audit/`](audit/) (latest: `2026-10-17-repo-audit.md`) |

## Who writes what, and when
| File | Written by | When |
|---|---|---|
| `JOURNAL.md` | a human (Charbel / Antonios), drafted by Claude if useful | end of each work session |
| `log/WORKLOG.md`, `log/STATUS.md` | Claude Code | every commit / end of session |
| `PROJECT.md` §16 | whoever makes the decision | in the same PR as the change |
| `ARCHITECTURE.md` | whoever adds a module, layer, language or library | in the same PR |
| `USER_GUIDE.md` | whoever changes a command or a workflow | in the same PR |
| `REPORT_NOTES.md` | humans | whenever a result, figure or lesson appears |
| every other `.md` that describes the changed code (`how-*-works.md`, READMEs, nested `CLAUDE.md`, skills) | whoever makes the change (skill `/docs-sync`) | in the same PR, every change |

> [!TIP]
> **End-of-session ritual (5 min):** one `JOURNAL.md` entry → tick the tracker tasks → a line in `REPORT_NOTES.md` if a result
> or lesson appeared → commit `docs: journal <date>`.
