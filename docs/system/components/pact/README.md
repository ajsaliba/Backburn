# PACT — the shared agreement

> The treaty every part of the system signed: what a map looks like to the learner, which units exist, which orders
> they accept, and what a recording contains.

## In one sentence
PACT is the short list of shapes and names (map layers, unit slots, order types, file fields) that the simulator, the
learner, the rule baselines and the viewer all agree on, so each can be built separately and still fit together.

## What it does
- Fixes what the learner sees: a stack of 14 map layers (fire, water, terrain, threat, unit positions...) plus a list
  of numbers about the weather and each unit.
- Fixes the 13 unit slots (3 helicopters, 4 fire engines, 3 hand crews, 3 drones) and the orders each type accepts.
- Fixes how the map is divided into 64 command sectors (8 × 8).
- Fixes the fields of an episode recording, so the viewer can play any recording.
- Carries a version number: any change to the agreement raises it, and both sides check it.

## Who it talks to
```mermaid
flowchart TB
  PACT(("PACT"))
  PACT --- ARENA["ARENA (builds observations, checks orders)"]
  PACT --- COMMANDER["COMMANDER (network input / output sizes)"]
  PACT --- DOCTRINE["DOCTRINE (rule baselines read the same map)"]
  PACT --- CHRONICLE["CHRONICLE (recording fields)"]
  PACT --- PANORAMA["PANORAMA (viewer reads the recordings)"]
```
Nobody "calls" PACT: everyone reads it, like a dictionary.

## Why it matters
Two maintainers work in parallel: one on the simulator, one on the baselines and the viewer. Without a written agreement,
one change on one side would silently break the other. With PACT, a change is a team decision, logged and versioned.

## A day in its life
The team decides to add hand crews. The order list for that unit type is added to PACT, the version goes from 1 to 2,
a decision row is written, and the automatic check reminds everyone that the viewer still speaks version 1.

## Words you may hear
| Word | Meaning |
|---|---|
| Contract | Another name for PACT |
| Channel | One map layer the learner sees |
| Slot | A fixed place for one unit in the order list |
| Mode | An order type (DROP, LINE, ATTACK, SCAN...) |
| Mask | Which orders are impossible right now (e.g. no flying at night) |
| Sector | One of the 64 squares of the command grid |

## Limits
Freezing the agreement makes some improvements slower: a new map layer needs a team decision and a version change.

For engineers: [TECHNICAL.md](TECHNICAL.md).
