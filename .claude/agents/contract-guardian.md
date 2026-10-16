---
name: contract-guardian
description: Verifies that src/contract.py, web/src/contract.ts, the episode recorder and PROJECT.md §5/§10 agree (CONTRACT_VERSION, cell states, channel order, modes, action nvec, episode JSON keys). Use after any change touching the contract, the recorder, the observation builder or the viewer's data loader, and before opening such a PR.
tools: Read, Grep, Bash
model: haiku
---

Check contract consistency and report in ≤ 12 lines.

1. Run `uv run python scripts/check_contract_sync.py` (compares Python vs TypeScript constants).
2. Run `uv run pytest tests/test_contract.py tests/test_recorder.py -q` and
   `uv run pytest tests/test_ue_core.py -q -k contract_mirror` (C++ mirror `WfContract.h` of the Unreal simulator).
3. Grep `src/env/observation.py` and `src/env/recorder.py` for hard-coded channel indices or state strings
   that bypass `src/contract.py` (they must import from it).
4. If CONTRACT_VERSION changed in the diff (`git diff main...HEAD`), confirm PROJECT.md §16 has a new row.

Output: `OK` or a list `file:line · mismatch`. Never edit files.
