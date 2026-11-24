# DOCTRINE — the rule book

> The veteran's rules of thumb: what a sensible dispatcher would do without any learning.

## In one sentence
DOCTRINE is a set of hand-written dispatch strategies, from "do nothing" to "cut a line ahead of the fire and bomb its
head", that the learned commander must beat to prove it learned something useful.

## What it does
- **Do nothing**: the reference for how bad things get without any response.
- **Random**: picks any allowed order; shows what "no plan" costs.
- **Nearest flames**: sends every unit to the burning area nearest to it.
- **Line ahead**: hand crews cut a line across the fire's path, engines attack the flanks, helicopters drop on the
  head, drones scout the busiest area. It is also the teacher for a possible warm start of the learner.
- **Air only / ground only**: nearest flames for the helicopters only, or for the ground crews only, while the rest
  wait. These two are not baselines. They are moves that the commander's simple planning model (the abstract MDP)
  chooses between.
- Uses exactly the same picture and the same orders as the learner, so the comparison is fair.

## Who it talks to
```mermaid
flowchart LR
  ARENA -->|"the same picture the learner sees"| DOCTRINE(("DOCTRINE"))
  DOCTRINE -->|"orders"| ARENA
  VERDICT -->|"play these exam fires"| DOCTRINE
  DOCTRINE -->|"policy for live demos"| BEACON
```

## Why it matters
A project rule says no learning result is ever reported without these baselines next to it. If the learner cannot beat
"line ahead", that is an honest and interesting result too.

## A day in its life
On a validation fire, "line ahead" reads the threat layer, sees the head moving north-east, orders the three hand crews
to cut across sectors 44–46, sends two engines to the flanks and the helicopters to the head. Five minutes later it
looks again and keeps the crews on their line because the fire is still far enough away.

## Words you may hear
| Word | Meaning |
|---|---|
| Baseline | A simple strategy to compare against |
| Head / flank | The fastest front / the sides of the fire |
| Contained | The fire stopped growing before the end |

## Limits
Rules are fixed; they do not adapt to unusual terrain the way an experienced human would.

For engineers: [TECHNICAL.md](TECHNICAL.md).
