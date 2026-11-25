#!/usr/bin/env bash
# WATCHTOWER on a Linux/macOS admin PC (D228): ./deploy/fleet/watchtower.sh [--new-token | --name admin-2 ...]
# Let the training PCs in on TCP 8790 (e.g. `sudo ufw allow 8790/tcp`). LOOKOUT: http://127.0.0.1:8791
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONUTF8=1
if [ ! -f fleet-ui/dist/index.html ] && command -v npm >/dev/null; then
  (cd fleet-ui && npm ci --no-fund --no-audit && npm run build)
fi
exec uv run --no-sync python -m src.fleet.watchtower "$@"
