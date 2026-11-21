#!/usr/bin/env bash
# Pack one run for copying back (D211):  ./collect.sh [<run folder name>] [--with-checkpoints]
set -euo pipefail
RUN=""; CKPT=0
for a in "$@"; do case "$a" in --with-checkpoints) CKPT=1;; *) RUN="$a";; esac; done
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ -f "$HERE/pyproject.toml" ]; then ROOT="$HERE"; else ROOT="$(cd "$HERE/../.." && pwd)"; fi
cd "$ROOT"
[ -n "$RUN" ] || RUN=$(ls -td experiments/*/ | grep -Ev '_(smoke|calibrate)/$' | head -1 | xargs basename)
cp -f BUILD_INFO.json "experiments/$RUN/package_build_info.json" 2>/dev/null || true
cp -f logs/install_report.txt "experiments/$RUN/install_report.txt" 2>/dev/null || true
printf '{"computer": "%s", "cpus": %s, "gpu": "%s"}\n' "$(hostname)" "$(nproc)" \
  "$(nvidia-smi --query-gpu=name,driver_version --format=csv,noheader 2>/dev/null | head -1)" > "experiments/$RUN/machine.json"
mkdir -p results; EXCL=(); [ $CKPT = 1 ] || EXCL=(--exclude="$RUN/checkpoints")
tar -czf "results/$RUN.tar.gz" "${EXCL[@]}" -C experiments "$RUN"
echo "Results: results/$RUN.tar.gz  (unpack into experiments/ on the main PC)"
