#!/usr/bin/env bash
# Set up a fresh Linux PC (x86-64, NVIDIA driver >= 580) for training (D211). Same steps as install.ps1:
#   ./install.sh                    tools, packages, GPU check, verification, speed calibration (0.5 h)
#   ./install.sh --skip-calibration | --allow-cpu | --calibration-hours 1
set -euo pipefail
UV_VERSION=0.12.1; MIN_DRIVER=580; SKIP_CAL=0; ALLOW_CPU=0; CAL_HOURS=0.5
while [ $# -gt 0 ]; do case "$1" in
  --skip-calibration) SKIP_CAL=1;; --allow-cpu) ALLOW_CPU=1;; --calibration-hours) CAL_HOURS="$2"; shift;;
  *) echo "unknown option $1"; exit 2;; esac; shift; done
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$HERE/pyproject.toml" ]; then ROOT="$HERE"; else ROOT="$(cd "$HERE/../.." && pwd)"; fi
cd "$ROOT"; mkdir -p logs; REPORT="$ROOT/logs/install_report.txt"; echo "install $(date -Is) in $ROOT" > "$REPORT"
step() { echo; echo "==> $*" | tee -a "$REPORT"; }
note() { echo "    $*" | tee -a "$REPORT"; }
fail() { echo "    STOPPED: $*" | tee -a "$REPORT"; exit 1; }
export PYTHONUTF8=1 MPLBACKEND=Agg PATH="$HOME/.local/bin:$PATH"

step "1. Machine"
THREADS=$(nproc); RAM=$(awk '/MemTotal/ {printf "%.1f", $2/1048576}' /proc/meminfo); FREE=$(df -BG --output=avail . | tail -1 | tr -dc 0-9)
note "$THREADS logical CPUs, $RAM GB RAM, $FREE GB free"
[ "$FREE" -ge 25 ] || fail "need >= 25 GB free disk"
awk "BEGIN {exit !($RAM < 16)}" && note "WARNING: < 16 GB RAM: lower env.n_envs in configs/training.yaml (e.g. 6)"

step "2. NVIDIA driver"
GPU_OK=0
if command -v nvidia-smi >/dev/null; then
  LINE=$(nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader | head -1); note "GPU: $LINE"
  DRV=$(echo "$LINE" | cut -d, -f2 | tr -d ' ' | cut -d. -f1)
  if [ "$DRV" -ge "$MIN_DRIVER" ]; then GPU_OK=1; else note "WARNING: driver $DRV < $MIN_DRIVER (CUDA 13.0): update it"; fi
else note "WARNING: no NVIDIA driver (nvidia-smi missing)"; fi
[ $GPU_OK = 1 ] || [ $ALLOW_CPU = 1 ] || fail "fix the GPU driver first, or ./install.sh --allow-cpu"

step "3. uv $UV_VERSION"
if ! uv --version 2>/dev/null | grep -q "$UV_VERSION"; then curl -LsSf "https://astral.sh/uv/$UV_VERSION/install.sh" | sh; fi
uv --version | tee -a "$REPORT"

step "4. Python 3.11 + locked packages (~3 GB the first time)"
uv python install 3.11 2>&1 | tee -a "$REPORT"
uv sync --locked --extra rl --extra speed 2>&1 | tee -a "$REPORT"

step "5. PyTorch and the GPU"
PROBE=$(uv run --no-sync python -W ignore -c "import torch; print(torch.__version__, torch.cuda.is_available())"); note "torch: $PROBE"
echo "$PROBE" | grep -q " True" || [ $ALLOW_CPU = 1 ] || fail "PyTorch does not see the GPU (or use --allow-cpu)"

step "6. Verification (tests + smoke training)"
uv run --no-sync pytest -p no:cacheprovider tests/test_agents.py tests/test_accel.py tests/test_env.py tests/test_maps.py tests/test_fire_sanity.py 2>&1 | tee -a "$REPORT"
uv run --no-sync python scripts/train_commander.py --smoke --name install_check 2>&1 | tail -3 | tee -a "$REPORT"

if [ $SKIP_CAL = 1 ]; then note "calibration skipped: budget.decisions_per_s unchanged"; else
  step "7. Speed calibration ($CAL_HOURS h real training)"
  CFG=configs/training.yaml; cp "$CFG" "$CFG.bak"; trap 'mv -f "$CFG.bak" "$CFG"' EXIT
  sed -i -E "s/^(\s*hours:\s*)\S+/\1$CAL_HOURS/" "$CFG"
  uv run --no-sync python scripts/train_commander.py --seed 0 --name calibrate 2>&1 | tail -3 | tee -a "$REPORT"
  mv -f "$CFG.bak" "$CFG"; trap - EXIT
  RUN=$(ls -td experiments/*_calibrate | head -1)
  read -r SPEED LEARNED < <(uv run --no-sync python -c "import json,sys; c=json.load(open('$RUN/training_check.json')); print(int(c['decisions_per_s_incl_learning']), c['learned_decisions'])")
  note "measured $SPEED decisions/s including learning ($LEARNED decisions)"
  if [ "$LEARNED" -ge 10000 ]; then sed -i -E "s/^(\s*decisions_per_s:\s*)\S+/\1$SPEED/" "$CFG"; note "configs/training.yaml: budget.decisions_per_s = $SPEED"
  else note "WARNING: too few decisions to trust; unchanged (./install.sh --calibration-hours 1)"; fi
fi
step "Done"; note "start training: ./train.sh --seed 0   (one different seed per PC)"
