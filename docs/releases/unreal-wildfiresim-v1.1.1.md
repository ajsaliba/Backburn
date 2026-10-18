# Unreal WildfireSim v1.1.1: frozen at sim-v1, visualization only (D59) · current version

**Tag:** `unreal-wildfiresim-v1.1.1` · **Date:** 2026-10-18 · **Commit:** `e8eb03c` (PR #10) · **Track:** Unreal port

**This is the current version of the Unreal port.** No C++ code changed. What changed is its role and its tests.

## Changes since v1.1.0
- **Team decision D59: Python is the only simulator.** `WildfireCore` stays **frozen at sim-v1**: Python physics changes
  (16 directions, wind walk, …) are **not** ported to C++. From now on, Unreal is for demo and visualization only. The
  plan (SIMV2_BRIEF Phase 7) is to:
  - replay Python episode files;
  - for the live demo, draw frames that Python streams over the TCP bridge.
- `tests/test_ue_core.py` (13 parity tests) is **skipped**, with the reason given.
- CI now only checks that the C++ core compiles (`ci.yml`).
- The `/parity-port` skill is marked legacy. `unreal/README.md` and `docs/how-unreal-works.md` describe the new role.

## Use
```
uv run python scripts/run_unreal.py game --windowed   # Demo mode
uv run python scripts/run_unreal.py game --bridge     # wait for Python on 127.0.0.1:7777
uv run python scripts/watch_in_unreal.py --episodes 3
```

**Compare:** [`unreal-wildfiresim-v1.1.0...unreal-wildfiresim-v1.1.1`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/unreal-wildfiresim-v1.1.0...unreal-wildfiresim-v1.1.1)
