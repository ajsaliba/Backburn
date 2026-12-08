# Sourced by the hooks: picks a working Python without syncing or installing anything.
# Order: $WILDFIRE_PYTHON, the uv virtualenv (.venv), then the first interpreter on PATH that actually runs (on
# Windows `python3` can be a Microsoft Store stub that only prints an install hint, so each candidate is tried).
root=$(git rev-parse --show-toplevel)
PY=""
for candidate in "${WILDFIRE_PYTHON:-}" "$root/.venv/Scripts/python.exe" "$root/.venv/bin/python" python3 python py; do
  [ -n "$candidate" ] || continue
  if "$candidate" -c "import sys; sys.exit(sys.version_info < (3, 11))" >/dev/null 2>&1; then
    PY="$candidate"
    break
  fi
done
if [ -z "$PY" ]; then
  echo "git hook: no Python 3.11+ found (run 'uv sync', or set WILDFIRE_PYTHON)." >&2
  exit 1
fi
export PYTHONUTF8=1
