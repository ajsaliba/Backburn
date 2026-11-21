# Training package (D211, D212)

Scripts that turn this repository into one zip a bare PC can install and train from.

| File | Where it runs | What |
|---|---|---|
| `package.ps1` | main PC | builds `dist/wildfire-training-<release>-<commit>.zip` (+ `.sha256`) |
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
