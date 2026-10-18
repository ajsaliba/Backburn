# Repo audit: `main` @ `806e4b3`, 2026-10-17

**By:** claude.ai review chat, for Charbel · **Mode:** read-only (nothing in the repo was edited)
**How:** read every doc and decision list; rebuilt the history from the fetched git pack; recomputed the simulator's
`config_hash`; ran the Python test suite on a copy of `main` (Linux, Python 3.11, NumPy 2.4.6, SciPy 1.17.1, Gymnasium 1.4.0);
read the C++ spread code of both Unreal projects.

## 1. Verdict
The **training simulator is intact and valid**: Python is still exactly `sim-v1`, the C++ port that Unreal uses is proven equal to
it, and CI now guards both. The main risk is a **second, independent C++ simulator** (`unreal/Wildfire`) with its own untested
physics and its own training/evaluation tools. It must stay view/demo-only until it is validated. The realism fixes found on 10-16
(Part B) are still open and should land before any training.

## 2. Evidence
| Check | Result |
|---|---|
| `config_hash` of `configs/{fire,units,scenario,reward,tiles}.yaml` on `main` | `018aa74ef341` = sim-v1 ✅ |
| Commits since the merge touching `src/fire`, `src/units`, `src/env`, `configs/` | none (only `src/ue_bridge/` added, plus tests `test_ue_core.py`, `test_ue_visuals.py`, `test_ci_pr_checks.py`) ✅ |
| Python tests (independent run, 135 collected without the C++ parity file) | **133 passed, 1 skipped** (stable-baselines3 not installed), **1 not runnable here** (`test_frozen_sets_match_their_tag` needs the git tag) ✅ |
| C++ parity tests (13) | not re-run here (sources nested too deep to copy); CI runs them on every PR; logged result: 0 differing cells over 15 episodes |
| `ruff check .` | clean ✅ |
| `check_contract_sync.py` | `contract.py and contract.ts are in sync (v1)` ✅ |
| Frozen sets vs tag `test-set-v1` | not verifiable without git here; enforced by `pr-checks.yml` + the guard hook |

## 3. What changed since the last review (15 → 17 Oct)
PR #1 (`work` → `main`) · realism Part A report · docs refresh + MIT license + sim-v1 release notes · **C++ port of sim-v1 +
Python bridge + parity tests** (`unreal/WildfireSim`, `unreal/core_build`, `src/ue_bridge`) · Unreal setup guide · first UE 5.8
build + data-driven visuals (`objects.json`) + finer terrain · **standalone UE simulator copied in** (`unreal/Wildfire`) ·
GitHub Actions CI (lint, contract, C++ core, pytest, viewer build, team-rule check, weekly, release, stale, labels, Dependabot).

## 4. Findings, ranked
| # | Severity | Finding | Evidence | Recommendation |
|---|---|---|---|---|
| F1 | **High** | `unreal/Wildfire` is a separate simulator, **not parity-tested**. Its spread keeps **one shared progress value per cell** (`FireGrid::RunSubstep`: per sub-step `Progress[J] += max_k inc`), the rule rejected on 2026-10-14 because paths add up (point fires ~29 % too big). Its 16 tests are the basic §15 set, with no planar-front speed or octagon test. Other differences: clock starts at the alarm (D34), empty bucket at start (D35), Rothermel wind limit on (D31), FM2 under open canopy (D33), LCES crew rules (D48), time-aware A* routing (D39/D48). It ships a training server and an evaluation commandlet (780 decisions/s). | `unreal/Wildfire/Source/WildfireSim/Private/Fire/FireGrid.cpp` L285–350; its README §5 "Not parity-tested" | Write the rule: **view/demo only**. Either feed its view from `WildfireCore`/the Python bridge (preferred), or port the per-direction accumulator and pass the Python spread tests + a validation-set parity check before any use. |
| F2 | Medium | Three viewers (web, UE WildfireSim, UE Wildfire) + two Unreal projects with overlapping view code | repo tree | Pick one main viewer for the demo; freeze the others |
| F3 | Medium (realism) | REALISM_BRIEF Part B not started: strong-wind fires ~3× too narrow; 43 % of fires reach the window edge; REFUELING shown as REFILLING; trucks cross-country; dip site assumed in 58/60 val scenarios; only 2 crews | `docs/audit/2026-10-16-realism.md` | Decide B1–B9 now → `sim-v2` + `test-set-v2` **before** training |
| F4 | Medium | `order_changed` is never reset (`src/units/base.py`), so crews re-plan LINE and drones restart their pattern every decision, even for repeated orders. Copied into C++ on purpose. | `how-unreal-works.md` §4 Q1 | Team decision; fix in both languages in `sim-v2` |
| F5 | Medium (schedule) | No learning code (`src/agents/` missing); Python baselines 4–5 missing (only in the untested standalone sim) | tree | Learning brief next; baselines 4–5 in Python |
| F6 | Low | Docs drift: `CLAUDE.md` setup line still lists separate `uv sync` calls; `CLAUDE.md`/`PROJECT.md` §11 describe the branch practice two ways (the actual practice is feature branches + PRs + CI) | `CLAUDE.md` L125, L131; `PROJECT.md` L380 | One-line fixes in a docs PR |
| F7 | Low | About 20 §16 rows still 🟡 proposed (D15–D29, D30–D58, CI D58) | `PROJECT.md` §16 | One team review session; accept/reject each |
| F8 | Info | Random streams differ between Python (NumPy) and C++ (xoshiro256**): with spotting, aim error and forecast noise on, the two give statistically similar but not identical episodes | `how-unreal-works.md` §3 | If training uses the headless C++ core, evaluate on the same backend, or report which one was used |

## 5. Can Claude write code directly into the repo?
Yes. This chat has approved access to the repo folder on Charbel's laptop and can write files there, and it can run the Python
test suite in its own cloud workspace. Limits: it can't build Unreal / MSVC on the laptop, its shell on the laptop was still
installing during this audit, and git operations that delete or replace files need extra permission. Recommended split:
**Claude Code (on the laptop) builds; this chat plans, reviews and writes briefs/docs**, or prepares patch files for review. No
code was written in this audit.
