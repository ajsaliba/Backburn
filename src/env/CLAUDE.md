# src/env — notes for Claude (loads only when working here)

- Shapes, channel order, vec layout, modes, info keys and episode-file keys come from `src/contract.py`;
  never hard-code them here. Changing them = `/contract-change`.
- Reward terms are contract; weights are in `configs/reward.yaml`. Never add activity rewards.
- Every random draw uses `self.np_random` (Gymnasium seeding) → same seed, same episode (tested).
- Keep `tests/test_env.py` green, especially `test_gymnasium_checker`, `test_same_seed_gives_identical_episode`,
  `test_test_tiles_are_never_used_for_training` and `test_recorder_frames_rebuild_the_final_state`.
- Performance budget (PROJECT.md §15): full env ≥ 50 decisions/s per process (`scripts/benchmark.py --window`);
  training ≥ 300 aggregate, measured by the training component once it exists (the PPO smoke test was removed, D168).
- Contract v2: the window is W × W (`scenario.window.cells`); never assume 128 — use `env.n_cells`, `ctx.n_cells`,
  `obs_cells(W)`. A burning border cell = escape (terminated, `escape_penalty`).
- Training scenarios (`scenario.py`): the wind-shift draws use their own generator (D69) so other draws
  never move; the wind walk has its own generator too (S9). Don't add draws to the episode `rng` mid-sampling.
- **One fire per map** (D161, supersedes D121): `sample_scenario` places exactly one ignition at minute 0. Do not add
  second fires or per-fire tracking. The env still lights every ignition a scenario lists at its `ignition_times`, so the
  frozen v1 sets (19 + 20 two-fire entries) replay as stored: keep that path working.
- Episode format v2 (D122): CHRONICLE (`recorder.py`, D162) builds the header (`episode_header`), each unit's entry
  (`unit_entry`: `path`, `reason`, `target`, `fuel`, `water_L`), the frames, the `ending` and the map file; the env only
  calls `start_recording` / `record_minute` / `recorder.decide` / `episode_ending`, and builds the decision log (it is also
  `info["decision"]`). Never put recording logic back in `wildfire_env.py`. Key lists `EPISODE_*` in `src/contract.py`;
  `scripts/check_episode.py` must stay clean on every recorded file.
- Viewer data: `uv run python scripts/make_sample_episode.py` → `web/public/data/`.
- Tiles come from ATLAS (`src/mapprep/catalog.py`: `load_tiles`, `load_tile`, `tile_split`, `MAPS_DIR`, D162); the cache
  is shared per process (D159), so never modify a loaded `TileMap` in place (crop first; `crop` copies). Training code (COMMANDER, planned, `src/agents/`) must not reach into the env's internals: obs, masks, reward only.
- Never name a unit class or branch on a unit's type here (D163): create units with `build_unit` (`src/units/registry.py`)
  and ask the unit (`allowed_modes(night)`, `check_caught`, `revealed`, `airborne_min`, `fuel_left_min`, `disabled`,
  `ground_crew`). Logistics placement lives in `logistics.py` (D166): keep its random draws in order.
- Imports must stay inside ARENA's `depends_on` (`docs/system/components.yaml`); `tests/test_architecture.py` checks it.
  Policies by name only: `src.policies.get_policy`, never `src.baselines` (D164, D165).
- Component docs: ARENA (`docs/system/components/arena/`), CHRONICLE (`docs/system/components/chronicle/`).
- Human explanation: `docs/how-env-works.md`.
