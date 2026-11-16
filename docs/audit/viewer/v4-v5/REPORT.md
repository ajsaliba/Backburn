# Viewer V4 + V5 — fire look, HUD pass, live mode (2026-11-16)

Branch `viewer/v4-v5` (from `viewer/v3-motion`). Decisions D195, D196, D197 (proposed, PROJECT.md §16).

## Block 1 — fire look (D195)

| What | How |
|---|---|
| No cell squares | Every per-cell state the terrain draws (burned, burning now, wet / put out / scraped) is a smooth field: quadratic B-spline over the 3×3 cells around a point, looked up at a noise-warped point, cut at 0.5 with an anti-aliased edge. A cell's core (0.2 cell around its centre) shows exactly its recorded state. |
| Heat band | Behind the front: yellow-orange → orange-red → deep red → black char → grey ash (white ash where shrubs / trees burned), cooling by fuel, crawling in real time, glow only on cells still burning. |
| Flames | By fuel: low dense line in grass, medium in shrub, crown flames on the drawn trees in forest; four-octave turbulent flame shader. |
| Embers, smoke, steam | GPU sparks from flames and crowns drifting with the recorded wind; ≤ 5 smoke plumes born above the front; steam where water meets fire, glow quenched under water. |
| Helicopter speed | Trapezoid timing inside a minute (was cubic Hermite): drawn p90 120–129 km/h (simulator 120). Peaks of ~296 km/h remain in drop minutes, where the episode records ~1,900 m of flight plus the 0.5 min hover. |

![day](fire-day.jpg) ![night](fire-night.jpg) ![water on fire](water.jpg)

## Block 2 — HUD pass (D196)

Status strip over the map: clock with ▶ speed / paused, wind (km/h first, arrow), burned ha and value lost with their 10-minute change, units by type (out / total). Typed event timeline (crew caught / escape, spot fire, put out, drop) with a hover readout. Console panel closed by default below 1500 px.

![1600×900](hud-1600.jpg) ![1280×720](hud-1280.jpg)

## Block 3 — live mode (D197)

Live → map, commander, seed, hour → **Open the map**: the real window the simulator will use (frame 0, nothing simulated), free camera; click to place the ignition (unburnable cells refused), wind km/h + direction, **Start the fire**. During the run: **Shift the wind now** (the simulator's own scheduled shift, recorded as a `wind_shift` event), playback speed sent to the simulator, "computing the next minutes…" when playback catches up. Server changes in `src/server/live.py` only, no physics change; `tests/test_live_overrides.py` (2 passed).

![setup](live-setup.jpg) ![running](live-running.jpg)

## Final check (once, at the end; RTX 4050 laptop)

| Check | Result |
|---|---|
| Truth check, all 11 episodes × 20 frames | PASS (100 % cells, units within one cell) |
| Draw check, all 11 episodes | 0 cells wrong (burn, glow, overlay), drops and sprays 0 wrong |
| Console errors | 0 |
| FPS (Chouf nearest, T+1:40, fire view) | Low 74 · Medium 54 · High 21 |
| Live smoke test | setup → click → start → 90 frames → wind shift applied (11 km/h from N), 0 console errors |

## Skills used

- frontend-design, impeccable: fire look direction (heat band, ash, embers), status strip, live setup panel.
- emil-design-eng, improve-animations: ember life cycle, flame turbulence, steam, marker breathing, no motion on high-frequency UI.
- animation-performance: stateless GPU embers (no per-frame CPU updates), plumes from 5 bins, AA width clamp.
- webapp-testing: the final truth / draw / fps check and the live smoke test.

## Open

- Drop-minute helicopter peaks (~296 km/h): recorded flight + hover in one minute; a timing change would move the hover across minutes.
- Live setup shows the simulator's sampled ignition cell as burning in frame 0 (recorded); the chosen one replaces it at Start.
- PPO commander in the live list once trained.
