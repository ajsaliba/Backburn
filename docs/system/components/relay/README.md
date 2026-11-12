# RELAY — the training transport

> The dispatch office between the classroom and the practice fields: it runs many practice fires at once and carries
> pictures, scores and orders back and forth.

## In one sentence
RELAY runs many copies of the simulated world (ARENA) side by side on the computer's processor cores, and shuttles
their pictures and scores to the learner (COMMANDER) and the learner's orders back, as fast as possible.

## What it does
- Starts several "worker" programs, each running one or more practice fires.
- Every round, sends each fire its 13 orders and collects the pictures, scores and "episode over" signals.
- Packs the pictures compactly (yes/no layers as bytes, the rest at half precision), which halves the memory the
  learner needs to store them.
- Hides impossible orders from the learner and counts if any slips through (there must be none).
- **New in this pass:** a worker can host several practice episodes and play them one after another, so fewer cores sit idle.

## Who it talks to
```mermaid
flowchart LR
  COMMANDER(("COMMANDER<br/>learner")) -->|"13 orders per fire"| RELAY(("RELAY"))
  RELAY -->|"pictures, scores, done?"| COMMANDER
  RELAY -->|"orders"| A1["ARENA copy 1"]
  RELAY -->|"orders"| A2["ARENA copy 2"]
  RELAY -->|"orders"| AN["ARENA copy N"]
  A1 -->|"picture + score"| RELAY
  A2 -->|"picture + score"| RELAY
  AN -->|"picture + score"| RELAY
```

## Why it matters
Training needs millions of decisions. The learner works in rounds: it waits until **every** practice fire has
answered before the next round. Some fires take much longer than others (a quiet fire vs crews re-planning around a
racing front, or a fire that just ended and must set up a new map), so most cores wait for the slowest one.
Measured on 2026-11-11, in a model of 14 workers, the cores were busy only about 30 % of the time. Letting each worker
play 4 fires in turn evens this out: about +60 % decisions per second in the model with 14 workers, or +22 % with
10 workers using the same memory as today.

## A day in its life
Fourteen workers each host two practice fires. The learner sends 28 sets of orders. Worker 3's first fire finishes its
5 minutes in 50 ms, its second in 200 ms; it sends both answers together. When the slowest worker has answered, the
learner has 28 new pictures and starts the next round.

## Words you may hear
| Word | Meaning |
|---|---|
| Worker | A separate program running practice fires on one core |
| Vectorised environment | Many copies of the world stepped together |
| Lockstep / barrier | Everyone waits for the slowest before the next round |
| Rollout buffer | The learner's memory of recent pictures and orders |
| Compact observation | The picture packed into smaller number types |
| Envs per worker | How many practice fires one worker hosts |

## Limits
The gains above come from a model built on measured step times; the real end-to-end number must be measured with the
PPO smoke test on a machine with the learning software installed.

For engineers: [TECHNICAL.md](TECHNICAL.md).
