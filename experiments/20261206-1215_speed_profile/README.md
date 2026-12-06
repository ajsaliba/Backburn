# Speed profile, final push STEP 1 (2026-12-06)

`speed_profile.py` (run through runpy from the repo root, because `profile.py`, the first copy, shadows Python's own
`profile` module; see NOTE.md). One configuration per process; results in `results.jsonl` (one line each, per-rollout
seconds included). Summary and choice: `docs/audit/fine_tuning/PLAN_FINAL_PUSH_2026-12-06.md` §2.

| learner | n_envs | decisions/s | update s / rollout |
|---|---|---|---|
| CPU | 8 | 14.4 | 67.4 |
| CPU | 10 | 14.4 | 83.0 |
| CPU | 12 | 16.4 | 93.3 |
| CUDA | 10 | 30.2 | 8.5 |

RAM: the script's own low-water mark (GlobalMemoryStatusEx, `ram_available_min_mb`) reads 0–41 MB in every run and is not
trusted; spot checks with Win32_OperatingSystem during the runs: 10 CPU workers ~1.0 GB free (8.6 GB in Python
processes), 12 workers ~0.6 GB free (11.6 GB). Code at commit 2a1bc2f (+ uncommitted D240 changes, not used here).
