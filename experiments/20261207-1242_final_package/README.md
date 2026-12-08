# Final models package (2026-12-07)

Delivered to the team on 2026-12-07 (Charbel + Claude). A copy of `dist/final_models_2026-12-07_b.zip`, which stays in
place on Charbel's laptop.

- `final_models_2026-12-07_b.zip`: the 5 final models (R1, U1b, B best, lab PPO `full_3366240_steps`, DAgger clone) with a
  README that lists each model's SHA-256 and how to load it (`ppo:` loader).
- `final_models_2026-12-07_b.zip.sha256`: SHA-256 of the zip (`966a1731…`).
- The zip is stored in Git LFS (it is over GitHub's 100 MB limit). After cloning, run `git lfs pull` to get the real file.

Model checksums: `docs/audit/fine_tuning/MODEL_CHECKSUMS.md` (U1b and B best in `## Update 2026-12-07`).
Results: `docs/report/RL_EXPERIMENTS_2026.md` §5.3.

Also delivered with it (same push, records + final model, no checkpoints):
- `experiments/20261207-0930_test2*`: the second test use (rules `docs/audit/fine_tuning/TEST2_RULES_2026-12-07.md`).
- `experiments/20261206-2145_unitnet_U1b_imitation/`: U1b, the best pure policy.
- `experiments/20261205-1818_finetune_R1/`: R1, the model inside the lookahead commander L1.
