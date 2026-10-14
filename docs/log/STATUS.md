# STATUS — where we are (read this first after a context compaction)

**Updated:** 2026-10-14 ~23:40 · **Branch:** `work` (local only — `git push` was blocked by the permission
classifier; Charbel must push or allow it) · **Tags:** `test-set-v1` · **Brief:** `docs/audit/FIX_BRIEF.md`
**Tests:** 100 pass (`.venv/Scripts/python.exe -m pytest -q`) · ruff clean · working tree clean.

## Commits this round (oldest → newest)
cd05b99 briefs · 7421578 Playwright MCP · 3679312 work log · e60d3e0 hook warns w/o uv · 2b53f8d drei 9.122 ·
7b276c5 **Phase 2 physics** · e0565b3 **CUDA torch** · 309c2d4 **Phase 3 env** · 70672c2 log ·
1cbf82e **Phases 4–5 maps + frozen sets** (tag test-set-v1) · ffd0eb2 **eval harness** · (this file)

## Checklist (FIX_BRIEF phases)
- [x] 0 Branch `work`, briefs in docs/audit, Playwright MCP only (Charbel's choice) — [ ] push (blocked)
- [x] 1 CUDA torch 2.14.1+cu130 verified on RTX 4050 · README one-command sync · hook warning · npm prod advisories 0
      — [ ] README test count still says 47 (now 100) → fix in Phase 9
- [x] 2 Fire engine sim-v1 (accumulator, caps, crown, noise, burn-out) — physics-reviewer COMMIT
- [x] 3 Reward Q2, D10 metrics, D4 water, drones off, FM8, bases + alarm
- [x] 4 Tile bank (60 tiles, gitignored, `scripts/build_tile_bank.py --build`), Ehden test tile, Bentael val
      — FIRMS skipped (no key)
- [x] 5 test_set.yaml / val_set.yaml frozen, guard + settings, tag test-set-v1
- [~] 6 **IN PROGRESS** (2026-10-15): benchmark found sim-v1 slow (170 steps/s, 26 dec/s); 3 bit-identical
      speed-ups on disk, uncommitted (355 / ~32); **waiting for Charbel: Numba for spread (recommended)?**
      Progress report for review: docs/audit/2026-10-15-progress-report.md. Remaining: benchmarks (fire / env / 10 workers), ROS stats over 300 scenarios, baselines 1–3 on the
      validation set (`python -m src.eval.run_set --set val`, ~3 min), **GPU PPO smoke ≤ 3 min (approved by Charbel)**,
      then tag `sim-v1` (configs/sim.yaml exists, sim_version 1, config_hash c5379d78a354 at time of writing),
      regenerate viewer sample runs (≥ 4 tiles incl. 1 val tile, no test tiles) + runs/index.json
- [ ] 7 Viewer performance (measure first: prod build, chrome://gpu, bisect URL flags; Playwright MCP needs a
      Claude Code restart to load) · [ ] 8 Viewer feel + Playwright smoke test · [ ] 9 Docs sync (list in brief)
- [~] 10 eval harness done (ffd0eb2); [ ] baselines 4–5, [ ] abstract MDP + VI + Q-learning
- [ ] Report `docs/audit/2026-10-15-round2.md` + chat summary (format at the end of FIX_BRIEF)

## Key measured numbers (2026-10-14, i7-13650HX / RTX 4050)
- Planar spread vs Rothermel: head & back within ±1 % (before: 4.2× head, 4–5× back at no wind); no-wind area 0.900 πR².
- Crown FM10 very dry 10 m/s = 27.7 m/min (≈ 8× sheltered surface run; 3.34× FM10 at 0.4·U20).
- D4 effect on nearest-flames (20 seeds, train tiles): value lost +19 %, burned +51 %, fires out 12→6/20.
- Old audit numbers (before fixes): fire 1,276–1,323 steps/s, env 68.4 dec/s, 10 workers 329 dec/s — must be re-measured.

## Open questions for the team (also in PROJECT.md §16 as 🟡 proposed)
1. Crown rule: keep literal Rothermel 1991 (≈ 8× surface) or `ros_factor` ≈ 1.5 (3–4× surface)?
2. WET cells now stop a fire for good (drops much stronger) — keep 30 min wet duration?
3. Per-direction progress, burn-out rule, fuel-from-landcover, heli turnout 5–10 min, Ehden centre + cedar box,
   bank polygon, scenario-set details — accept / reject each.

## Traps learned (don't repeat)
- `uv` is NOT on Claude Code's PATH this session (installed after start): use `.venv/Scripts/python.exe`, run ruff by hand
  (`-m ruff format` AND `-m ruff check`). Restart Claude Code to fix PATH and load the Playwright MCP.
- PostgreSQL sets PROJ_LIB/GDAL_DATA globally → handled in `build_tile.use_bundled_proj_data()`.
- Python `write_text` on Windows writes CRLF → always pass `newline="\n"`.
- The guard hook denies any Bash line with a write command (`rm/cp/mv/sed -i/>`) next to `configs/test_set.yaml` or
  `val_set.yaml`, even inside a commit message → write commit messages to a file and use `git commit -F`.
- Brief rule: ask before > 5 min runs or > 1 GB downloads; one commit per item where files allow it.
