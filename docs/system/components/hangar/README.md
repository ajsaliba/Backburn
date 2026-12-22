# HANGAR — build, test and ship

> The hangar and its ground crew: every change is inspected, packed and rolled out the same way, every time.

## In one sentence
HANGAR is the automation around the code: the robots that test every proposed change, enforce the team's rules, pack
the programs into containers that run anywhere, and publish versions with their release notes.

## What it does
- Runs all tests and style checks on every proposed change before it can join the main version.
- Checks every part of the system separately, and the system as a whole, against the agreed architecture: a change
  that makes one part reach into another, or quietly changes what a part offers to the others, is stopped.
- Enforces the team rules automatically: the final-exam fires can never be edited, contract changes must be logged,
  experiment folders must be reproducible.
- Records a fresh fire with the simulator and checks that the viewer can still play it.
- Packs the simulator, the viewer and the website into containers anyone can run with one command.
- Checks dependencies for known security problems and publishes release notes for each version.

## Who it talks to
```mermaid
flowchart LR
  DEV["a pull request"] --> HANGAR(("HANGAR"))
  HANGAR -->|"tests"| ARENA
  HANGAR -->|"records + checks an episode"| CHRONICLE
  HANGAR -->|"builds"| PANORAMA
  HANGAR -->|"deploys"| SHOWCASE
  HANGAR -->|"container images"| REG["GitHub Packages"]
```

## Why it matters
Two maintainers, many moving parts: automation catches mistakes neither of them would see, at 3 a.m. too, and makes sure
`main` always works.

## A day in its life
A pull request changes the route planner. HANGAR runs 380+ tests, the style check, the contract check, records a demo
fire and plays it headless in a browser, rebuilds the simulator container and tests it in a small Kubernetes cluster.
All green: the change can be merged.

## Words you may hear
| Word | Meaning |
|---|---|
| CI | Continuous integration: automatic checks on every change |
| Workflow | One automated job on GitHub |
| Container image | A program packed with everything it needs |
| Kubernetes | A system that runs and restarts containers |
| Release | A tagged version with notes |

## Limits
CI machines have 2 cores, so heavy benchmarks and training never run there.

For engineers: [TECHNICAL.md](TECHNICAL.md).
