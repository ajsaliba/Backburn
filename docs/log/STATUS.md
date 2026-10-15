# STATUS — where we are (read this first after a context compaction)

**Updated:** 2026-10-15 (after review steps 1–6) · **Branch:** `work` (local only — `git push` was blocked by the permission
classifier; Charbel must push or allow it) · **Tags:** `test-set-v1` · **Brief:** `docs/audit/FIX_BRIEF.md`
**Tests:** 110 pass (`uv run pytest -q`; uv on PATH since the restart) · ruff clean · working tree clean.

## Commits this round (oldest → newest)
cd05b99 briefs · 7421578 Playwright MCP · 3679312 work log · e60d3e0 hook warns w/o uv · 2b53f8d drei 9.122 ·
7b276c5 **Phase 2 physics** · e0565b3 **CUDA torch** · 309c2d4 **Phase 3 env** · 70672c2 log ·
1cbf82e **Phases 4–5 maps + frozen sets** (tag test-set-v1) · ffd0eb2 **eval harness** · (this file)

## Checklist (REVIEW_ROUND2.md order of work — scope: environment + scripts only, NO learning this round)
- [x] Phases 0–5 + eval harness (see commits above)
- [x] R1 speed-ups committed (c11b2fa, bit-identical)
- [x] R2 D1 wet delays (a079195) + crew escape fixes D15/D16 (670b96e) + training start hours 75 % day (06bad28)
- [x] R3 Courant 1.0 / 4 sub-steps adopted (724c2b3) — identical errors, measured
- [~] R4 Numba HELD BACK: fixed benchmark meets all budgets in NumPy (6347677): fire 1,052 · env 87.7 · 10 workers 372.8
      → revisit only if the PPO throughput check < 300 dec/s (CLAUDE.md: Numba only if a benchmark proves it's needed)
- [x] physics-reviewer on D1 + crews: COMMIT; follow-ups applied (3324f7a: embers only from flaming cells)
- [x] R5 truncation + NaN tests (65a3db8)
- [x] R6 crown text, accepted rows, L2, coverage levels (56a445e) — fuel-model → coverage-level table still unverified
- [x] R7 Phase 6: ROS stats (bfc2198) · val baselines + sensitivity (87ee994) · PPO throughput 98.2 dec/s incl. learning,
      927 MiB GPU (6598e15, BLAS fix) · sim-v1 tagged (d1b2f72) · viewer samples (5737de1)
- [~] Phase 7 viewer perf: measured + presets committed (4bf17a0); WAITING for Charbel's Chrome numbers (chrome://gpu,
      ?perf=1&t=240&paused=1&quality=high|medium|low at 2560×1600) — targets RTX High ≥ 60 FPS, iGPU Low ≥ 30, ≤ 150 calls
      (High is 182 → open), heap ±10 % over 3 replays (not yet measured)
- [ ] Phase 8 viewer feel + Playwright smoke test · Phase 9 docs sync · Phase 10 baselines 4–5 only
- [ ] Environment completion report docs/audit/2026-10-15-round2.md → STOP and wait
- [ ] Charbel pushes work + tags
Open for the team: per-fuel smoulder cap (D17) · proposed rows D15/D16, Courant 1.0, embers · ~old D2–D14 list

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
- Never write code containing "
" through sed or a bash heredoc → the escape becomes a real newline (happened twice).
- Chromium throttles an occluded window to 1 FPS: Playwright FPS is indicative only; counts (calls, triangles) are reliable.
- Run parallel workers with src/parallel.single_threaded_workers() (OpenBLAS commit memory on Windows).
