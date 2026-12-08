# LOOKOUT — the admin's window

> The incident board in the control room: the whole fleet on one side, the run you are looking at on the other.

## In one sentence
LOOKOUT is the web page an admin opens on their own PC to see every training PC at a glance and to pause, resume or
stop one.

## What it does
- Lists the training PCs on the left, under four counters (online, training, paused, alerts): each PC's state in its
  colour (green training, amber paused, red needs an admin), its stage, speed and progress.
- Shows the selected PC on the right: five status cards (progress, speed, time left in the current stage, the last
  validation return **next to the nearest rule**, GPU load), its **72-hour budget** (used, paused and not counted, left,
  and a warning when the budget will end before the plan), the curriculum and the machine's load.
- Pause training / Resume training, Stop (only after typing the PC's name), Ping; every answer in a toast (done,
  waiting, not done). The training's last 200 lines, refreshed every 5 seconds; the fleet's events, newest first.
- Help on the first visit and on <kbd>?</kbd>; dark, light or the system's theme; works down to phone width.
- Looks like the project's viewer and website (the "Fireline" look): the same colours, labels, heat line and surfaces.

## Who it talks to
```mermaid
flowchart LR
  ADMIN["admin"] -->|"clicks"| LOOKOUT(("LOOKOUT"))
  LOOKOUT -->|"commands"| WATCHTOWER
  WATCHTOWER -->|"live updates"| LOOKOUT
```
It never talks to a training PC directly: WATCHTOWER, the hub on the same PC, is its only door.

The project website also publishes a **demo** of LOOKOUT at `/lookout/` (D253, "Open Lookout" next to "Launch
simulator"): three simulated training PCs run in the visitor's browser, and the buttons only change that demo.

## Why it matters
Everything SENTRY and WATCHTOWER know becomes readable in one place, in the same look as the project's viewer. The
budget strip makes the most important fact visible: how much training is left, and that a pause costs none of it.

![LOOKOUT overview](../../../figures/fleet/01-overview-dark.png)

## A day in its life
The admin opens http://127.0.0.1:8791. `chouf` is 30 hours in and on plan; `qadisha` shows an amber warning: at its
speed, only 69 % of the plan fits in the budget. Before a lecture demo the admin pauses `qadisha`: its dot turns amber,
the strip says "Clock stopped while paused". An hour later Resume: a toast confirms the pause is left out of the budget.

## Words you may hear
| Word | Meaning |
|---|---|
| Budget strip | The bar of the run's 72 hours: used (heat line), paused (amber hatching, not counted), left |
| Heat line | The ember-to-yellow bar the project uses for progress |
| Hazard band | Yellow and black stripes: something an admin must see now (a crash, a silent PC, Stop) |
| No heartbeat | The PC has not reported for 20 seconds |
| Fleet events | The fleet's running diary |

## Limits
Opens only on the admin PC that runs WATCHTOWER; it shows what the PCs report, never more. Its sparklines remember
only the last 10 minutes, and only while the page is open.

Screens and how to read them: [FLEETWATCH guide](../../../FLEETWATCH_GUIDE.md). For engineers: [TECHNICAL.md](TECHNICAL.md).
