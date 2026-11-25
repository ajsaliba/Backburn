#!/usr/bin/env bash
# Train under SENTRY (D228) on Linux: the same run as train.sh, but the admin PCs see it and can pause / stop it.
#   ./sentry.sh --hub 192.168.1.20 --seed 0             (--hub may be repeated; --watch only reports)
# Needs .fleet-token from the admin PC in this folder (or WILDFIRE_FLEET_TOKEN). Run it inside tmux / screen.
set -euo pipefail
SEED=0; NAME=commander; PC="$(hostname)"; WATCH=0; HUBS=()
while [ $# -gt 0 ]; do case "$1" in
  --hub) HUBS+=(--hub "$2"); shift;; --seed) SEED="$2"; shift;; --name) NAME="$2"; shift;;
  --pc-name) PC="$2"; shift;; --watch) WATCH=1;; *) echo "unknown option $1"; exit 2;;
esac; shift; done
[ ${#HUBS[@]} -gt 0 ] || { echo "give the admin PC: --hub <ip>"; exit 2; }
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$HERE/pyproject.toml" ]; then ROOT="$HERE"; else ROOT="$(cd "$HERE/../.." && pwd)"; fi
cd "$ROOT"; export PYTHONUTF8=1 PATH="$HOME/.local/bin:$PATH"
[ -d .venv ] || { echo "Not installed yet: run ./install.sh first"; exit 1; }
if [ -z "${WILDFIRE_FLEET_TOKEN:-}" ] && [ ! -f .fleet-token ]; then
  echo "No fleet token: copy .fleet-token from the admin PC here"; exit 2
fi
if [ "$WATCH" = 1 ]; then
  exec uv run --no-sync python -m src.fleet.sentry --name "$PC" "${HUBS[@]}" --watch
fi
exec uv run --no-sync python -m src.fleet.sentry --name "$PC" "${HUBS[@]}" -- "$HERE/train.sh" --seed "$SEED" --name "$NAME"
