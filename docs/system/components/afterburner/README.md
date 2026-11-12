# AFTERBURNER — the turbo

> An optional turbocharger: the same engine, the same result, just faster.

## In one sentence
AFTERBURNER rewrites the two busiest calculations of the simulator (the fire front's advance and the shortest-route
search) in a compiled form that runs many times faster, while giving exactly the same answers, and keeps many
simulator copies running side by side from running out of memory.

## What it does
- Speeds up the fire front's minute-by-minute update.
- Speeds up the route search the fire trucks and crews use.
- Can be switched off at any time; the plain version then runs and gives the same result to the last digit.
- Is checked automatically: whole recorded episodes are compared cell by cell with and without it.
- Tells every helper process to use one calculation thread, so ten copies of the simulator fit in a laptop's memory.

## Who it talks to
```mermaid
flowchart LR
  EMBER -->|"advance the front"| AFTERBURNER(("AFTERBURNER"))
  WAYFINDER -->|"shortest route"| AFTERBURNER
  AFTERBURNER -->|"same answer, faster"| EMBER
  AFTERBURNER -->|"same answer, faster"| WAYFINDER
```

## Why it matters
Training needs millions of decisions. Every millisecond saved per decision is hours saved over a training run, and
because the results are identical, nothing in the physics or the reports changes.

## A day in its life
A training worker starts. AFTERBURNER loads its compiled code from a cache (about one second the first time), and
from then on every fire step and every route search goes through it.

## Words you may hear
| Word | Meaning |
|---|---|
| Numba | A tool that compiles Python loops into machine code |
| Kernel | A small, very busy piece of code worth compiling |
| Bit-identical | Exactly the same numbers, down to the last digit |

## Limits
It is optional: without the "speed" install, everything still works, only slower.

For engineers: [TECHNICAL.md](TECHNICAL.md).
