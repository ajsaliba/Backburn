# EMBER — the fire engine

> The physics teacher: it decides, minute by minute, where the fire goes and how fast.

## In one sentence
EMBER simulates how a wildfire spreads over the map, using a published fire-science model (Rothermel, 1972) that
takes the vegetation, its dryness, the wind and the slope into account.

## What it does
- Splits the land into 30 m squares and decides each minute which squares catch fire, burn and burn out.
- Makes fire run faster uphill and downwind, slower downhill and into the wind, the way real fires do.
- Throws embers ahead of the front (spotting) and, in very dry conifer forest with strong wind, lets the fire jump to
  the tree crowns and run more than three times faster.
- Reacts to the responders: water slows or puts out burning squares, and a cut line or road stops the fire if it is
  wide enough.
- Makes the afternoon drier and the night wetter, and lets the wind wander slowly.

## Who it talks to
```mermaid
flowchart LR
  ALMANAC -->|fuel models, thresholds| EMBER(("EMBER"))
  ATLAS -->|terrain + vegetation via ARENA| EMBER
  ARENA -->|"advance 1 minute, wind, hour"| EMBER
  VANGUARD -->|"water drops, cut lines"| EMBER
  EMBER -->|"which squares burn"| ARENA
  EMBER -->|"the front, for safety"| VANGUARD
  AFTERBURNER -.->|"faster inner loop"| EMBER
```

## Why it matters
If the fire behaved unrealistically, the learner would learn tricks that only work in a fake world. EMBER is checked
against the reference tables of Anderson (1982): grass, shrubs and timber spread at the published speeds.

## A day in its life
At 14:00 a westerly wind of 6 m/s blows over dry shrubs on a 20° slope facing east. EMBER computes that the head of
the fire moves about 30 m every minute uphill, the flanks much slower, and the back barely creeps. A helicopter drops
700 litres just ahead of the head; that square is wet for about 90 minutes (a hose minute of 200 litres would wet it for about 50). The burning shrub next to it cannot smoulder that long, so it burns out and the water holds; in a forest the fire would smoulder on and cross once the water dries.

## Words you may hear
| Word | Meaning |
|---|---|
| Rate of spread (ROS) | How fast the fire edge moves, in metres per minute |
| Head / flank / back | The fastest front, the sides, the slow rear |
| Fuel model | A standard description of a vegetation type (grass, shrub, timber litter...) |
| Spotting | Embers carried ahead that start new fires |
| Crown fire | Fire running through the tree tops |
| Fireline intensity | Heat released per metre of front; decides whether crews may attack it |

## Limits
- 30 m squares and 16 spread directions: very long, thin fires come out slightly too wide (accepted, D68).
- Weather is a simple day cycle and a slow random wind, not a forecast.
- Spotting is a simple random rule, not an ember-flight model.

For engineers: [TECHNICAL.md](TECHNICAL.md).
