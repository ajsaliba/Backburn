# How the 2.5D viewer works (`web/`)

**Purpose.** Replay any recorded episode as a real-looking landscape: terrain from the DEM, forests,
maquis, villages, the fire front glowing, helicopters dropping water, trucks spraying — with the clock,
wind, metrics and charts beside it. Physics computes 30 m cell averages; the viewer *draws* them (§9).

```
scripts/make_sample_episode.py ─► web/public/data/runs/index.json · runs/<id>.json.gz · maps/<map>.json
                                         │ fetch (+ native gzip DecompressionStream)
                                         ▼
App ─► Replay (diffs → full state, keyframes) ─► <Canvas>
          │                                        Director  (playhead → replay.seek, every frame)
          │ throttled frame index (10 Hz)          Environment (sun/sky from the sim clock)
          ▼                                        Terrain   (mesh + DataTexture + glow)
     Hud: timeline · metrics · chart · units       Vegetation (InstancedMesh trees/shrubs/houses)
                                                   Units · Effects · SectorGrid
```

## Why it stays smooth (60 fps target on the RTX 4050)
- **No React re-render per frame.** The playhead lives in a ref; `Director` moves it in `useFrame`. React only
  hears about the frame number 10× per second for the timeline and the side panel.
- **One texture for all fire states.** 128×128 cells = one texel each; rewritten only when the state changed.
  Burning cells are in a second texture used as the *emissive map*, and the emissive intensity flickers.
- **Instancing.** Tens of thousands of trees in ~5 draw calls. When a cell burns, only its instances are
  recoloured (ember crowns → charred trunks, crowns gone); firebreak cells lose their trees.
- **Smooth units** by interpolating positions between the 1-minute frames.

## Scale honesty
Terrain is to scale (vertical relief adjustable ×1–3). Trees (×2.2), houses and units (×3.5) are drawn larger
than life so they are visible on a 3.8 km map — stated in the UI. Off-map units (helibase 12 km away, far dip
sites) are clamped to the map edge and drawn smaller.

## Run it
```
npm --prefix web install
npm --prefix web run dev        # http://localhost:5173
npm --prefix web run build      # static site in web/dist (deployable to Netlify, no backend)
```
New episodes: `uv run python scripts/make_sample_episode.py --policy nearest --seed 8 --tile chouf_01`.

## Next steps (owner: Person B)
P1 live mode via the FastAPI WebSocket (§10.1) — `lib/data.ts` already uses the same shapes as the API ·
side-by-side RL vs baseline (two `Replay`s, one playhead) · P2 threat-map overlay (record channel 9),
wind particles, Sentinel-2 texture as the terrain `map`.

Deep links: `?run=<id>&t=<minute>&paused=1` (e.g. `?run=chouf_01_r42c82k0f_nearest_s8&t=200`).

![Viewer](figures/viewer_chouf_s8.png)
