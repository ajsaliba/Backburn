# COMMANDER — the learner (planned)

> The incident commander in training: it starts knowing nothing and learns, fire after fire, where to send each crew.

## In one sentence
COMMANDER will be the artificial-intelligence part of the project: it practises on the simulator, looks at the
situation every 5 minutes, decides where each helicopter, engine, hand crew and drone should go and what it should do
there, and improves by trial and error. **Its place in the system is ready; its code is not written yet** (D168).

## What it does
Today it holds no code on purpose: the earlier training code was removed (D168) so this part can be designed from
scratch after the simulator freeze. What is already in place, and tested, so it can be added without changing anything
else:
- A practice ground (ARENA) that gives it a picture of the fire, the list of allowed orders and a score after each
  decision.
- One place for every setting (ALMANAC) and one folder per training run with its settings, seed and code version
  (LOGBOOK).
- One line that turns a saved trained model into a "policy", the same shape as a hand-written rule. From then on the
  judge (VERDICT), the recorder (CHRONICLE) and the live view (BEACON) use it exactly like a rule.
- A written list of what it may use, checked automatically: it sees pictures, allowed orders and scores, never the
  fire engine or the units' insides.

## Who it talks to
```mermaid
flowchart LR
  ARENA -->|"pictures, allowed orders, scores"| COMMANDER(("COMMANDER<br/>(planned)"))
  COMMANDER -->|"orders"| ARENA
  COMMANDER -->|"trained model, as a policy"| VERDICT
  COMMANDER -->|"settings, seed, model file"| LOGBOOK
```

## Why it matters
This is the question of the course project: can a learned commander beat sensible hand-written dispatch rules? The
answer will be reported honestly, even if it is "not yet".

## A day in its life
Not yet. When it exists: many copies of the simulator run at once, each sends COMMANDER its picture every 5
simulated minutes, COMMANDER answers with 13 orders per copy, studies what happened, adjusts itself a little, and
starts again. Its saved model is then judged on the validation fires, next to the rules.

## Words you may hear
| Word | Meaning |
|---|---|
| Policy | A decision rule: picture + allowed orders in, one order per unit out |
| Masking | Hiding impossible orders so the learner never picks them |
| Checkpoint | A saved copy of the trained model |
| Loader | The one function that turns a checkpoint back into a policy |
| Planned | A component whose place and rules exist but whose code does not yet |

## Limits
No training code exists, so no learning result exists yet. The training rows of the acceptance gate say NOT RUN until
it does.

For engineers: [TECHNICAL.md](TECHNICAL.md).
