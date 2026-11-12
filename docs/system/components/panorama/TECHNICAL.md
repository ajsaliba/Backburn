# PANORAMA — technical reference

`web/` (Vite 8.3.4 · React 18.3.1 · TypeScript · Tailwind 4 · three 0.169 · @react-three/fiber 8.17.10 · drei) ·
owner **B** · decisions D59/D98 (draws only Python's paths), D108/D109 (episode v2), D122, D124 (live), D141–D145
(design) · checked against `perf/system-design-pass` on 2026-11-11. Deep dive with screenshots:
[`docs/how-viewer-works.md`](../../../how-viewer-works.md), rules in `web/CLAUDE.md`.

## Responsibilities
**Does:** load episode + map files (gzip via `DecompressionStream`) or a live SSE stream; rebuild the full cell state
from sparse diffs (keyframes for fast scrubbing); render terrain, vegetation, fire, units, effects; HUD, charts,
camera; quality presets.
**Does not:** simulate, route units or guess positions (D98); mirror contract v2 (its `contract.ts` stays v1; it
reads episode v2 fields directly).

## Code map
| Path | Role |
|---|---|
| `web/src/lib/data.ts` · `episode.ts` | fetch index, episode and map files; types of format v2 |
| `web/src/lib/replay.ts` · `frameSource.ts` | `Replay` (diffs → state, keyframes, fire timing); `FrameSource` seam (replay / live) |
| `web/src/lib/live.ts` | live mode client (`EventSource` to BEACON) |
| `web/src/lib/fireTiming.ts` | ignite / out minutes per cell → half-float texture |
| `web/src/lib/terrain.ts` · `landscape.ts` · `noise.ts` | the one height function; endless procedural surroundings |
| `web/src/components/*` | `Scene`, `Director` (playhead in `useFrame`), `Terrain`, `World`, `Vegetation`, `Fire`, `Units`, `UnitModels`, `Roads`, `Logistics`, `Hud`, `Analysis`, `CameraRig`, `PostFx`, … |
| `web/src/contract.ts` | v1 mirror: owned by PACT, read here (frozen; `check_contract_sync.py`) |
| `web/tests/` | Playwright: smoke, direction, format-v2; `web/tests/ci/` integration |

## Interfaces
Static files under `web/public/data/`: `runs/index.json`, `runs/<run_id>.json.gz`, `maps/<map_id>.json` (CHRONICLE);
live: BEACON routes via the Vite `/api` proxy. URL deep links (`?live=1&tile=…`, `?t=…&paused=1&view=…&follow=…`).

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
152 FPS on High (RTX 4050), ~100 FPS (RTX 3050) (2026-10-15/16, `docs/ARCHITECTURE.md` §7); `?perf=1` overlay.

## Configuration
Quality presets Low / Med / High; deep-link parameters.

## Tests
`npm --prefix web run build`; Playwright `web/tests/*.spec.ts` (`PW_CHANNEL=chrome` on this laptop);
`.github/workflows/integration.yml` (fresh episode → build → headless browser).

## Change recipe
Episode field change → PACT + CHRONICLE + `lib/episode.ts`; UI change → `docs/how-viewer-works.md` + screenshots
(`/viewer-dev`, `/docs-sync`).

## Known limits and next steps
Batch 2 viewer work (truth toggle, terrain + roads, unit motion incl. hose, IR layer) per `BATCH2_VIEWER.md`.
