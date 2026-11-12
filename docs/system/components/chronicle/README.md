# CHRONICLE — the flight recorder

> The black box of every practice fire: it writes down every minute so anyone can replay it later.

## In one sentence
CHRONICLE records what happens in an episode, minute by minute (which squares burn, where every unit moves and why,
what the commander ordered), into one compact file that the 3D viewer can replay.

## What it does
- Writes one snapshot per simulated minute, but only the changes (a square that caught fire), so files stay small.
- Records each unit's exact path during the minute, its task and the reason it gives ("refilling", "too close to the
  fire"), so the viewer never has to guess.
- Records the commander's orders at every decision, and how the episode ended (fire out, escaped, time limit).
- Writes the map file the viewer needs to draw the terrain, trees and roads.
- Checks its own files against the shared agreement (PACT) so a broken recording is caught before anyone plays it.

## Who it talks to
```mermaid
flowchart LR
  ARENA -->|"every minute: fire changes, units, events"| CHRONICLE(("CHRONICLE"))
  CHRONICLE -->|"episode file + map file"| PANORAMA["PANORAMA viewer"]
  CHRONICLE -->|"the same frames, live"| BEACON["BEACON live stream"]
  PACT -.->|"which fields a recording has"| CHRONICLE
```

## Why it matters
"Show, don't tell": the instructor can watch exactly what the commander decided and what each crew did, minute by
minute. And because the viewer only draws what CHRONICLE wrote, what you see is what the simulator really computed.

## A day in its life
A demo episode ends after 3 hours. CHRONICLE has 180 frames, each listing the few dozen squares that changed, the 13
units with their paths, and the decision log every fifth minute. It compresses everything into a file of a few hundred
kilobytes and adds it to the viewer's list.

## Words you may hear
| Word | Meaning |
|---|---|
| Episode file | The compressed recording of one episode |
| Frame | One minute of the recording |
| Sparse diff | Listing only what changed since the last frame |
| Map file | The static terrain layers the viewer turns into a landscape |
| Ending | How and when the episode finished |

## Limits
Training does not record (it would slow it down); recordings are made for demos, evaluation samples and the viewer.

For engineers: [TECHNICAL.md](TECHNICAL.md).
