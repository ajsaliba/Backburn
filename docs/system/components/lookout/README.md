# LOOKOUT — the admin's window

> The incident board in the control room: the whole fleet on one side, the run you are looking at on the other.

## In one sentence
LOOKOUT is the web page an admin opens on their own PC to see every training PC at a glance and to pause, resume or
stop one.

## What it does
- Lists the training PCs on the left: training / paused / finished / crashed / no heartbeat, progress, stage, speed.
- Shows the selected PC on the right: its **72-hour budget** (used, paused and not counted, left, and a warning when
  the budget will end before the plan), the curriculum, the speed and GPU over the last 10 minutes, the last
  validation return next to the nearest rule, and the machine's load.
- Pause training / Resume training, Stop (only after typing the PC's name), Ping; the training's last 200 lines,
  refreshed every 5 seconds; the fleet's events, newest first.
- Dark, light or the system's theme; works down to phone width.

## Who it talks to
```mermaid
flowchart LR
  ADMIN["admin"] -->|"clicks"| LOOKOUT(("LOOKOUT"))
  LOOKOUT -->|"commands"| WATCHTOWER
  WATCHTOWER -->|"live updates"| LOOKOUT
```

## Why it matters
Everything SENTRY and WATCHTOWER know becomes readable in one place, in the same look as the project's viewer. The
budget strip makes the most important fact visible: how much training is left, and that a pause costs none of it.

![LOOKOUT overview](../../../figures/fleet/01-overview-dark.png)

## A day in its life
The admin opens http://127.0.0.1:8791. `chouf` is 30 hours in and on plan; `qadisha` shows a yellow warning: at its
speed, only 69 % of the plan fits in the budget. Before a lecture demo the admin pauses `chouf`: the strip says "Clock
stopped while paused". An hour later Resume: the paused hour appears hatched, not counted.

## Words you may hear
| Word | Meaning |
|---|---|
| Budget strip | The bar of the run's 72 hours: used, paused (not counted), left |
| No heartbeat | The PC has not reported for 20 seconds |
| Fleet events | The fleet's running diary |

## Limits
Opens only on the admin PC that runs WATCHTOWER; it shows what the PCs report, never more. Its sparklines remember
only the last 10 minutes, and only while the page is open.

Screens and how to read them: [FLEETWATCH guide](../../../FLEETWATCH_GUIDE.md). For engineers: [TECHNICAL.md](TECHNICAL.md).
