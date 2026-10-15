"""Worker processes start single-threaded (src/parallel.py) — or 10 SubprocVecEnv workers exhaust RAM on Windows."""

from src.parallel import WORKER_THREAD_VARS, single_threaded_workers


def test_workers_get_one_blas_thread_but_user_settings_win(monkeypatch):
    for var in WORKER_THREAD_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OMP_NUM_THREADS", "4")  # the user chose this: keep it
    single_threaded_workers()
    import os

    assert os.environ["OPENBLAS_NUM_THREADS"] == "1" and os.environ["MKL_NUM_THREADS"] == "1"
    assert os.environ["OMP_NUM_THREADS"] == "4"
