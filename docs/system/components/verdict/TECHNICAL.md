# VERDICT — technical reference

`src/eval/{run_set,realism}.py` · `scripts/acceptance.py` · `scripts/realism_audit.py` · `configs/test_set.yaml` ·
`configs/val_set.yaml` (🔒 tag `test-set-v1`) · owner **B** · rule 2 · checked against `feat/viewer-v1-v6b` on
2026-11-17. Deep dive: [`docs/how-eval-works.md`](../../../how-eval-works.md).

## Responsibilities
**Does:** policies × frozen set → per-episode CSV, mean ± 95 % bootstrap CI, paired differences, per-tile summary,
plot; `--final` gate for the test set; `--config KEY=VALUE` sensitivity runs; realism probes; the acceptance table.
**Does not:** edit the frozen sets (hook + CI block it); train; open parameter files itself (the contained rule comes
through ALMANAC `read_config_file`, D162). It owns the frozen sets and their generator (they stay in `configs/`, the
path the guard hook and CI rule check).

## Code map
| File | Role |
|---|---|
| `src/eval/run_set.py` | `evaluate(set, policies, overrides, extra_policies, label)`, CLI `python -m src.eval.run_set` |
| `src/eval/realism.py` | A1 direction lean, A2 unburned islands, A3 difficulty profile |
| `scripts/realism_audit.py` | CLI for the realism probes; `run_direction_case(case_id)` plays one synthetic direction case through the real env + recorder and is reused by `scripts/viewer_truth_reference.py` to replay the committed synthetic episodes for the viewer truth check (D193) |
| `scripts/acceptance.py` | PASS/FAIL table (physics, difficulty, speed, pipeline) → `experiments/<stamp>_acceptance_W<W>/` |
| `scripts/make_scenario_set.py` | wrote the frozen sets (never re-run on a frozen file) |
| `configs/val_set.yaml` · `test_set.yaml` | 60 + 60 explicit scenarios (tile, ignition, wind, moisture, hour, fleet, sim_seed) |

## Interfaces
| Interface | Contract |
|---|---|
| `evaluate(...) -> (summary, rows, run_dir)` | every policy sees the same specs and simulator seeds |
| Policy | DOCTRINE signature; COMMANDER via `extra_policies={"name": fn}` |
| Output | `experiments/<stamp>_eval_<set>/` with config, seed, commit, sim version, CSV, summary JSON, plot |

## Diagrams
```mermaid
flowchart LR
  SET["val_set.yaml / test_set.yaml (🔒)"] --> GATE{"test set?"}
  GATE -->|"no --final"| REFUSE["refused"]
  GATE -->|"val, or --final"| LOOP["for each policy × scenario:<br/>ARENA.reset(spec) → episode"]
  LOOP --> CSV["per-episode CSV"]
  CSV --> BOOT["bootstrap 95 % CI (2,000 resamples, seeded)"]
  CSV --> PAIR["paired differences"]
  BOOT --> OUT["summary + plot → experiments/&lt;run&gt;/"]
  PAIR --> OUT
```
The test set is reachable only with `--final`; CI also checks the files are unchanged since the tag.

```mermaid
sequenceDiagram
  participant U as user / script
  participant RS as run_set.evaluate
  participant LB as LOGBOOK
  participant A as ARENA (split=val)
  U->>RS: set=val, policies=[do_nothing, nearest, line_ahead, ppo]
  RS->>LB: new_run_dir(config, seed, commit)
  loop policy × 60 scenarios
    RS->>A: reset(options={"spec": s}) then steps
    A-->>RS: final info
  end
  RS->>LB: CSV, summary.json, plot
```
Evaluation runs in worker pools (`src/parallel.py` thread settings) for speed.

## Data and state
Stateless; results on disk.

## Performance
Bound by ARENA: 60 scenarios × policies × ~30–70 decisions. Benefits directly from D158 (6–9 % per decision on mixed
episodes, more on route-heavy ones).

## Configuration
The frozen sets; overrides via `--config`.

## Tests
`tests/test_eval.py`, `tests/test_realism.py`, `tests/test_scenario_sets.py`, `tests/test_hooks.py` (frozen-set guard),
`tests/test_ci_pr_checks.py`.

## Change recipe
Policies come from `get_policy(spec)` (D164): a registered baseline name or `<loader>:<path>` (a trained model, once COMMANDER adds its loader); never import a concrete
policy or a unit class here (`fights_fire` replaces the drone test). Never edit the frozen sets. New metric → `run_set.py` + `docs/how-eval-works.md` + report table; results only with
baselines next to them.

## Known limits and next steps
60 scenarios per set; add the optimisation baseline and the abstract-MDP baselines (`PROJECT.md` §7).
