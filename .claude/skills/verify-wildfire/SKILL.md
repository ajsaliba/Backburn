---
name: verify-wildfire
description: Prove that a change works in the running simulator, viewer or project site, and leave evidence (numbers, an episode file, screenshots) for the PR. Use after a change to the simulator, the recorder, the viewer, the live server or the site, when asked to "check it really works", or to capture the UI screenshots a PR needs.
---

# Verify a Wildfire change

Ported from World Monitor's `verify-worldmonitor` skill (D250): name the user-visible outcome, run the smallest proof
that exercises it, and leave evidence behind. Evidence goes to `.claude/verify-evidence/` (gitignored) and from there
into the PR description, never into git.

## 1. Choose the proof

Name the action and the expected result first ("a helicopter DROP wets cells within one cell of its sector centre",
"the Brain panel shows the commander's top-3 sectors"). Then pick the first proof that covers it:

| Outcome | Existing proof (run it first) |
|---|---|
| Fire physics | `uv run pytest -k fire`, `/physics-acceptance`, `/sanity-check` (PROJECT.md §15) |
| Unit behaviour | `uv run python scripts/audit_units.py` (off-road, stacking, speed caps, interception) |
| Env, reward, scenarios | `uv run pytest`, `uv run python scripts/acceptance.py` |
| Recorder / episode format | `uv run python scripts/make_sample_episode.py --policy nearest --seed 13 --tile chouf_01 --start-hour 10`, then `uv run python scripts/check_episode.py <file>` |
| Viewer shows the recording truthfully | `scripts/viewer_truth_reference.py` + `web/scripts/truth-check.mjs` (`web/CLAUDE.md`, "Truth first") |
| Viewer / site UI | manual drive below, plus `npm --prefix web run build` or `npm --prefix site test` |
| Speed | `uv run python scripts/benchmark.py` (report date + machine) |

Extend an existing test when the check should last; a one-off drive proves only what it asserted.

## 2. Launch (UI changes)

One server per run, started by you and stopped by you. Never adopt a server you did not start.

- Viewer replay: `python scripts/launch/launch.py replay` (builds if needed, serves http://localhost:4173).
- Live simulator + viewer: `python scripts/launch/launch.py live` (simulator :8765, viewer :4173 on the Live panel).
- Dev server: `npm --prefix web run dev` (http://localhost:5173).
- Site: `npm --prefix site run dev` (http://localhost:5174, API :3001).

Wait until the page answers 200 before driving it.

## 3. Drive and capture

Use the Playwright MCP tools (`browser_navigate`, `browser_snapshot`, `browser_click`, `browser_take_screenshot`) or
the `webapp-testing` skill's scripts. For each criterion:

1. Navigate, wait for the scene (the viewer's clock `T+h:mm` is visible), act the way a user would.
2. Assert what you can read (text, counts, the clock moving with `.` and `,`), not only that "it rendered".
3. Check the browser console: zero errors is part of the pass.
4. Screenshot the changed UI into `.claude/verify-evidence/<short-name>/` (desktop; also 390×844 for the site),
   named by state (`before.png`, `after.png`, `error.png`).

Software WebGL (no GPU) draws the full viewer scene at ~0.1–0.2 frames/s (D204): use frame-step keys, not playback,
and give the scene time to draw before a screenshot.

## 4. Clean up and report

Stop every process you started (Ctrl+C in the launcher; it kills its children). Report:

- the path exercised and the commit tested (`git rev-parse --short HEAD`);
- each criterion: passed / failed / not checked, with the number or the screenshot that shows it;
- what this proof does NOT cover (no GPU truth check, no live training run, synthetic tile only, …).

Then attach the screenshots to the PR description (AGENTS.md, "Include UI evidence"). Keep "verified locally" and
"PR ready" as separate claims.
