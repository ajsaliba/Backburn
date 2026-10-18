# src/env — notes for Claude (loads only when working here)

- Shapes, channel order, vec layout, modes, info keys and episode-file keys come from `src/contract.py`;
  never hard-code them here. Changing them = `/contract-change`.
- Reward terms are contract; weights are in `configs/reward.yaml`. Never add activity rewards.
- Every random draw uses `self.np_random` (Gymnasium seeding) → same seed, same episode (tested).
- Keep `tests/test_env.py` green, especially `test_gymnasium_checker`, `test_same_seed_gives_identical_episode`,
  `test_test_tiles_are_never_used_for_training` and `test_recorder_frames_rebuild_the_final_state`.
- Performance budget: full env ≥ ~80 decisions/s (`uv run python scripts/benchmark.py`).
- Viewer data: `uv run python scripts/make_sample_episode.py` → `web/public/data/`.
- Human explanation: `docs/how-env-works.md`.
- **C++ mirror (Unreal):** `WfEnv.cpp`, `WfRouting.cpp` (threat), `WfProtocol.cpp` in `unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core` is **frozen at sim-v1** (team decision 2026-10-18, PROJECT.md §16 D59). Python is the only simulator: do **not** port changes there; `tests/test_ue_core.py` is skipped.
  branch; then `uv run python scripts/build_ue_core.py --test` + `uv run pytest tests/test_ue_core.py -q`
  (whole episodes must still match cell by cell). See `docs/how-unreal-works.md`.
