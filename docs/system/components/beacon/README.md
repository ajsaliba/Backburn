# BEACON — the live broadcast

> The live TV link: instead of watching a recording, you watch the simulator while it is thinking.

## In one sentence
BEACON is a small web server that runs a simulation step by step and sends each simulated minute to the browser the
moment it is computed, so the 3D viewer can show a fire live.

## What it does
- Starts a new live session when the viewer asks (which map, which strategy, which random seed, how fast).
- Runs the simulation and streams every minute to the browser over a simple one-way connection.
- Obeys pause, resume and speed commands from the viewer.
- Sends the map first, then the minutes in order, then how the episode ended.

## Who it talks to
```mermaid
flowchart LR
  PANORAMA["PANORAMA viewer<br/>(browser)"] -->|"start, pause, speed"| BEACON(("BEACON"))
  BEACON -->|"map, then every minute"| PANORAMA
  BEACON -->|"run one step"| ARENA
  DOCTRINE -->|"which orders to give"| BEACON
  CHRONICLE -.->|"same recording format"| BEACON
```

## Why it matters
For the demo, "it really runs" is more convincing than a recording. And because BEACON uses exactly the recording
format, the viewer shows live and recorded fires the same way.

## A day in its life
In class, the presenter opens the viewer with a live link for tile `bank_28`, strategy "nearest", seed 13. BEACON
prepares the map, then sends 5 minutes at a time at 2 simulated minutes per real second. The presenter pauses at the
moment the crews retreat, explains, and resumes.

## Words you may hear
| Word | Meaning |
|---|---|
| Session | One live simulation |
| Server-Sent Events | A standard way for a server to push messages to a browser |
| Speed | Simulated minutes shown per real second |

## Limits
One live session at a time (a demo tool); it plays the rule baselines until a trained commander is plugged in.

For engineers: [TECHNICAL.md](TECHNICAL.md).
