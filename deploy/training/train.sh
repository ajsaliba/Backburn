#!/usr/bin/env bash
# One full training run (D211) on a PC set up by install.sh:  ./train.sh --seed 0 [--name commander]
# Keeps the machine awake (systemd-inhibit when present), logs to logs/, packs results/<run>.tar.gz at the end.
# Run it inside `tmux` or `screen` over SSH, so closing the terminal does not stop a 72-hour run.
set -euo pipefail
SEED=0; NAME=commander
while [ $# -gt 0 ]; do case "$1" in --seed) SEED="$2"; shift;; --name) NAME="$2"; shift;; *) echo "unknown option $1"; exit 2;; esac; shift; done
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$HERE/pyproject.toml" ]; then ROOT="$HERE"; else ROOT="$(cd "$HERE/../.." && pwd)"; fi
cd "$ROOT"; export PYTHONUTF8=1 MPLBACKEND=Agg PATH="$HOME/.local/bin:$PATH"
[ -d .venv ] || { echo "Not installed yet: run ./install.sh first"; exit 1; }
mkdir -p logs; LOG="logs/train_seed${SEED}_$(date +%Y%m%d-%H%M).log"; START=$(date +%s)
echo "Training seed $SEED; log $LOG; curves: uv run --no-sync tensorboard --logdir experiments"
CMD=(uv run --no-sync python scripts/train_commander.py --seed "$SEED" --name "$NAME")
if command -v systemd-inhibit >/dev/null; then CMD=(systemd-inhibit --what=sleep:idle --why="wildfire training" "${CMD[@]}"); fi
"${CMD[@]}" 2>&1 | tee "$LOG"
RUN=$(ls -td experiments/*_"$NAME" | head -1); cp "$LOG" "$RUN/train.log"
echo "Finished after $(( ($(date +%s) - START) / 3600 )) h: $RUN"
"$HERE/collect.sh" "$(basename "$RUN")"
