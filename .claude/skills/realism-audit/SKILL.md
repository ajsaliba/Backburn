---
name: realism-audit
description: Measure whether the wildfire simulator is realistic and learnable before training — fire direction end to end (wind/slope conventions through sampler → physics → recorder → HUD → 3D), unburned islands inside a perimeter, difficulty profile (burned ha at 1/3/6 h, fires out, window-edge contact, first drop/crew time, "do decisions matter"), unit and scale audits. Use after any physics, scenario or unit change (sim-vN), when someone says the fire "goes the wrong way", "doesn't burn", "is too fast", "is impossible", or before tagging a simulator version.
---

# Realism audit (REALISM_BRIEF Part A)

Report of record: `docs/audit/2026-10-16-realism.md` (sim-v1). Brief: `docs/audit/REALISM_BRIEF.md`.
Code: `src/eval/realism.py` (ProbeEnv, lean/angles, wind/slope factors, island reasons) and
`scripts/realism_audit.py` (CLI). **Measures only — never change physics while running it.**

## Run (each writes `experiments/<stamp>_realism_*/` with config, seed, commit, sim version + `summary.md`)
1. Commit first (the run folder records the commit; `+dirty` results are not reportable).
2. `uv run python scripts/realism_audit.py direction` — synthetic A1 (a) wind from W, (b) slope rising NE; measured
   from the RECORDED frames; also writes the two runs into `web/public/data` for the viewer.
3. `cd web && npm run build && npx playwright test tests/direction.spec.ts` (`PW_CHANNEL=chrome` if Playwright's
   Chromium is missing) — the same two runs on screen (`?view=top`); screenshots → `docs/audit/screens/direction-*.jpg`.
4. `uv run python scripts/realism_audit.py val` — 60 frozen val scenarios × do-nothing + nearest (8 workers, ~3 min):
   A1 lean tables + every outlier with an automatic explanation, A3 difficulty tables, decisions-matter classes.
5. `uv run python scripts/realism_audit.py islands [--minute 150 --runs <run ids>]` — A2 map + counts from an episode
   file in `web/public/data/runs/`; figure copied to `docs/audit/realism/`.
6. Fast unit tests: `uv run pytest tests/test_realism.py -q` (incl. all 8 rot/flip cases of the sampler convention).

## Reading the results
- **Sign/convention bug** = (a) or (b) off by > 15° in data, or the screen disagrees with the data. STOP, report, it
  invalidates the simulator version.
- Val leans outside ±60°: check the "explanation" column. Light wind (≤ 4 m/s) near-ties between φw and φs are
  normal; `UNEXPLAINED` must be inspected by hand (print the fire/fuel map around the ignition at that time).
- The test set is never opened here (val only). Never tune on these numbers without a §16 row.
- sim-v1 baselines to compare against: lean within ±60° 96 % (1 h) / 95 % (3 h); edge contact 43 % do-nothing;
  decisions change the outcome in ~65 % of val scenarios; strong-wind fires ≈ 3× too narrow (known, L3).

## After a physics change (sim-v2 …)
Re-run steps 2–5, update the report (new dated file), compare with the numbers above, add a §16 row.
