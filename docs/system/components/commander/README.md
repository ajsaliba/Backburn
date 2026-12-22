# COMMANDER — the learner

> The incident commander in training: it first watches an experienced dispatcher, then learns, fire after fire, where
> to send each crew.

## In one sentence
COMMANDER is the artificial-intelligence part of the project. It practises on the simulator, looks at the situation
every 5 minutes, decides where each helicopter, engine, hand crew and drone should go and what it should do there,
and improves by trial and error (D207).

## What it does
1. **Watches a teacher.** A hand-written rule ("go to the nearest flames") plays thousands of decisions. COMMANDER
   learns to copy its orders and to guess how each fire will end. This saves days of random trying.
2. **Practises from easy to hard.** First calm days with plenty of units, then stronger wind and smaller, random
   fleets, then the full mix of Lebanese fire days. After every batch of decisions it adjusts itself a little toward
   the orders that lost less.
3. **Is scored only on outcomes:** value burned, crews caught, helicopter minutes, fires that escape, fires put out.
   It never gets points for simply being busy.
4. **Hands back a model.** The saved model becomes a "policy", the same shape as a hand-written rule, so the judge
   (VERDICT), the recorder (CHRONICLE) and the live view (BEACON) use it exactly like a rule.

It also knows which order each unit is carrying out right now and leans toward repeating it, because a crew that
is moved starts its line over (D209).

It sees only pictures, allowed orders and scores, never the fire engine or the units' insides (checked automatically).

## Who it talks to
```mermaid
flowchart LR
  ARENA -->|"pictures, allowed orders, scores"| COMMANDER(("COMMANDER"))
  COMMANDER -->|"orders"| ARENA
  PACT -->|"the teacher rule"| COMMANDER
  COMMANDER -->|"trained model, as a policy"| VERDICT
  COMMANDER -->|"settings, seed, model file"| LOGBOOK
```

## Why it matters
This is the question the whole project asks: can a learned commander beat sensible hand-written dispatch rules? The
answer will be reported honestly, even if it is "not yet".

## A day in its life
Many copies of the simulator run at once (one per processor core, minus two kept free for learning). Each sends COMMANDER its picture every 5 simulated minutes, and COMMANDER
answers with 13 orders per copy. After about 3,000 decisions it studies what happened, adjusts itself a little, and
starts again, about 1.5 million decisions in all. Its saved model is then judged on the validation fires, next to the
rules.

## Words you may hear
| Word | Meaning |
|---|---|
| Policy | A decision rule: picture + allowed orders in, one order per unit out |
| Behaviour cloning | Learning by copying a teacher's decisions before practising alone |
| PPO | The trial-and-error method: small, safe steps toward orders that lost less |
| Curriculum | Practice that goes from easy fires to hard ones |
| Masking | Hiding impossible orders so the learner never picks them |
| Checkpoint | A saved copy of the trained model |
| Loader | The one function that turns a checkpoint back into a policy |

## Limits
No trained result exists yet. A 30-minute check (2026-11-24) showed the critic learns, but the policy did not yet beat the rule it copied; so PPO now starts held close to that rule (a penalty that fades over the first fifth of the run, D226). Every 25,000 decisions the model is tested on 12 validation fires next to the rules. The abstract MDP (value iteration and Q-learning over 5 rule strategies) beats doing nothing but not the rules (D224). The settings are first guesses (marked 🔴). Fires
that escape whatever anyone does still weigh heavily in the score. Plain explanation with numbers:
[how training works](../../../how-training-works.md).

For engineers: [TECHNICAL.md](TECHNICAL.md).

## Looking inside (Brain mode, D241)
COMMANDER can also **explain** a trained model: `train_commander.py --explain experiments/<run>/model --tile … --seed …`
plays one fire with the model and writes down, for every decision, what the network saw, what each of its layers
computed, how likely each order was, where it looked and how the critic judged the result. The viewer's Brain mode
draws that file next to the replay of the same fire. Nothing is trained or changed by it.
