# PPO-LEI chain (D239): PPO + lookahead expert iteration

Plan, gates and STOP rules: [`docs/audit/fine_tuning/PLAN_FINAL_PUSH_2026-12-06.md`](../../docs/audit/fine_tuning/PLAN_FINAL_PUSH_2026-12-06.md).
The driver is `lei.py` (docstring = what each step does). One call = one round; it stops for a human "go" after each
round (and at any STOP rule).

| command (from the repo root) | what |
|---|---|
| `.venv/Scripts/python experiments/20261206-1310_lei/lei.py --round 1` | start round 1 (from R1) |
| the same command again | **resume** after a crash / reboot: finished steps are skipped, finished training fires are kept, the PPO stage continues from its last checkpoint |
| `... --round 2` | round 2 (from M₁; refused unless round 1 passed its gate) |
| `... --after-stop-ok` | continue after a STOP, once the humans decided |

**Where to look:** `status.json` (current step, fires done, ETA), `lei.log` (every event), `state.json` (all numbers),
`r<k>/` (per round: play_summary.json, distill_history.json, analysis.json, console logs), the fine-tune folder
`experiments/<stamp>_lei_r<k>_ppo/` (logs/train.log, eval.jsonl, restarts.json), and the reports
`docs/audit/fine_tuning/LEI_ROUND_<k>.md`, `LEI_GATES.md`, `STOPPED_<time>.md`.

**Gitignored:** `checkpoints/` (training-fire shards `r<k>_play/ep_*.npz`, `r<k>_distilled.zip`).

Re-used unchanged: R1's val lookahead (`experiments/20261206-0016_sweep_R1_lookahead_val_v2/lookahead.py`, imported for
the training fires, run as is for val-v2), `scripts/validate_training.py`, the crash-safe fine-tune
(`scripts/train_commander.py --finetune-resume`, D235/D237/D240).
