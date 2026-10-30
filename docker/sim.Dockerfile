# Python simulator image (D113): fire physics, maps, unit scripts, Gymnasium env, baselines, evaluation scripts.
# Core dependencies + the optional Numba speed-up (--extra speed); NO PyTorch (the rl extra is a multi-GB CUDA
# download, training runs on the laptops) and NO rasterio (gis extra, only needed to rebuild tiles).
#
#   docker build -f docker/sim.Dockerfile -t wildfire-sim .
#   docker run --rm wildfire-sim                                   # record + check one demo episode
#   docker run --rm wildfire-sim python scripts/benchmark.py --workers 2 --scenarios 4
#
# Two stages: "build" has uv and installs the locked packages into /opt/venv; "runtime" only gets that folder,
# so the final image carries no package manager and no download cache.

ARG PYTHON_VERSION=3.11

FROM python:${PYTHON_VERSION}-slim-bookworm AS build
# uv pinned to the version the team uses locally (`uv --version`), copied from its official image.
COPY --from=ghcr.io/astral-sh/uv:0.12.1 /uv /usr/local/bin/uv
# Use the image's Python (never download one), put the env outside /app, compile .pyc once at build time.
ENV UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /app
# Only the lock files first: this layer (the slow one) is reused until pyproject.toml / uv.lock change.
# --locked fails if uv.lock is out of date, exactly like CI.
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --extra speed

FROM python:${PYTHON_VERSION}-slim-bookworm AS runtime
# PYTHONUTF8 / MPLBACKEND as in CI; Numba and matplotlib write their caches to /tmp (the code folder is read-only
# for the app user). WILDFIRE_NUMBA=0 at `docker run -e` switches to the NumPy path (identical results).
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib \
    NUMBA_CACHE_DIR=/tmp/numba
# A fixed numeric user, so Kubernetes can check runAsNonRoot (deploy/k8s).
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin wildfire
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
# The simulator: code, configs, the 65 tiles + road caches (D107), the scripts, and the viewer data folder that
# scripts/make_sample_episode.py writes episodes into (web/public/data). Episodes are written as the app user.
COPY configs ./configs
COPY data ./data
COPY src ./src
COPY scripts ./scripts
COPY --chown=10001:10001 web/public/data ./web/public/data
USER 10001
# Default: the integration workflow's check (a training tile, never test) — records one episode with the
# nearest-flames baseline, then checks the file against the episode format (PROJECT.md §10.2).
# check_episode.py without --run-id checks the last run in the index = the one just recorded. (Its id names the
# window, e.g. chouf_01_r16c105k1_nearest_s3, not just the tile, so a hand-written id would not match.)
CMD ["sh", "-c", "python scripts/make_sample_episode.py --policy nearest --seed 3 --tile chouf_01 && python scripts/check_episode.py"]
