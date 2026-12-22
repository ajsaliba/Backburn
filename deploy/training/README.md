# Training package (D211, D212)

Scripts that turn this repository into one zip a bare PC can install and train from.

| File | Where it runs | What |
|---|---|---|
| `package.ps1` | main PC | builds `dist/backburn-training-<release>-<commit>.zip` (+ `.sha256`) |
| `build_docs.py` | main PC | Markdown → PDF of the run documents in `docs/training-run/` |
| `install.cmd` / `install.ps1` · `install.sh` | training PC | uv, Python 3.11, locked packages, GPU check, tests, smoke run, speed calibration |
| `train.cmd` / `train.ps1` · `train.sh` | training PC | one 72-hour run (`-Seed N`), keep-awake, log, results zip |
| `collect.cmd` / `collect.ps1` · `collect.sh` | training PC | packs a run folder into `results/` |
| `tensorboard.cmd` | training PC | live curves at http://localhost:6006 |

The guides (Markdown and PDF, also inside the zip):
- [docs/training-run/SETUP_TRAINING_PC.md](../../docs/training-run/SETUP_TRAINING_PC.md): install and run one PC
- [docs/training-run/TRAINING_RUN_PLAN.md](../../docs/training-run/TRAINING_RUN_PLAN.md): the two-PC plan, timeline, checks

Rebuild the PDFs after editing the Markdown:
`uv run --no-project --with markdown==3.7 python deploy/training/build_docs.py`

## Watched from the admin PCs (FLEETWATCH, D228)

| File | Where it runs | What |
|---|---|---|
| `sentry.cmd` / `sentry.ps1` · `sentry.sh` | training PC | the same run as `train.cmd`, under SENTRY: `sentry.cmd -Hub <admin IP> -Seed 0` (several admin PCs: `-Hub ip1,ip2`; `-Watch` only reports a run started with train.cmd). Needs `.fleet-token` from the admin PC in the package folder |
| `../fleet/watchtower.cmd` | admin PC (repo) | the hub + LOOKOUT at http://127.0.0.1:8791; `--new-token` once |

The admins can then pause, resume, stop and read the log of each run. A pause pauses the 72-hour budget too (D229: SENTRY writes `pause_ledger.json` into the run folder and the
training leaves the paused time out), and a stop cannot be resumed. Explained in [docs/how-fleet-works.md](../../docs/how-fleet-works.md); skill `/fleet-ops`.
