# PANORAMA — the 3D viewer

> The cinema: it turns a recording of numbers into a landscape you can fly over, with the fire glowing and the
> helicopters dropping water.

## In one sentence
PANORAMA is the web page that replays a recorded (or live) episode as a 3D landscape of the real terrain, with the
fire front, smoke, trees, villages, roads and every unit moving exactly as the simulator recorded it.

## What it does
- Builds mountains from the real elevation data, with forests, shrubs, villages and roads on them.
- Plays the fire minute by minute: flames, smoke, charred ground, wet ground, cut lines.
- Moves every helicopter, truck, crew and drone along the exact path the simulator recorded; it never invents a move.
- Shows a clock, the wind, burned area, losses and charts, plus a list of all units and what they are doing.
- Lets you pause, scrub, change speed, follow a unit or switch camera views.
- Runs in any modern browser, even without the simulator installed.

## Who it talks to
```mermaid
flowchart LR
  CHRONICLE -->|"episode + map files"| PANORAMA(("PANORAMA"))
  BEACON -->|"live minutes"| PANORAMA
  ATLAS -.->|"terrain inside the map file"| PANORAMA
  PANORAMA -->|"published inside"| SHOWCASE
  PANORAMA -->|"what you see"| VIEWER["people watching"]
```

## Why it matters
Numbers in a table do not convince a jury; seeing a crew walk back to its truck as the front approaches does. And
because PANORAMA only draws what the simulator recorded, the pictures are evidence, not decoration.

## A day in its life
The instructor opens the demo link, picks "Chouf, nearest-flames", and watches the fire run uphill. They click a
helicopter to follow it: it flies to the lake, fills, comes back, and the drop darkens a patch of forest. The timeline
shows the burned area flattening once the line is closed.

## Words you may hear
| Word | Meaning |
|---|---|
| Replay | Playing a recorded episode |
| Frame | One simulated minute |
| Instancing | Drawing thousands of trees in one go, which keeps it fast |
| FPS | Frames per second drawn on screen (smoothness) |

## Limits
It only draws what was recorded; the landscape outside the simulated square is decorative.

For engineers: [TECHNICAL.md](TECHNICAL.md).
