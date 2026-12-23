# LOOKOUT — technical reference

`fleet-ui/` · owner **B** · decisions D228 (FLEETWATCH), D229 (the budget strip shows pause-aware time), D252 (the
project's "Fireline" look, Help, per-PC commands, the logic fixes below) · Vite 8 + React 18 + TypeScript 5.6 +
Tailwind 4 (the versions of `web/`) · tests `tsx --test` (like `site/`) · talks only to WATCHTOWER's HTTP API · no
runtime dependency beyond React and the Inter font (icons are inline SVG).

How to read the screens: [FLEETWATCH guide](../../../FLEETWATCH_GUIDE.md). How the four FLEETWATCH components work
together: [how-fleet-works.md](../../../how-fleet-works.md).

## Responsibilities

**Does:** render WATCHTOWER's snapshot as a master-detail console; decide which commands are available; send commands
with the `X-Fleet-UI` header and show each answer as a toast (done / waiting / not done); confirm Stop by the PC's
name; fetch and refresh the training log; keep a 10-minute sparkline history per PC in the browser; first-time Help;
theme choice.
**Does not:** reach training PCs directly; poll the state (it listens to Server-Sent Events); store anything on a
server; compute anything COMMANDER or SENTRY already reports (it only derives display numbers from them).

## Architecture

### Where LOOKOUT sits

```mermaid
flowchart LR
  subgraph TPC["each training PC"]
    COMMANDER["COMMANDER\n(training)"] -->|"logs/train.jsonl"| SENTRY
    SENTRY -->|"suspends / stops"| COMMANDER
  end
  subgraph APC["admin PC"]
    WATCHTOWER["WATCHTOWER hub\nsrc/fleet/watchtower"]
    LOOKOUT["LOOKOUT page\nfleet-ui/dist in the browser"]
  end
  SENTRY <-->|"SIGNAL: TCP 8790, sealed, every 5 s"| WATCHTOWER
  WATCHTOWER -->|"SSE /api/events: snapshot per change"| LOOKOUT
  LOOKOUT -->|"POST /api/pcs/&lt;name&gt;/command"| WATCHTOWER
  WATCHTOWER -.->|"serves the built page (127.0.0.1:8791)"| LOOKOUT
```
LOOKOUT is a static single-page app. WATCHTOWER serves its built files and its API from the same origin
(127.0.0.1:8791), so there is no CORS, no login and no server code in `fleet-ui/`. In development `npm run dev` (5174)
proxies `/api` to a hub on the same PC.

### The demo build on the website (D253)

`vite build --mode demo` (the site's `npm run build:lookout`, published at `/lookout/`) makes `api.ts` set `DEMO`:
`useFleet` then ticks `DemoFleet` (`fleet-ui/src/lib/demo.ts`) once a second instead of opening `EventSource`, and `sendCommand`
asks the demo instead of `fetch`. The demo builds the same `Snapshot` shape as WATCHTOWER for the three PCs of
`scripts/fleet_demo.py` (1 s = 1 training minute, the real 72-h plan), so every component and pure helper runs
unchanged; only the I/O layer differs. A banner under the top bar says the PCs are simulated. Nothing in the demo
build can reach a hub or a training PC. The normal build is unchanged.

The demo build's page (`demoPage` in `fleet-ui/vite.config.ts`) also carries the search tags, a crawlable intro and the Inter font preload (D260), the inlined stylesheet and a per-colour-scheme preload of the dialog's contour background (D262). In both builds the Stop dialog, the Log tab and the getting-started guide (`components/GettingStarted.tsx`) are separate chunks loaded on first use (D262).

### Layers inside the page

The page has three layers, and data only flows one way through them: snapshot in at the top, commands out at the
bottom.

| Layer | Files | Rule |
|---|---|---|
| **I/O** (browser + network) | `fleet-ui/src/lib/api.ts` | The only file that touches `EventSource`, `fetch`, `localStorage`, `matchMedia` or timers. Exposes hooks (`useFleet`, `useNow`, `useTheme`) and `sendCommand`. |
| **Pure logic** (no React, no browser) | `fleet-ui/src/lib/fleet.ts`, `budget.ts`, `history.ts`, `types.ts` | Every decision about what an admin sees: formatting, which button is enabled, colours, the budget arithmetic, the sparkline geometry, how an answer is shown. Unit-tested in `fleet.test.ts` (`npm test`, 12 tests). |
| **View** (React components) | `fleet-ui/src/App.tsx`, `fleet-ui/src/components/*` | Render only. A component may hold UI state (open tab, filter text) but never computes a number that matters; that goes in `lib/` with a test. |

### Component tree

```mermaid
flowchart TB
  APP["App\nselection · toasts · busy per PC · Stop / Help dialogs · ? key"]
  APP --> TOP["TopBar\nmark · hub pill + live dot · Help · theme · fleet heat line"]
  APP --> ASIDE["aside"]
  ASIDE --> COUNTS["Count ×4\nonline · training · paused · alerts"]
  ASIDE --> LIST["FleetList\nlistbox ↑ ↓ Home End"]
  ASIDE --> FEED["EventList (showPc)\nfleet events"]
  APP --> DETAIL["PcDetail\nheader · commands · pill tabs"]
  DETAIL --> OV["Overview"]
  OV --> NOTICE["Notice\nhazard band when bad"]
  OV --> STAT["Stat ×5\nprogress · speed · stage ends in · validation · GPU"]
  OV --> BUDGET["BudgetStrip\n(Panel)"]
  OV --> STAGES["StageBar\n(Panel: Curriculum)"]
  OV --> MACHINE["Meter ×n + Field ×4\n(Panel: Machine)"]
  DETAIL --> LOG["LogView\npolls 'log' every 5 s"]
  DETAIL --> EV["EventList\nthis PC"]
  APP --> GS["GettingStarted\nno PC yet"]
  APP --> STOP["StopDialog\ntype the name"]
  APP --> HELP["HelpDialog\nfirst visit · ? · Help"]
  APP --> TOASTS["toasts\nok · pending · bad"]
```

### What happens when the admin presses Pause

```mermaid
sequenceDiagram
  participant A as Admin
  participant L as LOOKOUT (App.run)
  participant W as WATCHTOWER
  participant S as SENTRY
  A->>L: click "Pause training"
  L->>L: busy[pc] = "pause" (this PC's buttons disabled, label "Pausing…")
  L->>W: POST /api/pcs/chouf/command {cmd: pause}, X-Fleet-UI: 1
  W->>W: Host / Origin / header checks (CSRF, DNS rebinding)
  W->>S: SIGNAL {kind: command, id, cmd: pause}
  S->>S: suspend the process tree, write pause_ledger.json
  S-->>W: {kind: reply, ok, message: "paused (2 processes suspended); …"}
  S-->>W: {kind: status, state: paused} (at once, not at the next heartbeat)
  W-->>L: HTTP 200 {ok, message}  (or 200 {pending} after 5 s)
  W-->>L: SSE state: new snapshot (state paused, event added)
  L->>L: busy[pc] removed · toast (replyTone: ok) · re-render from the snapshot
```
The button's label and the toast come from the HTTP answer; everything else on the screen (the state chip, the
notice, the strip) comes from the next snapshot. The page never changes a PC's state on its own guess.

### The live stream

```mermaid
stateDiagram-v2
  [*] --> connecting
  connecting --> live: first "state" event
  live --> lost: stream error, or a snapshot that does not parse
  lost --> live: EventSource reconnects by itself, next good snapshot
```
`useFleet()` keeps one `EventSource("/api/events")`. Each `state` event carries the whole snapshot (a few KB); it
replaces the previous one and adds one sparkline sample per PC whose status time is newer (`addSnapshot`: the hub also
pushes snapshots for events and replies, which must not add samples). A snapshot that `JSON.parse` refuses switches the
indicator to "lost" instead of freezing the page silently (D252). WATCHTOWER coalesces bursts to at most 2 pushes per
second (`ui.push_min_interval_s`) and sends a keepalive comment every 15 s.

### Design system (D252)

LOOKOUT uses the viewer's V7 "Fireline" tokens (`web/src/tokens.css`, D205/D206). `fleet-ui` is a separate npm
package, so `fleet-ui/src/index.css` **copies** the token values (marked as such) instead of importing the file; the two
contour-line images are copied from `web/src/assets/`. A change to the project's palette is made in `web/` first and
then mirrored here.

| Viewer element | LOOKOUT use | Class / token |
|---|---|---|
| glass-lite surface (contour lines, warm glow, 20 px corners) | every panel, dialogs, toasts | `surface` |
| status card (sheen) | the five KPI cards | `card` + `Stat` |
| telemetry label (small capitals, tracking) | every data label | `telemetry` |
| heat line (ember → Nomex) | progress bars, budget "used", the fleet line under the top bar | `heat-fill`, `--heat` |
| hazard band | crashed / silent PC notices, the lost-hub banner, the Stop dialog | `hazard` |
| Nomex yellow main action (char with yellow text in day mode) | Pause / Resume, Got it | `btn btn-primary` |
| view-bar pill tabs | Overview · Training log · Events | `pill-tab` |
| live pulse | the hub pill's dot while live | `.live-dot` |
| section code lines ("01 / Problem", site) | Help sections | `telemetry` + accent number |

Colour meaning in LOOKOUT: yellow = interface, green = training, amber = paused / a limit near, red = needs an admin,
blue = machine load. Ember orange means fire everywhere else in the project, so LOOKOUT only uses it inside the heat
line. The theme is resolved in JS (`useTheme`): `<html data-theme>` is always `dark` or `light` (with "system"
following `prefers-color-scheme` live), so the stylesheet needs one token block per theme. Motion only on a state
change (toast and dialog rise, 220 ms) plus two signals that run by themselves (the live dot, the paused PC's breathing
dot); `prefers-reduced-motion` turns all of it off.

## Code map

| File | What |
|---|---|
| `fleet-ui/src/lib/types.ts` | mirrors `Watchtower.snapshot()` / `Sentry.status()` (optional fields for older SENTRYs); comments say which numbers are run-wide and which per stage |
| `fleet-ui/src/lib/fleet.ts` | pure helpers: `duration`, `hours`, `ago`, `count`, `available`, `tone`, `label`, `feed`, `summary`, `pct`, `evalVsNearest`, `pausedFor`, `replyTone`, `fleetProgress` |
| `fleet-ui/src/lib/budget.ts` | `budgetView(status)`: used / paused / left / rest of the plan / share of the plan the budget reaches |
| `fleet-ui/src/lib/history.ts` | `addSnapshot` (one sample per new heartbeat, 120 kept = 10 min), `sparkPoints` |
| `fleet-ui/src/lib/fleet.test.ts` | unit tests of the pure modules (`npm test`) |
| `fleet-ui/src/lib/api.ts` | `useFleet()` (EventSource + history + parse guard), `sendCommand()`, `useNow()`, `useTheme()` (resolved theme), `helpSeen()` / `markHelpSeen()`, `DEMO` (website build, D253) |
| `fleet-ui/src/lib/demo.ts` | `DemoFleet`: the website's in-browser stand-in for WATCHTOWER (D253): `tick(now)` → `Snapshot`, `command(pc, cmd)` → `CommandResult` |
| `fleet-ui/src/App.tsx` | layout, selection (`#pc=` in the address), counters, the command flow with `busy` per PC, toasts, Stop and Help dialogs, the <kbd>?</kbd> key, getting-started screen |
| `fleet-ui/src/components/TopBar.tsx` | mark, hub pill with the live dot, Help, theme radio group, fleet heat line |
| `fleet-ui/src/components/FleetList.tsx` | the listbox of PCs (↑ ↓ Home End); `DOT` / `TEXT` colour maps per tone |
| `fleet-ui/src/components/PcDetail.tsx` | header, command toolbar, pill tabs, `Overview` (notices, status cards, budget, curriculum, machine) |
| `fleet-ui/src/components/Metrics.tsx` | `Stat` (status card + sparkline), `StageBar`, `Meter`, `Panel` |
| `fleet-ui/src/components/BudgetStrip.tsx` | the 72-hour strip and its legend, the plan-does-not-fit note |
| `fleet-ui/src/components/LogView.tsx` | the training log tab (filter, follow, refresh) |
| `fleet-ui/src/components/EventList.tsx` | an event timeline (fleet or one PC) |
| `fleet-ui/src/components/StopDialog.tsx` | native `<dialog>`: hazard band, type the PC's name |
| `fleet-ui/src/components/HelpDialog.tsx` | native `<dialog>`: states, budget strip, commands, keys |
| `fleet-ui/src/components/icons.tsx` | inline stroke icons and the two-flame project mark (D255) |
| `fleet-ui/src/index.css` | the copied Fireline tokens and the component utilities (`surface`, `card`, `telemetry`, `heat-fill`, `hazard`, `hatch`, `chip`, `btn`, `pill-tab`, …) |
| `fleet-ui/src/assets/topo-*.svg` | the viewer's contour lines (decorative, not real terrain) |

## Interfaces

In: SSE `event: state` with the snapshot JSON (strict JSON: SENTRY replaces non-finite numbers by `null`, D252). Out:
`POST /api/pcs/<name>/command {cmd, args}` with `Content-Type: application/json` and `X-Fleet-UI: 1` (pause, resume,
stop, ping; `log` with `{lines: 200}` every 5 s while the log tab is open). The answer is `{ok, id, message, data?,
pending?}`; HTTP 200 for done or pending, 409 for a refusal, 403 for a foreign request.

Status fields used beyond D228: `run.budget_h`, `run.stages`, `run.paused_h`, `paused_since`, `budget_paused` (D229);
`run.stage_decisions`, `run.stage_planned`, `run.stage_eta_h` (D252). Meaning of the run numbers (SENTRY derives them
from COMMANDER's records, see SENTRY's TECHNICAL.md): `decisions` / `planned` / `percent` / `eta_h` are for the whole
run; `stage_*` for the current curriculum stage. Built output `fleet-ui/dist` (relative `base: "./"`), served by
WATCHTOWER.

## Diagrams

The architecture diagrams are above (where LOOKOUT sits, the component tree, the Pause sequence, the stream states).
How one status number travels from the training to the screen:
```mermaid
flowchart LR
  R["COMMANDER rollout record\n{decisions: 8.5 M (run-wide), planned: 19.44 M}"] --> P["SENTRY _RunWatcher\nstage_decisions = 8.5 M − finished stages\npercent, stage_eta_h, inf → null"]
  P --> H["status heartbeat (5 s)\nSIGNAL"] --> W["WATCHTOWER snapshot"] --> S["SSE → useFleet"]
  S --> C1["Stat: Progress 43.7 %"]
  S --> C2["Stat: Stage ends in (stage_eta_h)"]
  S --> C3["StageBar: full 2.7 M of 13.6 M"]
  S --> B["budgetView → BudgetStrip"]
```

## Data and state

React state, all in `App` unless noted: the latest snapshot and the sparkline history (`useFleet`), the stream state,
the selected PC (mirrored in `location.hash`), toasts, `busy` = the command in flight **per PC** (so selecting another
PC while a command waits never shows it as busy, and a second command to the same PC cannot be sent before the first
answers), the PC awaiting Stop confirmation, whether Help is open, the theme (`localStorage` `lookout-theme`), whether
Help was seen (`lookout-help-seen`); inside `PcDetail` the open tab, inside `LogView` the lines, filter and follow.
Storage access is wrapped in try/catch (private windows).

## Logic fixed by D252

| Problem | Effect | Fix |
|---|---|---|
| SENTRY read COMMANDER's `rollout.decisions` as the current stage's count, but COMMANDER logs `model.num_timesteps`, which keeps counting across stages (`reset_num_timesteps=False`), and `planned` is the whole plan | From the second stage on, progress counted the finished stages twice (could pass 100 %), the stage bar showed run-wide counts, "Stage ends in" showed the time for the whole plan. The demo wrote per-stage numbers, so it hid the bug | `_progress.py` derives the stage's count (run-wide − finished stages) and `stage_eta_h`; `fleet_demo.py` and the test now write COMMANDER's real format |
| COMMANDER logs `deadline_h = inf` when `budget.stop_at_hours` is off (`eta_h = inf` at zero speed); Python writes `Infinity` | The hub's snapshot carried `Infinity`, which `JSON.parse` refuses: LOOKOUT would freeze on its last snapshot without saying so | SENTRY replaces non-finite numbers by `null`; LOOKOUT shows a parse failure as a lost stream |
| The log tab sends `log` every 5 s | The hub printed a line per request, kept each reply in the PC's 50-entry history (pushing out the admin's real commands within ~4 min) and woke every stream | `log` and `status` are quiet in the hub (`_QUIET`): answered, not echoed, not stored, no push |
| One global `busy` | Pausing PC A and selecting PC B showed B as "Pausing…" | `busy` is per PC |
| A "sent, not answered within 5 s" reply was shown like a refusal | An admin could send the command again while the PC was acting on the first | Three-way `replyTone`: ok · pending (grey "waiting") · bad |
| The pause timer used `Date.now() − paused_since` | A clock difference between the admin PC and the training PC appeared as pause time | `pausedFor` uses the training PC's own times plus the time since its report reached the hub |

## Performance

Bundle 184 kB JS (58.7 kB gzip) + CSS 29.6 kB (7.4 kB gzip) + two 80 kB contour SVGs (28 kB gzip, cached) + the Inter
font (built 2026-12-08, Windows 11 laptop). One SSE connection; at most 2 renders per second from the hub's coalescing,
plus a 1-second clock tick for "last heard"; the log tab adds one small request per 5 s, which no longer wakes the
streams (quiet command). No per-frame work: the only animations are CSS.

## Configuration

`vite.config.ts`: dev server 5174 and preview 4174 proxy `/api` to `127.0.0.1:8791`. No runtime settings: every number
the page shows comes from the hub; the ports and intervals are in `configs/fleet.yaml`.

## Tests

`npm test` (12 tests: formatting, which commands are enabled, badge priority, the fleet feed, the budget strip and plan
fit, the sparkline history, the evaluation next to the rule, the pause timer across clocks, the three reply tones, the
fleet heat line, the website demo fleet), `npm run typecheck`, `npm run build`; Python side `tests/test_fleet_sentry.py` (run-wide records,
non-finite numbers) and `tests/test_fleet_watchtower.py` (quiet `log`); CI job "LOOKOUT" and the smoke job
(`fleet.yml`); visual check with `scripts/fleet_demo.py` (the 10 screens of the guide, taken 2026-12-08).

## Change recipe

New status field → `types.ts` (optional) + the card or panel in `PcDetail.tsx`, and SENTRY's `status()` on the other
side. New command button → `PcDetail.tsx` toolbar + `available()` + a test. New derived number → a pure function in
`lib/` + a test, never inline in a component. A read-only command LOOKOUT sends by itself → add it to the hub's
`_QUIET`. A new colour or surface → `web/src/tokens.css` first, then mirror the value in `fleet-ui/src/index.css`.

## Known limits and next steps

The sparkline history lives in the page (lost on reload); English only; no per-admin accounts (the hub listens on
127.0.0.1 only); the token values are copied from the viewer, not shared (a shared token package would remove the copy).
