# ALMANAC — technical reference

`configs/` · `src/config.py` · owner **both** · rule: CLAUDE.md hard rule 4 (no magic numbers) and rule 7 (§16 row
per change) · D162 (one responsibility per component) · checked against `perf/system-design-pass` on 2026-11-11. Every flagged number: [`docs/knowledge/assumptions.md`](../../../knowledge/assumptions.md).

## Responsibilities
**Does:** hold every hand-written parameter file; be the ONLY code that opens `configs/*.yaml` (`load_config`,
`read_config_file`, D162); deep-merge overrides; compute `config_hash`; carry `sim_version`.
**Does not:** hold contract shapes (that is PACT), validate physical plausibility (`physics-reviewer` agent does), or
own generated catalogues: `test_set.yaml` / `val_set.yaml` belong to VERDICT and `tile_bank.yaml` to ATLAS (D162: the
writer owns the file; ALMANAC still loads `tile_bank.yaml` as a section).

## Code map
| File | Role |
|---|---|
| `configs/fire.yaml` | Rothermel fuel models, moisture classes, spread (neighbours, caps, noise), spotting, wet, crown proxy, fireline |
| `configs/units.yaml` | helicopter, engine/crew, hand crew, drone parameters; routing + walking speed factors; roads; fleet |
| `configs/scenario.yaml` | window cells, wind + walk, moisture, start hours, alarm, variation, threat pool, real geography, fleet sampler |
| `configs/reward.yaml` | V_norm, C_crew, c_fly, B_out, C_escape, `count_burning_at_truncation` |
| `configs/tiles.yaml` | tile list + split, land-cover value weights |
| `configs/sim.yaml` | `sim_version` |
| `configs/baselines.yaml` | `line_ahead` parameters (DOCTRINE) and the contained rule (VERDICT), read through `read_config_file` |
| `src/config.py` | `load_config` (sections fire, units, scenario, reward, tiles, tile_bank, sim), `read_config_file(name)`, `deep_merge`, `config_hash` |

## Interfaces
| Function | Contract | Called by |
|---|---|---|
| `load_config(overrides: dict \| None) -> dict` | plain nested dict, `cfg["units"]["crew"]["tank_L"]` | ARENA `__init__`, scripts, VERDICT |
| `read_config_file(name) -> dict` | one parameter file outside the simulator config (`baselines`) | DOCTRINE `line_ahead_config`, VERDICT `contained_rule` |
| `config_hash(cfg) -> str` | sha256 of the physics sections, 12 hex chars | CHRONICLE header, LOGBOOK |
| `KEY=VALUE` overrides | dotted paths, parsed by VERDICT/`run_set.py --config` | sensitivity runs |
| `units.fleet_override` | fleet label through the config so worker processes inherit it | evaluation workers, `--fleet` |

## Diagrams
```mermaid
flowchart LR
  Y["configs/*.yaml"] --> L["load_config()"]
  O["overrides dict<br/>(CLI, tests, workers)"] --> M["deep_merge"]
  L --> M --> CFG["cfg (plain dict)"]
  CFG --> H["config_hash()"]
  CFG --> ARENA
  H --> HDR["episode header + experiments/&lt;run&gt;/config.yaml"]
```
The same overrides dict travels to every worker process (evaluation pool today, training workers later), so all
processes build identical configs.

```mermaid
sequenceDiagram
  participant S as script (run_set / acceptance)
  participant R as worker process
  participant W as worker process
  participant A as ALMANAC
  S->>A: load_config(overrides) → cfg, hash
  S->>R: overrides
  R->>W: spawn(_init) with overrides (pickled)
  W->>A: load_config(overrides)
  A-->>W: same cfg → same hash
```
Workers never receive a config object, only the small overrides dict; each rebuilds the config from disk.

## Data and state
Stateless: every `load_config` re-reads the YAML. ARENA keeps its `cfg` for its lifetime.

## Performance
Negligible (milliseconds, once per env construction).

## Configuration
This component *is* the configuration. Non-physics switches live in environment variables instead:
`WILDFIRE_NUMBA=0` (AFTERBURNER off), `WILDFIRE_ROUTE_CACHE=0` (WAYFINDER memo off, D158), BLAS thread vars (AFTERBURNER's `single_threaded_workers`).

## Tests
No dedicated test file: every test that builds an env exercises `load_config`; `tests/test_scenario_sets.py` checks the frozen sets; `tests/test_ci_pr_checks.py` checks the CI rule that a `configs/*.yaml` change needs a §16 row.

## Change recipe
Changed number → `assumptions.md` row (🔴/🟡 + source) · `PROJECT.md` §16 row · `sim_version + 1` if physics changes ·
re-run baselines · regenerate viewer episodes (`scripts/make_sample_episode.py`).

## Known limits and next steps
Plain dicts have no schema: a typo in an override key silently adds a key. A schema check is a possible later addition.
