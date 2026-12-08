# BEACON — technical reference

`src/server/live.py` · owner **B** · decisions D124 (live mode), D122 (episode format v2) · standard library only
(`http.server` + Server-Sent Events) · checked against `perf/system-design-pass` on 2026-11-11.

## Responsibilities
**Does:** HTTP API for one live session; run `WildfireEnv(record=True)` step by step with a DOCTRINE policy; stream
frames (complete ones only) as SSE; pacing; pause / resume / speed.
**Does not:** serve the viewer's static files (Vite / nginx do); run several sessions; train.

## Code map
| Route | Contract |
|---|---|
| `GET /api/health` | `{"ok": true}` |
| `POST /api/live {tile, policy, seed, fleet, speed, hour, ignition, wind, paused}` | → `{session_id, run_id, map_id}`; replaces the previous session. `ignition` [row, col] + `wind` {speed m/s, dir} rebuild the sampled scenario (D197); `paused` = setup view |
| `GET /api/live/<id>/first` | frame 0 as `env.reset` recorded it, with the header (the setup view, D197) |
| `GET /api/live/<id>/map` | the window's map file (CHRONICLE `map_file(env)`) |
| `GET /api/live/<id>/events` | SSE: `header` once → `frames` (one decision = 5 frames, paced) → `ending` once |
| `POST /api/live/<id>/cmd {"cmd": "pause"\|"resume"\|"speed", "value"}` | `{"ok": true}`; speed clipped to [0.1, MAX_SPEED] |
| `POST /api/live/<id>/cmd {"cmd": "wind", "speed", "dir"}` | a wind shift next sim-minute via `Scenario.wind_shift` (recorded `wind_shift` event, D197) |
| `POST /api/live/<id>/close` | the viewer left (reload, another map, tab closed): the session stops at once; an old id never stops a newer session (D198) |
| `GET /api/live/<id>/events?from=<n>` | reconnect: only frames after the `n` the viewer holds; a newer stream of the session takes over from an older one (D198) |

## Interfaces
Frames are episode-format-v2 frames (CHRONICLE). A frame is sent once complete: the decision minute's frame gets its
`decision` when the next step starts and its reasons after that step's first minute. The viewer side is
`web/src/lib/live.ts` (`EventSource`), proxied by Vite (`/api` → port 8765).

## Diagrams
```mermaid
sequenceDiagram
  participant B as Browser (PANORAMA live.ts)
  participant S as BEACON (ThreadingHTTPServer)
  participant E as ARENA (record=True)
  participant P as DOCTRINE policy
  B->>S: POST /api/live {tile, policy, seed, speed}
  S->>E: reset(seed, tile)
  S-->>B: {session_id, run_id, map_id}
  B->>S: GET /map
  S-->>B: map file
  B->>S: GET /events (EventSource)
  S-->>B: event header
  loop until ending
    S->>P: policy(obs, mask)
    S->>E: step(action)
    S-->>B: event frames [5 frames], then sleep(5 / speed)
    opt user command
      B->>S: POST /cmd pause | resume | speed
    end
  end
  S-->>B: event ending, stream closes
```
The live stream reuses the episode format, so the viewer's replay engine draws it unchanged.

```mermaid
stateDiagram-v2
  [*] --> Created: POST /api/live
  Created --> Streaming: GET /events
  Streaming --> Paused: cmd pause
  Paused --> Streaming: cmd resume
  Streaming --> Ended: episode ends
  Created --> Replaced: new POST /api/live
  Streaming --> Replaced: new POST /api/live
  Ended --> [*]
  Replaced --> [*]
```
Session life: one at a time.

## Data and state
One session object: env, policy, rng, last obs, frame queue, speed, paused flag.

## Performance
Bounded by ARENA (~50–150 ms per decision at W 192 on the i7-13650HX); default speed 2 sim-minutes per second needs
only one decision every 2.5 s, so the stream is paced, not compute-bound.

## Configuration
CLI `--port` (default 8765); request fields. Test tiles are refused (same split rule as CHRONICLE's demo script). The `tile` field must be a plain id
(`[A-Za-z0-9_-]+`) of a tile that exists in `MAPS_DIR`, else 400 "unknown tile" (`_tile_dir`, D251): the server answers any
page in the browser, so a request must never make it read outside the tile catalogue.

## Tests
`tests/test_live.py`.

## Change recipe
New command → server route + `web/src/lib/live.ts` + `docs/how-viewer-works.md`; new frame field → PACT `EPISODE_*`
(`/contract-change`).

## Known limits and next steps
Trained commanders (D245, 2026-12-07): `_TRAINED` in `live.py` maps the names `U1b` and `lab_ppo` to their model files,
played through the registry's `ppo:` loader (loaded once per process, CPU). A request still sends a name, never a path.
L1, the final commander, stays replay-only: it plans on copies of the simulator (~2 s per decision, three models).
One session only.
