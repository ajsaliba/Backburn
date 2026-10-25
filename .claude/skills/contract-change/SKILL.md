---
name: contract-change
description: The only allowed procedure for changing the frozen v1 contract (PROJECT.md §5 env spec, §10 API/episode format, src/contract.py, web/src/contract.ts). Use whenever a change would alter observation channels, status vector, action space, modes, reward terms, cell states, constants, the API or the episode file format.
---

# Changing the contract

The contract is FROZEN (v1 2026-10-13; **v2 2026-10-22**, D72/D74). A PreToolUse hook asks the human before any edit to
`src/contract.py` or `web/src/contract.ts`. Until the sim-v2 freeze (Oct 31 – Nov 1), Phase 4 adds to v2 (no v3). Follow every step:

1. **Is it really a contract change?** Tuning a number in `configs/*.yaml` (speeds, ROS params, value
   weights) is NOT a contract change. Changing shapes, enums, channel order, modes, reward *terms*,
   API routes or episode JSON keys IS.
2. Tell the humans first, in one paragraph: what, why, which side breaks.
3. Edit the Python truth `src/contract.py` and bump `CONTRACT_VERSION` (`+1`; not for additions to v2 before the freeze).
   - **not** the TypeScript mirror `web/src/contract.ts`: the web viewer is frozen and stays at contract v1 (team 2026-10-22);
     `scripts/check_contract_sync.py` checks it against the v1 values
   - **not** the C++ mirror `WfContract.h`: `WildfireCore` is frozen at sim-v1 (decision 2026-10-18, D59) and stays at contract v1.
     The Unreal viewer reads the new episode format instead (SIMV2_BRIEF Phase 7)
4. Update `PROJECT.md` §5/§10 text and add a §16 row:
   `| YYYY-MM-DD | <decision> | <why> | 🟡 proposed |` (becomes ✅ team after review).
5. Run `uv run python scripts/check_contract_sync.py` and `uv run pytest tests/test_contract.py -q`.
6. Regenerate the sample episode so the viewer matches: `uv run python scripts/make_sample_episode.py`.
7. Branch name `contract/vN-<topic>`; PR must be reviewed by the other teammate.

Never silently change the contract to make a test pass.
