# WATCHTOWER — the admin PC's hub

> The control room: every training PC phones in here, and the admin's orders go out from here.

## In one sentence
WATCHTOWER runs on each admin PC: it accepts the training PCs that connect to its IP address, remembers their latest
status, and passes the admin's commands to them.

## What it does
- Opens a door (TCP port 8790) that training PCs reach by this PC's IP address, and checks each one's handshake.
- Keeps every PC's last status, recent events and command replies; marks a PC "no heartbeat" after 20 silent seconds.
- Sends a command to one PC and waits for its answer.
- Serves the LOOKOUT page to this PC's browser and pushes every change to it as it happens.
- Prints which IP addresses the training PCs should use.

## Who it talks to
```mermaid
flowchart LR
  S1["SENTRY chouf"] -->|"status, events, replies"| W(("WATCHTOWER"))
  S2["SENTRY barouk"] -->|"status, events, replies"| W
  W -->|"commands"| S1
  W -->|"commands"| S2
  W -->|"live updates"| L["LOOKOUT<br/>(browser on this PC)"]
  L -->|"pause, resume, stop, log"| W
```

## Why it matters
It is the one place that knows the whole fleet. Each admin PC can run its own WATCHTOWER; a training PC told about
two admin PCs reports to both.

## A day in its life
08:00 the admin runs `watchtower.cmd`; it prints "training PCs dial 10.31.202.13:8790". Two minutes later chouf and
barouk connect. At 14:10 the admin presses Pause on chouf in LOOKOUT; WATCHTOWER sends it, chouf answers "paused" in
22 ms, and the card turns yellow.

## Words you may hear
| Word | Meaning |
|---|---|
| Hub | The program that everyone connects to |
| Link port | 8790: where training PCs connect |
| Server-Sent Events | The browser keeps one connection open and the hub pushes updates on it |

## Limits
LOOKOUT is reachable only from the admin PC itself (on purpose: it can stop training). The firewall must let port
8790 in once.

For engineers: [TECHNICAL.md](TECHNICAL.md).
