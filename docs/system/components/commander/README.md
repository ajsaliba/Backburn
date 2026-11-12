# COMMANDER — the learner

> The incident commander in training: it starts knowing nothing and learns, fire after fire, where to send each crew.

## In one sentence
COMMANDER is the artificial-intelligence part of the project: a neural network that looks at the situation every 5
minutes and decides where each helicopter, engine, hand crew and drone should go and what it should do there, and that
improves by trial and error over millions of practice decisions.

## What it does
- Looks at the 14 map layers like an image (to see where the fire is heading and what is in its way) and at the list
  of numbers (wind, clock, each unit's water and fuel).
- Picks one place (out of 64 sectors) and one task for each of the 13 unit slots, never an impossible one.
- Learns with a standard method called PPO: decisions that led to smaller losses become more likely.
- Is tested against the rule baselines on maps, fires and winds it has never seen.

## Who it talks to
```mermaid
flowchart LR
  RELAY -->|"pictures + scores from many practice fires"| COMMANDER(("COMMANDER"))
  COMMANDER -->|"orders"| RELAY
  COMMANDER -->|"trained model"| VERDICT
  COMMANDER -->|"settings, seed, results"| LOGBOOK
```

## Why it matters
This is the question of the course project: can a learned commander beat sensible hand-written dispatch rules? The
answer is reported honestly, even if it is "not yet".

## A day in its life
During training, 14 copies of the simulator run at once. Every 5 simulated minutes each copy sends COMMANDER its
picture; COMMANDER answers with 13 orders for each copy. After 512 rounds it studies what happened, adjusts its network
a little, and starts again. Two million decisions take several hours on a laptop graphics card.

## Words you may hear
| Word | Meaning |
|---|---|
| Policy | The decision rule the network represents |
| PPO | Proximal Policy Optimization, a widely used learning method |
| Masking | Hiding impossible orders so the network never picks them |
| CNN | A network that reads image-like inputs |
| Checkpoint | A saved copy of the network |
| Rollout | One batch of practice decisions collected before learning |

## Limits
Only the smoke test exists so far (it proves the pipeline works end to end); real training starts after the
simulator freeze. The network sees the map at 60 m resolution.

For engineers: [TECHNICAL.md](TECHNICAL.md).
