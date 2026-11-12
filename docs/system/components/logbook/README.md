# LOGBOOK — the lab notebook

> The scientist's notebook: every experiment gets its own page with everything needed to repeat it.

## In one sentence
LOGBOOK gives every training run, evaluation or benchmark its own folder that records the exact settings, the random
seed, the version of the code and of the simulator, so any result can be traced back and reproduced.

## What it does
- Creates a dated folder per run, named after what it is (for example "eval_val" or "acceptance_W192").
- Saves a copy of all the settings, the seed, the code version and the simulator version in it.
- Keeps heavy files (saved networks, training curves) out of the shared repository.
- Is checked automatically: a results folder without its settings, seed or code version is refused.

## Who it talks to
```mermaid
flowchart LR
  COMMANDER -->|"training runs"| LOGBOOK(("LOGBOOK"))
  VERDICT -->|"evaluation results"| LOGBOOK
  ALMANAC -->|"settings + fingerprint"| LOGBOOK
  LOGBOOK -->|"folders"| DISK["experiments/"]
```

## Why it matters
Reports must be honest and checkable. Six weeks later, "where did this number come from?" always has an answer.

## A day in its life
An evaluation finishes. Its folder holds `config.yaml`, `seed.txt`, `commit.txt`, `sim.txt`, the per-fire results and a
plot. Anyone can check out that commit and get the same numbers.

## Words you may hear
| Word | Meaning |
|---|---|
| Run folder | The folder of one experiment |
| Seed | The number that fixes all random choices |
| Commit | The exact version of the code |

## Limits
It records; it does not compare runs or draw dashboards (TensorBoard does the training curves).

For engineers: [TECHNICAL.md](TECHNICAL.md).
