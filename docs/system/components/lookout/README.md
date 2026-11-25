# LOOKOUT — the admin's window

> The wall of screens in the control room: one panel per training PC, and the buttons next to each.

## In one sentence
LOOKOUT is the web page an admin opens on their own PC to see every training PC at a glance and to pause, resume or
stop one.

## What it does
- Shows one card per training PC: running / paused / finished / crashed / no heartbeat, the run's progress, speed,
  time left, last evaluation, CPU, memory and GPU.
- Lists everything that happened across the fleet (connections, commands, warnings, crashes), newest first.
- Pause, Resume, Stop (asks first), Log (the last 200 lines the training printed) and Ping buttons; a button is greyed
  out when it makes no sense.
- Shows the IP addresses training PCs should type.

## Who it talks to
```mermaid
flowchart LR
  ADMIN["admin"] -->|"clicks"| LOOKOUT(("LOOKOUT"))
  LOOKOUT -->|"commands"| WATCHTOWER
  WATCHTOWER -->|"live updates"| LOOKOUT
```

## Why it matters
Everything SENTRY and WATCHTOWER know becomes visible in one place, in the same look as the project's viewer, and the
one irreversible action (Stop) always asks for confirmation.

## A day in its life
The admin opens http://127.0.0.1:8791. Both training PCs show "running", 41 % and 38 %. A yellow warning appears in
the events: "explained variance flat for 5 updates" on barouk. The admin opens barouk's log, reads it, and decides to
let it run.

## Words you may hear
| Word | Meaning |
|---|---|
| Card | The panel of one training PC |
| No heartbeat | The PC has not reported for 20 seconds |
| Events | The fleet's running diary |

## Limits
Opens only on the admin PC that runs WATCHTOWER; it shows what the PCs report, never more.

For engineers: [TECHNICAL.md](TECHNICAL.md).
