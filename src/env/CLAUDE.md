# src/env — notes for Claude (loads only when working here)

- Shapes, channel order, vec layout, modes, info keys and episode-file keys come from `src/contract.py`;
  never hard-code them here. Changing them = `/contract-change`.
- Reward terms are contract; weights are in `configs/reward.yaml`. Never add activity rewards.
- Every random draw uses `self.np_random` (Gymnasium seeding) → same seed, same episode (tested).
- Keep `tests/test_env.py` green, especially `test_gymnasium_checker`, `test_same_seed_gives_identical_episode`,
  `test_test_tiles_are_never_used_for_training` and `test_recorder_frames_rebuild_the_final_state`.
- Performance budget (PROJECT.md §15): full env ≥ 50 decisions/s per process (`scripts/benchmark.py --window`);
  training ≥ 300 aggregate measured with the PPO smoke test (`scripts/ppo_smoke.py`, team 2026-10-22).
- Contract v2: the window is W × W (`scenario.window.cells`); never assume 128 — use `env.n_cells`, `ctx.n_cells`,
  `obs_cells(W)`. A burning border cell = escape (terminated, `escape_penalty`).
- Training scenarios (`scenario.py`): second fire / wind shift draws use their own generator (D69) so other draws
  never move; the wind walk has its own generator too (S9). Don't add draws to the episode `rng` mid-sampling.
- Several fires (D121): `n_fires` (config / `WildfireEnv(n_fires=)` / `reset(options={"n_fires": K})` / `--fires`);
  extra fires drawn from `default_rng([variation_seed, 6])`; `fires.py` `FireTracker` labels cells per fire → `info["fires"]`.
  Call `self.fires.lit(k)` wherever fire k is ignited and `self.fires.spread(result.newly_burning)` after every fire step.
- Episode format v2 (D122): the env builds the header (`_episode_header`), each unit's entry (`_unit_entry`: `path`,
  `reason`, `target`, `fuel`, `water_L`), the decision log (`step`, also `info["decision"]`) and `ending`; key lists
  `EPISODE_*` in `src/contract.py`; `scripts/check_episode.py` must stay clean on every recorded file.
- Viewer data: `uv run python scripts/make_sample_episode.py` → `web/public/data/`.
- Human explanation: `docs/how-env-works.md`.
- **C++ mirror (Unreal):** `WfEnv.cpp`, `WfRouting.cpp` (threat), `WfProtocol.cpp` in `unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core` is **frozen at sim-v1** (team decision 2026-10-18, PROJECT.md §16 D59). Python is the only simulator: do **not** port changes there; `tests/test_ue_core.py` is skipped.
  History of the sim-v1 port: `docs/how-unreal-works.md`.
