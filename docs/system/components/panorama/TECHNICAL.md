# PANORAMA — technical reference

`web/` (Vite 8.3.4 · React 18.3.1 · TypeScript · Tailwind 4 · three 0.169 · @react-three/fiber 8.17.10 · drei) ·
owner **B** · decisions D59/D98 (draws only Python's paths), D108/D109 (episode v2), D122, D124 (live), D141–D145
(design), D174–D202 (visual phase V1–V6b: truth view, terrain, motion, fire look, HUD, live setup, performance, forest
palette, console sizes), D205 (V7 "Fireline" look) · checked against `feat/viewer-v1-v6b` on 2026-11-17. Deep dive with screenshots:
[`docs/how-viewer-works.md`](../../../how-viewer-works.md), rules in `web/CLAUDE.md`.

## Responsibilities
**Does:** load episode + map files (gzip via `DecompressionStream`) or a live SSE stream; rebuild the full cell state
from sparse diffs (keyframes for fast scrubbing); render terrain, vegetation, fire, units, effects; HUD, charts,
camera; quality presets; the raw truth view (`?truthraw=1`, one square per cell, D174) and the probes the truth / draw /
scene / spread checks read (`window.__viewer`, `window.__truth`); the live setup view (click the ignition, wind, hour,
commander, D197).
**Does not:** simulate, route units or guess positions (D98); mirror contract v2 (its `contract.ts` stays v1; it
reads episode v2 fields directly).

## Code map
| Path | Role |
|---|---|
| `web/src/lib/data.ts` · `episode.ts` | fetch index, episode and map files; types of format v2 |
| `web/src/lib/replay.ts` · `frameSource.ts` | `Replay` (diffs → state, keyframes, fire timing); `FrameSource` seam (replay / live) |
| `web/src/lib/live.ts` | live mode client (`EventSource` to BEACON) |
| `web/src/lib/brain.ts` · `components/BrainPanel.tsx` · `components/BrainOverlay.tsx` · big view + help (D242): `components/BrainPage.tsx` · `components/BrainHelp.tsx` · `lib/brainHelp.ts` · `lib/brainLink.ts` | Brain mode (D241): reads `public/data/brain/` (the trained commander's brain trace, written by COMMANDER); panel with four views (Decision · Network · Critic · Training) in step with the playhead; 3D drape of the explained unit's sector probabilities + every unit's order arc; camera view shifted beside the panel |
| `web/src/lib/fireTiming.ts` | ignite / out minutes per cell → half-float texture |
| `web/src/lib/terrain.ts` · `landscape.ts` · `noise.ts` | the one height function; endless procedural surroundings |
| `web/src/components/*` | `Scene`, `Director` (playhead in `useFrame`), `Terrain`, `World`, `Vegetation`, `Fire`, `Units`, `UnitModels`, `Roads`, `Logistics`, `Hud`, `Analysis`, `CameraRig`, `PostFx`, … |
| `web/src/contract.ts` | v1 mirror: owned by PACT, read here (frozen; `check_contract_sync.py`) |
| `web/src/components/Shell.tsx` · `Hud.tsx` · `lib/consoleSize.ts` | the HUD around the map: console in three sizes (Rail 72 · Panel 360 · Large 600 px, never hidden, keys `[` `]`, D202), status cards, transport bar + typed event timeline (D196), charts drawer |
| `web/src/components/TruthView.tsx` · `lib/layers.ts` · `lib/probe.ts` | truth view and layers (D174, D175); `window.__viewer` (seek, drawn unit positions, cell classes) for the checks |
| `web/src/components/RenderPump.tsx` · `lib/treeChunks.ts` · `lib/shadowCache.ts` | lossless performance (D199): render on demand when paused and idle, tree chunks with culling, cached sun shadows |
| `web/src/components/LiveBar.tsx` · `IgnitionMarker.tsx` | live start form and setup view (D197); tile list from `public/data/tiles.json` (D189) |
| `web/src/lib/unitAssets.ts` · `helibase.ts` · `public/models/` | vetted GLB unit and helibase models (D192, credits in `web/ASSETS.md`) |
| `web/src/tokens.css` | the one design-token file: "Fireline" palette (char, ash, Nomex yellow, ember), dark and light (D179, D205; forest palette D200 before) |
| `web/scripts/` | checks and pictures: `truth-check.mjs`, `draw-check.mjs`, `scene-check.mjs`, `spread-check.mjs`, `fps-table.mjs`, `live-check.mjs`, `quick-shot.mjs`, `burst-shot.mjs`, `site-shots.mjs`, `site-hero-video.mjs` |
| `web/tests/` | Playwright: smoke, direction, format-v2; `web/tests/ci/` integration (CI config `playwright.ci.config.ts`) |

## Interfaces
Static files under `web/public/data/`: `runs/index.json`, `runs/<run_id>.json.gz`, `maps/<map_id>.json` (CHRONICLE);
live: BEACON routes via the Vite `/api` proxy. URL deep links (`?live=1&tile=…&ign=…&wind=…`, `?t=…&paused=1&view=…&follow=…`, `?truthraw=1`, `?console=rail|panel|large`,
`?theme=light`, `?quality=low|medium|high`). Tile names come from `public/data/tiles.json` (ATLAS's `scripts/tile_profiles.py`,
train + val only). Probes for scripts: `window.__viewer` (every build), extra debug calls only in dev builds (`lib/debug.ts`, D192).

## Diagrams
```mermaid
flowchart TB
  F["runs/&lt;id&gt;.json.gz + maps/&lt;map&gt;.json"] --> D["lib/data.ts (fetch + gunzip)"]
  L["BEACON SSE frames"] --> LV["lib/live.ts"]
  D --> R["Replay (diffs → state, keyframes, fire timing)"]
  LV --> R
  R --> DIR["Director (playhead ref, useFrame)"]
  DIR --> SC["Scene: Terrain · World · Vegetation · Fire · Units · Effects"]
  DIR -->|"10 Hz frame index"| HUD["Hud · Analysis · charts"]
```
Per-frame data stays in refs and `useFrame`; React only hears the frame number ten times a second.

```mermaid
classDiagram
  class FrameSource {
    <<interface>>
    +length: number
    +complete: boolean
    +seek(position) bool
  }
  class Replay {
    +state: Uint8Array
    +keyframes
    +fireTiming
    +seek(position) bool
  }
  FrameSource <|.. Replay
  Replay <-- Director : drives
  Replay <-- LiveEpisode : rebuilt as frames arrive
```
Recorded and live episodes go through the same `Replay`, so every scene component works for both.

## Data and state
Episode state (cell states, keyframes, fire-timing texture, unit tracks) per opened episode; GPU textures and
instanced meshes.

## Performance
V6b final check, RTX 4050 laptop, 2026-11-16 (Chouf nearest, fire view, `node scripts/fps-table.mjs`): Low 89 · Medium 88 ·
High 35 FPS (`docs/audit/viewer/v6b/REPORT.md`). Older: 152 FPS on High before the visual phase (2026-10-15). `?perf=1`
overlay. Headless CI uses SwiftShader (software WebGL) on a 2-vCPU runner: a few frames per second at best, so CI checks
only prove the viewer loads, plays and draws what was recorded; they never measure speed.

## Configuration
Quality presets Low / Med / High; deep-link parameters.

## Tests
`npm --prefix web run build`; Playwright `web/tests/*.spec.ts` (`PW_CHANNEL=chrome` on this laptop);
`.github/workflows/integration.yml`: `viewer` job (build → headless browser plays a committed episode, `web/tests/ci/`)
and `viewer-truth` job (simulator replays the committed episodes → `truth-check.mjs` compares cells and units, D193).
Local checks after a drawing change (rules in `web/CLAUDE.md`): truth check, draw check, scene check, spread check.

## Change recipe
Episode field change → PACT + CHRONICLE + `lib/episode.ts`; UI change → `docs/how-viewer-works.md` + screenshots
(`/viewer-dev`, `/docs-sync`); a change to how cells or units are drawn → run the truth check (100 % of cells, units within
one cell); a new model file → `web/ASSETS.md` row (D192); colours only from `web/src/tokens.css`.

## Brain mode (D241)
`B` (or the top bar's **Side Brain** button, D243) opens it on an episode played by the trained commander that has a brain trace
(`brain/index.json`). The panel follows the playhead: the decision in force is the last one at or before the frame's
minute (`decisionAt`); `<` / `>` step one decision; "Stop at each decision" pauses on every new one. Truth first: the
panel only draws the trace's numbers, and `traceMatches` compares every traced order with the episode's own
`decision` log (chip "✓ N orders match the episode"). `BrainOverlay` rebuilds its drape colours and arcs only when the
decision or the explained unit changes; `camera.setViewOffset` moves the view left by half the panel. Mode names of the
v2 types live in `lib/brain.ts` `TRACE_MODES` because `contract.ts` mirrors the v1 window; the match check catches a drift.

**Side Brain / Big view Brain (D243).** `BrainPanel` has two layouts: the dock (`brain-side` frame + `brain-side-band`,
App caps the status strip at `100% − console − --brain-w`) and the page dashboard on `.brain-dashboard` (BrainPage):
header `glass`, `KeyFigures` (six `card`s), timeline `glass`, a vertical `brain-nav` menu and `glass` boxes (`PageMode`
context in `Section`).

**Big view and help (D242).** `main.tsx` renders `BrainPage` instead of `App` for `?brain=page`: it loads runs/index,
the episode, the map and the trace itself and renders `BrainPanel variant="page"` (no 3D scene). Sync with a simulator
tab: `lib/brainLink.ts`, one `BroadcastChannel` (`wildfire-brain-link`); App sends `sim` (run, position, playing, speed)
every 200 ms while it shows an episode with a trace; the big view mirrors it, and sends `cmd` (position / playing) and
`slot` (the unit explained, App passes it as `followSlot`). No message for 1.5 s = not linked: the big view runs its own
`requestAnimationFrame` playhead. Help: `components/BrainHelp.tsx` (ⓘ `InfoButton` + `Explainer`, `ExplainAll`
context, `Glossary`, `Tour`) with the words in `lib/brainHelp.ts`; tour seen and Explain all are remembered in
`localStorage` (guarded, a convenience only). `web/scripts/brain-shots.mjs` marks the tour seen before its shots.

## Known limits and next steps
The visual phase (V1–V6b, `docs/audit/viewer/VIEWER_PLAN_2026-11-14.md`) is done; reports and screenshots per step in
`docs/audit/viewer/`. Open: missing episode data is listed in `docs/audit/viewer/DATA_REQUESTS.md` (the viewer shows
"no data" instead of guessing). Software-WebGL CI is slow, so the CI truth check covers a sample of frames (see
`docs/how-ci-works.md`).
