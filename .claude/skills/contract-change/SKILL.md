---
name: contract-change
description: The only allowed procedure for changing the frozen v1 contract (PROJECT.md §5 env spec, §10 API/episode format, src/contract.py, web/src/contract.ts). Use whenever a change would alter observation channels, status vector, action space, modes, reward terms, cell states, constants, the API or the episode file format.
---

# Changing the contract

The contract is FROZEN (v1, 2026-10-13). A PreToolUse hook asks the human before any edit to
`src/contract.py` or `web/src/contract.ts`. Follow every step:

1. **Is it really a contract change?** Tuning a number in `configs/*.yaml` (speeds, ROS params, value
   weights) is NOT a contract change. Changing shapes, enums, channel order, modes, reward *terms*,
   API routes or episode JSON keys IS.
2. Tell the humans first, in one paragraph: what, why, which side breaks.
3. Edit **both** mirrors in the same branch:
   - `src/contract.py` (Python truth) and `web/src/contract.ts` (TypeScript mirror)
   - bump `CONTRACT_VERSION` in both (`+1`)
   - **and** the C++ mirror `unreal/WildfireSim/Plugins/WildfireCore/Source/WildfireCore/Private/Core/WfContract.h` (Unreal simulator; `tests/test_ue_core.py::test_cpp_contract_mirror_matches_python`
     fails until it matches), plus any obs/action/episode code in `WfEnv.cpp` / `WfProtocol.cpp`
4. Update `PROJECT.md` §5/§10 text and add a §16 row:
   `| YYYY-MM-DD | <decision> | <why> | 🟡 proposed |` (becomes ✅ team after review).
5. Run `uv run python scripts/check_contract_sync.py` and `uv run pytest tests/test_contract.py -q`.
6. Regenerate the sample episode so the viewer matches: `uv run python scripts/make_sample_episode.py`.
7. Branch name `contract/vN-<topic>`; PR must be reviewed by the other teammate.

Never silently change the contract to make a test pass.
