# LOOKOUT — technical reference

`fleet-ui/` · owner **B** · decisions D228 (FLEETWATCH), D229 (budget strip shows pause-aware time) · Vite 8 + React 18 +
TypeScript 5.6 + Tailwind 4 (the versions of `web/`) · tests `tsx --test` (like `site/`) · talks only to WATCHTOWER's
HTTP API · no extra runtime dependency (icons are inline SVG).

## Responsibilities
**Does:** render the snapshot as a master-detail console; decide which commands are available; send commands with the
`X-Fleet-UI` header; confirm Stop by the PC's name; fetch and refresh the log; keep a 10-minute sparkline history per
PC in the browser; theme choice.
**Does not:** reach training PCs directly; poll the state (it listens to SSE); store anything server-side.

## Code map
| File | What |
|---|---|
| `fleet-ui/src/lib/types.ts` | mirrors `Watchtower.snapshot()` / `Sentry.status()` (optional fields for older SENTRYs) |
| `fleet-ui/src/lib/fleet.ts` | pure helpers: `duration`, `hours`, `ago`, `count`, `available`, `tone`, `label`, `feed`, `summary`, `pct`, `evalVsNearest` |
| `fleet-ui/src/lib/budget.ts` | `budgetView(status)`: used / paused / left / plan needs / share of the plan the budget reaches |
| `fleet-ui/src/lib/history.ts` | `addSnapshot` (one sample per new heartbeat, 120 kept), `sparkPoints` |
| `fleet-ui/src/lib/fleet.test.ts` | unit tests of the three pure modules (`npm test`) |
| `fleet-ui/src/lib/api.ts` | `useFleet()` (EventSource + history), `sendCommand()`, `useNow()`, `useTheme()` |
| `fleet-ui/src/App.tsx` | layout, selection (`#pc=` in the address), toasts, Stop flow, getting-started screen |
| `fleet-ui/src/components/` | `TopBar`, `FleetList`, `PcDetail` (header, commands, tabs, overview), `BudgetStrip`, `Metrics` (`StageBar`, `Metric`, `Meter`), `LogView`, `EventList`, `StopDialog`, `icons` |
| `fleet-ui/src/index.css` | the "Fireline" tokens; dark default, light on `prefers-color-scheme` or `[data-theme]` |

## Interfaces
In: SSE `event: state` with the snapshot JSON. Out: `POST /api/pcs/<name>/command {cmd, args}` with
`Content-Type: application/json` and `X-Fleet-UI: 1` (pause, resume, stop, ping; log with `{lines: 200}` every 5 s
while the log tab is open). Status fields used beyond D228: `run.budget_h`, `run.stages`, `run.paused_h`,
`paused_since`, `budget_paused` (SENTRY, D229). Built output `fleet-ui/dist` (relative `base: "./"`), served by WATCHTOWER.

## Diagrams
```mermaid
flowchart LR
  ES["EventSource /api/events"] --> SNAP["snap"]
  ES --> HIST["history (addSnapshot)"]
  SNAP --> TOP["TopBar: counts, live state, theme"]
  SNAP --> LIST["FleetList (listbox, ↑ ↓)"]
  SNAP --> DET["PcDetail"]
  HIST --> DET
  DET --> BS["BudgetStrip (budgetView)"]
  DET --> TABS["Overview · Training log · Events"]
  DET -->|"pause / resume / ping"| SEND["sendCommand → toast"]
  DET -->|"stop"| STOP["StopDialog (type the name)"] --> SEND
  TABS -->|"log every 5 s"| SEND
```
Data flows one way: snapshot in, commands out.

```mermaid
stateDiagram-v2
  [*] --> connecting
  connecting --> live: first state event
  live --> lost: stream error (red banner)
  lost --> live: EventSource reconnects
```
The live-link indicator in the top bar.

## Data and state
React state: the latest snapshot, the sparkline history (per PC, last 120 heartbeats), the stream state, the selected
PC (mirrored in `location.hash`), toasts, the PC awaiting Stop confirmation, the in-flight command, the theme
(`localStorage`, wrapped in try/catch). The snapshot is replaced whole on every event (a few KB).

## Performance
Bundle 173.5 kB JS (55.9 kB gzip) + CSS ~20 kB (built 2026-11-25); one SSE connection; at most 2 renders per second
from the hub's coalescing, plus a 1-second clock tick for "last heard"; the log tab adds one small request per 5 s.

## Configuration
`vite.config.ts`: dev server 5174 and preview 4174 proxy `/api` to `127.0.0.1:8791`. No runtime settings.

## Tests
`npm test` (8 tests), `npm run typecheck`, `npm run build`; CI job "LOOKOUT" and the smoke job (`fleet.yml`); visual
check with `scripts/fleet_demo.py` (screens in `docs/FLEETWATCH_GUIDE.md`).

## Change recipe
New status field → `types.ts` (optional) + the panel in `PcDetail.tsx`. New command button → `PcDetail.tsx` toolbar +
`available()` + test. New derived number → a pure function in `lib/` + a test, never inline in a component.

## Known limits and next steps
The sparkline history lives in the page (lost on reload); English only; no per-admin accounts (the hub listens on
127.0.0.1 only).
