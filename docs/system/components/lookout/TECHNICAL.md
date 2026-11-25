# LOOKOUT — technical reference

`fleet-ui/` · owner **B** · decision D228 · Vite 8 + React 18 + TypeScript 5.6 + Tailwind 4 (the versions of `web/`)
· tests `tsx --test` (like `site/`) · talks only to WATCHTOWER's HTTP API.

## Responsibilities
**Does:** render the snapshot; decide which commands are available; send commands with the `X-Fleet-UI` header;
confirm Stop; fetch and show logs.
**Does not:** hold state beyond the latest snapshot; reach training PCs directly; poll (it listens to SSE).

## Code map
| File | What |
|---|---|
| `fleet-ui/src/lib/types.ts` | mirrors `Watchtower.snapshot()` / `Sentry.status()` |
| `fleet-ui/src/lib/fleet.ts` | pure helpers: `duration`, `hours`, `ago`, `count`, `available`, `tone`, `label`, `feed`, `summary`, `pct` |
| `fleet-ui/src/lib/fleet.test.ts` | their unit tests (`npm test`) |
| `fleet-ui/src/lib/api.ts` | `useFleet()` (EventSource on `/api/events`), `sendCommand()` |
| `fleet-ui/src/App.tsx` | layout, toasts, Stop confirmation, log drawer |
| `fleet-ui/src/components/` | `HubBar`, `PcCard`, `EventFeed`, `ConfirmDialog` (native `<dialog>`), `LogDrawer` |
| `fleet-ui/src/index.css` | the "Fireline" tokens (dark default, light on `prefers-color-scheme: light`) |

## Interfaces
In: SSE `event: state` with the snapshot JSON. Out: `POST /api/pcs/<name>/command {cmd, args}` with
`Content-Type: application/json` and `X-Fleet-UI: 1`. Built output `fleet-ui/dist` (relative `base: "./"`), served by
WATCHTOWER.

## Diagrams
```mermaid
flowchart LR
  ES["EventSource /api/events"] --> SNAP["snap (React state)"]
  SNAP --> HB["HubBar: counts, addresses"]
  SNAP --> CARDS["PcCard × N"]
  SNAP --> FEED["EventFeed"]
  CARDS -->|"available(pc)"| BTN["buttons"]
  BTN -->|"stop"| CONF["ConfirmDialog"]
  BTN -->|"log"| LOG["LogDrawer → sendCommand(log)"]
  BTN -->|"pause / resume / ping"| SEND["sendCommand → toast"]
  CONF --> SEND
```
Data flows one way: snapshot in, commands out.

```mermaid
stateDiagram-v2
  [*] --> connecting
  connecting --> live: first state event
  live --> lost: stream error
  lost --> live: EventSource reconnects
```
The header dot: the browser reconnects the stream by itself.

## Data and state
React state: the latest snapshot, the stream state, the toast, the PC awaiting Stop confirmation, the PC whose log is
open, the in-flight command. The snapshot is replaced whole on every event (a few KB).

## Performance
Bundle 154.8 kB JS (50.6 kB gzip) + 18.3 kB CSS (built 2026-11-25); one SSE connection; at most 2 renders per second
(the hub's coalescing).

## Configuration
`vite.config.ts`: dev server 5174 and preview 4174 proxy `/api` to `127.0.0.1:8791`. No runtime settings.

## Tests
`npm test` (helpers), `npm run typecheck`, `npm run build`; CI job "LOOKOUT" and the smoke job (`fleet.yml`); visual
check with `scripts/fleet_demo.py`.

## Change recipe
New field → `types.ts` (optional) + `PcCard.tsx`. New button → `BUTTONS` in `PcCard.tsx` + `available()` + test.

## Known limits and next steps
No history charts (only the latest values); English only.
