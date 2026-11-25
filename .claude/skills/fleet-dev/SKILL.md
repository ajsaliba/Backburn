---
name: fleet-dev
description: Change the FLEETWATCH code (D228) — SIGNAL protocol (src/fleet/signal.py), SENTRY agent (src/fleet/sentry/), WATCHTOWER hub (src/fleet/watchtower/), LOOKOUT page (fleet-ui/), configs/fleet.yaml, the launchers (deploy/training/sentry.*, deploy/fleet/) and .github/workflows/fleet.yml. Use when adding a command, a status field, a page feature, changing the handshake, or when the Fleet workflow is red.
---

# Developing FLEETWATCH (D228)

Load `/architecture-guard` first: SIGNAL, SENTRY, WATCHTOWER and LOOKOUT are components in
`docs/system/components.yaml`; their public names are locked. Explanation: `docs/how-fleet-works.md`; component docs:
`docs/system/components/{signal,sentry,watchtower,lookout}/`.

## Who may import whom
| Component | May import | Never |
|---|---|---|
| SIGNAL `src/fleet/signal.py` | standard library | anything of the project |
| SENTRY `src/fleet/sentry/` | SIGNAL, ALMANAC (`read_config_file`, `ROOT`) | COMMANDER (it READS the run's `logs/train.jsonl` instead), WATCHTOWER |
| WATCHTOWER `src/fleet/watchtower/` | SIGNAL, ALMANAC | SENTRY |
| LOOKOUT `fleet-ui/` | the hub's HTTP API only | anything else |
Standard library only on the Python side: a training PC installs nothing new (no psutil, no websockets).

## Recipes
- **New command** (e.g. `checkpoint`): add it to `signal.COMMANDS` (interface change: `/architecture-change`) →
  handle it in `Sentry.handle` (private helper) → add it to `sentry.allowed_commands` in `configs/fleet.yaml` →
  button in `fleet-ui/src/components/PcDetail.tsx` + `available()` rule in `fleet-ui/src/lib/fleet.ts` + test → `docs/how-fleet-works.md` + `/fleet-ops` table.
  Never add a command that runs arbitrary shell text: commands are a fixed list on purpose.
- **New status field**: fill it in `Sentry.status()` (SENTRY) → type in `fleet-ui/src/lib/types.ts` → show it in
  `PcCard.tsx`. Old SENTRYs won't send it: make the page treat it as optional.
- **New thing read from the run**: fold the record in `sentry/_progress.py::_RunWatcher._apply` (field names come from
  COMMANDER's `src/agents/_runlog.py` records) + a case in `tests/test_fleet_sentry.py::test_run_watcher_*`.
- **Protocol change**: bump `PROTOCOL_VERSION` (both sides refuse a different version, so every PC must update);
  add the case to `tests/test_fleet_signal.py`.
- **A number**: `configs/fleet.yaml` (+ `PROJECT.md` §16 row if it changes behaviour).

## Check before a PR
```
uv run pytest tests/test_fleet_signal.py tests/test_fleet_sentry.py tests/test_fleet_watchtower.py -q
uv run python scripts/check_architecture.py --component sentry   # and signal, watchtower, lookout
cd fleet-ui && npm run typecheck && npm test && npm run build
uv run python scripts/fleet_demo.py     # then look at http://127.0.0.1:8791 and click every button
```
CI: `.github/workflows/fleet.yml` (Python on Ubuntu AND Windows, LOOKOUT, end-to-end smoke with the demo).
Pause / stop code differs per OS (`sentry/_process.py`): a change there must pass on both runners.
