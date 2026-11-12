# PACT — technical reference

`src/contract.py` · `web/src/contract.ts` (frozen at v1) · `scripts/check_contract_sync.py` · owner **both** ·
`CONTRACT_VERSION = 2` (v1 frozen 2026-10-13, v2 2026-10-22, amended by D100/D102) · change only via `/contract-change`
· checked against `perf/system-design-pass` on 2026-11-11. Spec: `PROJECT.md` §5 and §10.2.

## Responsibilities
**Does:** define enums (`CellState`, `UnitType`, `UnitStatus`, modes per type), observation channel order, pooling
rule, sector grid, fleet slots, `ACTION_NVEC`, vec layout, episode-file key lists, event types, `CONTRACT_VERSION`.
**Does not:** hold tunable numbers (ALMANAC), or behaviour.

## Code map
| Item | Value |
|---|---|
| Physics window | W × W cells of 30 m, W = `scenario.window.cells` (128 or 192, multiple of 16) |
| Agent grid | `float32[14, W/2, W/2]`, 2 × 2 pooled; max-pooled: burning, wet, threat, unit positions; mean: the rest |
| Channels | 0 burning · 1 burned · 2 wet · 3 firebreak · 4 non-fuel · 5 spread potential · 6 elevation · 7 slope · 8 value · 9 threat · 10 heli · 11 crew · 12 drone · 13 seen |
| Vec | `float32[208]` = 13 global fields + one 15-float block per slot × 13 (statuses extended by D120) |
| Slots | `FLEET_LAYOUT`: heli ×3 · engine ×4 · hand crew ×3 · drone ×3 = 13 |
| Action | `MultiDiscrete(ACTION_NVEC)`: per slot (sector 0–63, mode); 26 dims, 875 logits |
| Modes | heli DROP/REFILL/HOLD · engine LINE/ATTACK/REFILL/RETREAT · hand crew LINE/RETREAT/HOLD · drone SCAN/HOLD/RETURN |
| Episode | `EPISODE_FORMAT_VERSION = 2`, key lists `EPISODE_*`, `EVENT_TYPES`, ending reasons |

## Interfaces
Imported (read-only) by ARENA (`observation.py`, `wildfire_env.py`, `fleet.py`), VANGUARD (enums), CHRONICLE (keys),
DOCTRINE (channels, slots), COMMANDER/RELAY (`compact_obs.py` channel lists), BEACON, scripts. Mirrored in
TypeScript by `web/src/contract.ts` (v1 values; `check_contract_sync.py` compares).

## Diagrams
```mermaid
classDiagram
  class Observation {
    grid: float32[14, W/2, W/2]
    vec: float32[208]
  }
  class Action {
    per slot: sector 0..63
    per slot: mode 0..n_modes-1
  }
  class Mask {
    bool[875]
  }
  class EpisodeFile {
    format_version: 2
    contract_version: 2
    header
    frames[]
    ending
  }
  Observation <.. ARENA : builds
  Action ..> ARENA : consumes
  Mask <.. ARENA : action_masks()
  EpisodeFile <.. CHRONICLE : writes
```
The four data shapes every component agrees on.

```mermaid
flowchart LR
  P["src/contract.py v2"] -->|"check_contract_sync.py<br/>(hook + CI + test)"| T["web/src/contract.ts v1 (frozen)"]
  P --> GUARD["contract-guardian agent<br/>+ ci_pr_checks.py rule 2"]
  CHG["/contract-change"] --> P
  CHG --> ROW["PROJECT.md §16 row + version bump"]
```
How a contract change is guarded: a hook asks before editing, CI refuses a contract change without a `PROJECT.md` change.

## Data and state
Constants only.

## Performance
None (import time).

## Configuration
None by design; numbers belong in ALMANAC.

## Tests
`tests/test_contract.py`, `scripts/check_contract_sync.py` (PostToolUse hook and CI).

## Change recipe
`src/policies.py` (D164) is the second shared interface: the policy signature, `@register`, `get_policy(spec)`,
`policy_names()`. It imports nothing from the project; baselines and model loaders are named as text (`PROVIDERS`,
`LOADERS`) and imported on first use. A new loader = one line in `LOADERS`.
`/contract-change` skill: §16 row, `CONTRACT_VERSION + 1`, mirror (or document why the viewer stays frozen),
regenerate sample episodes, `contract-guardian` agent before the PR.

## Known limits and next steps
The viewer mirror is frozen at v1; PANORAMA reads episode format v2 directly (D108/D122).
