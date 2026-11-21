# LOGBOOK — technical reference

`src/experiments.py` · `experiments/` · owner **both** · rule 3 · skill `/experiment-run` · checked against
`perf/system-design-pass` on 2026-11-11.

## Responsibilities
**Does:** `new_run_dir(name, cfg, seed)` → `experiments/<YYYYMMDD-HHMM>_<name>/` with `config.yaml`, `seed.txt`,
`commit.txt`, `sim.txt` (sim_version + config hash). `commit.txt` = `git rev-parse HEAD` (+ `+dirty`); in a training
package (no `.git`, or no git installed, D211) it is `<commit>[+dirty]+pkg<12 hex>` from `BUILD_INFO.json` (the packaged
commit and the SHA-256 of the shipped file manifest), `unknown` if neither exists (`tests/test_experiments.py`).
**Does not:** store checkpoints or TensorBoard logs in git (`checkpoints/`, `tb/` are gitignored).

## Code map
| Item | Role |
|---|---|
| `src/experiments.py` | `new_run_dir` |
| `experiments/<run>/` | run folders (light files committed when they back a reported result) |
| `scripts/ci_pr_checks.py` rule 3 | a new or changed run folder must have config, seed and commit |

## Interfaces
`new_run_dir(name: str, cfg: dict, seed: int) -> Path`; callers: `run_set.evaluate`, `acceptance.py`, the diagnostics scripts; the training component (planned).

## Diagrams
```mermaid
erDiagram
  RUN_FOLDER ||--|| CONFIG_YAML : "full merged config"
  RUN_FOLDER ||--|| SEED_TXT : seed
  RUN_FOLDER ||--|| COMMIT_TXT : "git commit (+ dirty flag)"
  RUN_FOLDER ||--|| SIM_TXT : "sim_version + config_hash"
  RUN_FOLDER ||--o{ RESULT : "CSV, JSON, plots"
  RUN_FOLDER ||--o| TB : "tb/ (gitignored)"
  RUN_FOLDER ||--o| CKPT : "checkpoints/ (gitignored)"
```
What a run folder contains.

```mermaid
flowchart LR
  S["script"] --> N["new_run_dir(name, cfg, seed)"] --> F["experiments/&lt;stamp&gt;_&lt;name&gt;/"]
  F --> PR["PR"] --> CI["ci_pr_checks.py rule 3"]
```
CI refuses a run folder without its reproducibility files.

## Data and state
Files only.

## Performance
Negligible.

## Configuration
None.

## Tests
`tests/test_ci_pr_checks.py` (rule 3); scripts that create run folders in their tests.

## Change recipe
New required file → `new_run_dir`, `ci_pr_checks.py`, `/experiment-run` skill.

## Known limits and next steps
No run index or comparison tool; results are compared in the report notes.
