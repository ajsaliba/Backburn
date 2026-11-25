# SIGNAL — the fleet's language

> A secret handshake, then every sentence numbered and sealed, so nobody on the network can fake an order.

## In one sentence
SIGNAL is the set of rules a training PC (SENTRY) and an admin PC (WATCHTOWER) follow to recognise each other and
exchange messages that cannot be forged, changed or replayed.

## What it does
- Both sides prove they know the same secret token, without ever sending it.
- After that, every message carries a number and a seal; a message with a wrong seal or out of order ends the
  connection.
- Defines the only commands an admin can send: ping, status, pause, resume, stop, log.

## Who it talks to
```mermaid
flowchart LR
  SENTRY["SENTRY<br/>(training PC)"] <-->|"handshake, then sealed messages"| WATCHTOWER["WATCHTOWER<br/>(admin PC)"]
  SIGNAL(("SIGNAL")) -.->|"the rules both follow"| SENTRY
  SIGNAL -.->|"the rules both follow"| WATCHTOWER
```

## Why it matters
The admin can stop a 72-hour training run from another room. Without SIGNAL, anyone on the campus network could send
that "stop". With it, only PCs holding the team's token are listened to.

## A day in its life
At 09:00 the training PC "chouf" dials the admin PC. Both pick a random number, prove the token with it, and agree on
a key for this connection only. All day, chouf sends its status every 5 seconds; at 14:10 the admin sends "pause".
Each message is checked before it is believed.

## Words you may hear
| Word | Meaning |
|---|---|
| Token | The shared secret, in the `.fleet-token` file on every PC of the fleet |
| Nonce | A random number used once, so an old handshake cannot be replayed |
| HMAC | A seal computed from the message and a key; changing one letter breaks it |

## Limits
Messages are sealed but not encrypted: someone on the network can read the training numbers, not change them.

For engineers: [TECHNICAL.md](TECHNICAL.md).
