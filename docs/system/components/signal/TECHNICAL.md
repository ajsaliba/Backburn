# SIGNAL — technical reference

`src/fleet/signal.py` · owner **both** · decision D228 · standard library only (`socket`, `hmac`, `hashlib`,
`secrets`, `json`) · imports nothing of the project.

## Responsibilities
**Does:** framing (one compact JSON object per line over TCP); the mutual challenge-response handshake; per-connection
session key; sealed, numbered messages (`Link`); the command list `COMMANDS`; token lookup (`read_token`).
**Does not:** open or accept connections (SENTRY dials, WATCHTOWER listens); decide what a command does; encrypt.

## Code map
| Name | What |
|---|---|
| `PROTOCOL_VERSION = 1` | both sides refuse another version |
| `COMMANDS` | `ping status pause resume stop log` (fixed list: no arbitrary shell) |
| `client_handshake(sock, token, name, max_frame)` | SENTRY side → `(Link, welcome)` |
| `server_handshake(sock, token, hub_name, max_frame)` | WATCHTOWER side → `(Link, hello)`; the hub sends `welcome` after registering |
| `Link.send(body)` / `Link.recv()` / `Link.close()` | sealed messages; `recv` → `None` at end of stream, `HandshakeError` on a bad seal / order |
| `read_token(explicit, cfg, root)` | `--token` → `$WILDFIRE_FLEET_TOKEN` → `<root>/.fleet-token` |
| `HandshakeError` | any refusal |
| `_closing_on_error` | closes reader + socket when a handshake fails (the buffered reader would keep the socket open) |

## Interfaces
Handshake lines: `hello {proto, role, name, nonce}` → `challenge {proto, name, nonce, proof}` → `auth {proof}`.
`proof_hub = HMAC(token, "hub|" + nonce_s + "|" + nonce_h)`, `proof_sentry = HMAC(token, "sentry|" + nonce_h + "|" + nonce_s)`,
`key = HMAC(token, "session|" + nonce_s + "|" + nonce_h)`. Sealed frame: `{"seq": n, "body": "<json text>", "mac":
HMAC(key, direction + "|" + n + "|" + body)}`, direction `sentry` or `hub`. Bodies: see the module docstring
(`status`, `reply`, `event` up; `welcome`, `command` down).

## Diagrams
```mermaid
sequenceDiagram
  participant S as SENTRY
  participant H as WATCHTOWER
  S->>H: hello {name, nonce_s}
  H->>S: challenge {nonce_h, proof_hub}
  Note over S: proof_hub ok? else close
  S->>H: auth {proof_sentry}
  Note over H: proof_sentry ok? else close
  H->>S: welcome (seq 1, sealed)
  loop every heartbeat
    S->>H: status (seq n, sealed)
  end
  H->>S: command pause (sealed)
  S->>H: reply {ok, message} (sealed)
```
Both sides prove the token on the other's fresh nonce, so a recorded handshake is useless later.

```mermaid
flowchart TD
  F["frame received"] --> L{"length ≤ max_frame?"}
  L -- no --> X["HandshakeError: close"]
  L -- yes --> Q{"seq = last + 1?"}
  Q -- no --> X
  Q -- yes --> M{"mac matches?"}
  M -- no --> X
  M -- yes --> B["body delivered"]
```
What `Link.recv` checks, in order.

## Data and state
Per `Link`: socket, buffered reader, session key, outgoing and incoming counters, a send lock (several threads send).

## Performance
A sealed status message is ~1.3–1.6 KB (measured 2026-11-25 on the i5-13420H laptop: 1,231–1,500 bytes of status
plus the frame); HMAC-SHA256 of that costs microseconds. A handshake is 4 lines, one round trip and a half.

## Configuration
`configs/fleet.yaml` `link.max_frame_bytes` (1 MiB), `link.handshake_timeout_s` (set by the callers on the socket),
`token.env`, `token.file`.

## Tests
`tests/test_fleet_signal.py`: success, wrong token (both sides), protocol mismatch, tampered body, replay, oversized
frame, closed stream, token lookup order.

## Change recipe
New command → `COMMANDS` (interface change, `/architecture-change`) + SENTRY `handle` + LOOKOUT button (`/fleet-dev`).
Any change of the frame or handshake → bump `PROTOCOL_VERSION`.

## Known limits and next steps
No encryption (TLS would need certificates on every PC); one shared token for the whole fleet (rotate with
`--new-token --force`).
