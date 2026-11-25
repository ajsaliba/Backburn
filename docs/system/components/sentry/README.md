# SENTRY — the training PC's reporter

> The person on night watch next to the training: it reads the gauges, phones them in, and presses pause when told.

## In one sentence
SENTRY runs on each training PC, in a terminal: it starts the training, reports how far it is and how busy the PC is
to every admin PC, and carries out the admins' pause, resume and stop commands.

## What it does
- Starts the training (`train.cmd`'s script) as its child and shows its output in the same window.
- Reads the training's own progress file every 5 seconds: stage, decisions done, speed, time left, last evaluation.
- Measures CPU, memory and the NVIDIA GPU.
- Dials every admin PC by IP address, and reconnects by itself when the network drops.
- Pauses, resumes or stops the whole training (all its worker processes) when an admin asks, and prints each command.

## Who it talks to
```mermaid
flowchart LR
  SENTRY(("SENTRY")) -->|"starts, pauses, stops"| TRAIN["the training<br/>(COMMANDER's process)"]
  TRAIN -.->|"logs/train.jsonl"| SENTRY
  SENTRY -->|"status every 5 s"| WATCHTOWER["WATCHTOWER<br/>(each admin PC)"]
  WATCHTOWER -->|"pause / resume / stop / log"| SENTRY
  ALMANAC -->|"configs/fleet.yaml"| SENTRY
```

## Why it matters
A 72-hour run on two PCs (D212) used to need someone walking to each PC to check it. With SENTRY the admins see
both from their own desk, and can pause a run (for example to free the GPU for a demo) without touching the PC.

## A day in its life
Saturday 08:00, on "chouf": `sentry.cmd -Hub 10.31.202.13 -Seed 0`. SENTRY connects to the admin PC and starts the
training. At 14:10 an admin pauses it for a lecture demo; SENTRY prints "admin-1: pause → paused (14 processes
suspended)". At 15:00 it resumes. Monday 08:00 the training finishes; SENTRY tells the admins and keeps reporting
until someone closes the window.

## Words you may hear
| Word | Meaning |
|---|---|
| Process tree | The training and every worker process it started |
| Heartbeat | The status message sent every 5 seconds |
| Watch mode | Only reporting a run that was started without SENTRY (no pause or stop) |

## Limits
A pause pauses the training's 72-hour budget too (SENTRY tells it how long it was paused, D229). Closing SENTRY's window stops the
training too, like closing `train.cmd` did.

For engineers: [TECHNICAL.md](TECHNICAL.md).
