# WAYFINDER — the satnav

> The satnav of the fire crews: it finds the quickest way by road, across country or on foot, around the flames.

## In one sentence
WAYFINDER answers one question, many times a minute: "what is the quickest way from here to there, without going
through the fire?" for fire trucks on roads, trucks off-road, and crews walking over the terrain.

## What it does
- Knows the real road network of the map (from OpenStreetMap) and how fast a truck goes on each kind of road.
- Knows where people can walk and how much slower they are uphill, in thick shrubs or forest.
- Avoids burning ground, and on request also ground the fire will reach soon.
- When the goal cannot be reached (it is behind the fire), it brings the unit as close as it safely can.
- **Remembers its answers** (new in this pass): when the same question comes again with the fire unchanged, it
  answers from memory instead of searching the whole map again.

## Who it talks to
```mermaid
flowchart LR
  VANGUARD -->|"from A to B, avoid these cells"| WAYFINDER(("WAYFINDER"))
  WAYFINDER -->|"the route, or the closest safe point"| VANGUARD
  ATLAS -->|"terrain, roads (at episode start)"| WAYFINDER
  WAYFINDER -.->|"search, when not remembered"| AFTERBURNER
```

## Why it matters
Fire trucks that drive through lakes or crews that walk through flames would make the simulation useless. And speed
matters: the crews ask WAYFINDER over a thousand times in a few hundred decisions. Before this pass, a quarter of the
whole simulation time was spent searching routes, mostly for questions it had already answered.

## A day in its life
A crew wants to reach a cell that is now behind the fire. Every minute it asks again "can I get there?". The first
time, WAYFINDER searches the whole 5.76 km map (about 10 milliseconds) and answers "no, but here is the closest safe
point". Until the fire moves, the same question gets the same answer from memory in microseconds.
Measured on 2026-11-11: 59 % of all route questions were exact repeats.

## Words you may hear
| Word | Meaning |
|---|---|
| Route | The list of squares a unit will move through |
| Dijkstra | The classic algorithm for the quickest route on a map |
| Blocked / closed cells | Squares the route may not enter (burning, or reached by the fire soon) |
| Park cell | The road square nearest to the target where a truck can stop |
| Memo | The memory of earlier answers |
| Tobler's rule | A formula for how walking speed falls on slopes |

## Limits
Routes are on a 30 m grid; a truck never uses a road the map does not have; walking ignores fences and walls.

For engineers: [TECHNICAL.md](TECHNICAL.md).
