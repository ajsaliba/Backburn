# ARENA — the training ground

> The flight simulator for the commander: a safe place to practise thousands of wildfires.

## In one sentence
ARENA is the simulated world the commander trains in: it sets up a fire on a real map, takes the commander's orders
every 5 simulated minutes, runs the fire and the crews forward, and reports back what happened and how costly it was.

## What it does
- **Sets the scene** for each practice run (an "episode"): a map, one fire, the wind, how dry it is, the time
  of day, which units are available and where they wait.
- **Shows the commander a picture** of the situation: 14 map layers (fire, burned ground, water, terrain, the threat
  of where the fire goes next, where the units are...) and a list of numbers (wind, clock, each unit's state).
- **Takes orders**: one place and one task per unit, every 5 minutes, and refuses impossible ones (no flying at night).
- **Runs the world** for 5 minutes: crews act, the fire spreads, losses are counted.
- **Scores the result**: losses of villages and forest, crews caught, helicopter flight time, a bonus when the fire
  is out, a big penalty if it escapes the map (at least three times what the fire would still burn before the 6 h limit, so escaping is never cheaper, D225).
- Ends the episode when the fire is out, when it escapes, or after 6 hours.

## Who it talks to
```mermaid
flowchart LR
  ATLAS -->|"a map"| ARENA(("ARENA"))
  ALMANAC -->|"settings"| ARENA
  ARENA <-->|"advance the fire"| EMBER
  ARENA <-->|"orders / what they did"| VANGUARD
  ARENA -->|"every minute"| CHRONICLE
  COMMANDER <-->|"picture + score / orders"| ARENA
  DOCTRINE <-->|"picture / orders"| ARENA
  VERDICT -->|"exam scenarios"| ARENA
  BEACON -->|"run live"| ARENA
```

## Why it matters
Real fires cannot be used for practice. ARENA is where all the learning happens, and where the learner and the rule
baselines are tested under exactly the same conditions. It is also where most of the computer time goes, so its speed
decides how long training takes.

## A day in its life
Episode 4,812 starts on a tile in Akkar at 13:00 in summer, wind 5 m/s from the west. The alarm sounds 15 minutes
after ignition. Every 5 minutes ARENA shows the commander the picture and receives 13 orders. After 47 decisions
(almost 4 hours) the last burning square goes out: the episode ends with 38 hectares burned, no village touched, no
crew caught, and a score of −2.1.

## Words you may hear
| Word | Meaning |
|---|---|
| Episode | One practice fire, from ignition to the end |
| Decision / step | One round of orders = 5 simulated minutes |
| Observation | The picture + numbers the commander sees |
| Reward | The score of one decision (negative = losses) |
| Mask | Which orders are impossible right now |
| Escape | The fire reached the edge of the map: initial attack failed |
| Gymnasium | The standard software interface for training environments |

## Limits
One decision every 5 minutes; the map is a 5.76 km square around the fire; weather is simple; the commander sees the
whole fire unless the partial-view option is switched on.

For engineers: [TECHNICAL.md](TECHNICAL.md).
