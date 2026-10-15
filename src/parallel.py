"""Settings for running many env processes at once (SB3 SubprocVecEnv, multiprocessing.Pool)."""

from __future__ import annotations

import os

WORKER_THREAD_VARS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")


def single_threaded_workers() -> None:
    """Make worker processes start with ONE BLAS/OpenMP thread. Call it before creating the workers.

    Why (measured 2026-10-15, i7-13650HX, 16 GB, Windows): NumPy and SciPy each bundle OpenBLAS, which commits
    ~32 MB of memory per CPU thread at import — 1,269 MiB per process with the 20 hardware threads, 48 MiB with
    one. Ten workers then exhaust the Windows commit limit (RAM + page file) and PPO fails with ArrayMemoryError.
    The env works on small arrays, so it gains nothing from BLAS threads. Worker processes inherit os.environ,
    so setting it here (before they start) is enough. Values the user already set are kept.
    """
    for var in WORKER_THREAD_VARS:
        os.environ.setdefault(var, "1")
