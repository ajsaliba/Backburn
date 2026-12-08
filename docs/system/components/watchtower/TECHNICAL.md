# WATCHTOWER — technical reference

`src/fleet/watchtower/` · launchers `deploy/fleet/watchtower.{cmd,ps1,sh}` · owner **B** · decision D228 · standard
library (`socket`, `threading`, `http.server`, SSE) · may import ALMANAC and SIGNAL.

## Responsibilities
**Does:** listen for SENTRYs on `link.bind:link.port`; run the SIGNAL handshake; keep per-PC state (status, events,
replies, connection); forward commands and wait for replies; detect silent PCs; serve LOOKOUT's API and static files on
`ui.host:ui.port`; create the token (`--new-token`).
**Does not:** dial training PCs; execute anything itself; expose the UI to the LAN by default.

## Code map
| File | What |
|---|---|
| `hub.py` | `Watchtower` (public: `start`, `close`, `snapshot`, `send_command`, `link_address`, `ui_address`, `ui_dir`), `main` |
| `_http.py` | `_serve_ui(hub)`: `ThreadingHTTPServer`; routes below; CSRF / DNS-rebinding guard; static files |
| `__main__.py` | `python -m src.fleet.watchtower` |

Routes: `GET /api/health` · `GET /api/state` (snapshot) · `GET /api/events` (SSE `event: state`) ·
`POST /api/pcs/<name>/command {cmd, args}` → reply (200 ok / pending, 409 refused, 403 foreign) · `GET /*` → `fleet-ui/dist`.

## Interfaces
Snapshot: `{version, time, hub: {name, link_port, addresses, started_at, commands, offline_after_s}, pcs: [{name,
address, connected, connected_at, last_seen, connection, status, events, replies}]}`; `connection` ∈ `online offline
disconnected`; replies carry no `data` (log lines go only to the requester). `send_command(pc, cmd, args, by, wait_s=5)`
→ `{ok, id, message, data?, pending?}`.

Quiet commands (`_QUIET` = `log`, `status`, D252): read-only requests LOOKOUT sends by itself (the log tab asks for `log`
every heartbeat). Their reply still goes to the waiting request, but the hub does not print them, does not keep them in
the PC's `replies` history (50 entries, which they would otherwise fill within ~4 minutes, pushing out the admin's
pause / resume / stop answers) and does not bump the version (no snapshot push to every page).

## Diagrams
```mermaid
sequenceDiagram
  participant B as LOOKOUT (browser)
  participant H as WATCHTOWER
  participant S as SENTRY
  B->>H: GET /api/events (SSE)
  H-->>B: event state (snapshot)
  S->>H: status (every 5 s)
  H-->>B: event state (≥ 0.5 s apart)
  B->>H: POST /api/pcs/chouf/command {pause} + X-Fleet-UI
  H->>S: command {id, pause, by: admin-1}
  S-->>H: reply {id, ok, "paused (14 processes suspended)"}
  H-->>B: 200 {ok, message}
  S->>H: status (state paused)
  H-->>B: event state
```
One command from button to training PC and back.

```mermaid
flowchart TD
  A["accept thread"] -->|"per connection"| P["PC thread: handshake, recv loop"]
  P --> ST[("_pcs + _version<br/>one lock + condition")]
  T["tick thread (1 s): silent PCs"] --> ST
  HTTP["HTTP thread per request"] -->|"snapshot / send_command"| ST
  ST -->|"notify_all on change"| SSE["SSE handlers"]
```
Every change bumps one version number; the streams wait on it instead of polling.

## Data and state
`_pcs` (name → status, events deque, replies deque, address, timestamps), `_links` (name → live `Link`), `_waiting`
(command id → event + reply slot), `_version`. A PC that connects again under the same name replaces its old link.
`replies` holds only the admin's commands (`ping pause resume stop`), never the quiet reads.

## Performance
Measured 2026-11-25 on the i5-13420H laptop: snapshot of 3 PCs 6.0 KB; ping through the HTTP API median 1.6 ms (p95
2.4 ms); pause round trip 22–23 ms; hub + three SENTRYs ~0.3 % of one core. SSE pushes are coalesced to at most one
per `push_min_interval_s` (0.5 s), so N PCs × one heartbeat per 5 s never floods the browser.

## Configuration
`configs/fleet.yaml`: `link.port` 8790, `link.bind` 0.0.0.0, `link.handshake_timeout_s` 10, `ui.host` 127.0.0.1,
`ui.port` 8791, `ui.static_dir`, `ui.push_min_interval_s` 0.5, `ui.keepalive_s` 15, `hub.offline_after_s` 20,
`hub.history` 50. CLI `--name --port --ui-port --ui-host --token --new-token --force`.

## Tests
`tests/test_fleet_watchtower.py`: pause / resume / log / stop through the API, foreign requests (no header, foreign
Origin, rebound Host), wrong-token PC never listed, one PC to two hubs, disconnect + reconnect, offline rule, SSE and
static files, both command lines as separate processes. CI smoke: `scripts/fleet_demo.py` + curl.

## Change recipe
New route → `_http.py` + `fleet-ui/src/lib/api.ts`. New per-PC field → `_register` / `_on_message` + `types.ts`.

## Known limits and next steps
One token for the fleet, no per-admin accounts; LOOKOUT's state lives in memory (a hub restart forgets the history;
the PCs reconnect within 30 s).
