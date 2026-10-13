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
          │ throttled frame index (10 Hz)          Environment (sky dome, sun, haze, stars — follow the camera)
          ▼                                        Terrain   (the window: smooth mesh + ground texture + state overlay)
     Hud: transport bar · incident card ·          World     (endless terrain chunks streamed around the camera)
          situation · chart · resource roster      Vegetation (instanced cedars/pines/oaks, maquis, houses)
                                                   Logistics (reservoir, helibase, staging, water points)
                                                   Fire (flames · smoke · fire light) · Units (tracks.ts) · Effects
                                                   SectorGrid · CameraRig (mouse/keyboard) · PostFx (bloom)
```

## Why it stays smooth (60 fps target on the RTX 4050)
- **No React re-render per frame.** The playhead lives in a ref; `Director` moves it in `useFrame`. React only
  hears about the frame number 10× per second for the timeline and the side panel.
- **One texture for all fire states.** 128×128 cells = one texel each; rewritten only when the state changed.
  Burning cells are in a second texture used as the *emissive map*, and the emissive intensity flickers.
- **Instancing.** Tens of thousands of trees in ~5 draw calls. When a cell burns, only its instances are
  recoloured (ember crowns → charred trunks, crowns gone); firebreak cells lose their trees.
- **Smooth units**: every unit's track is precomputed once per episode at 10 samples per sim-minute
  (`lib/tracks.ts`), so playback just reads two numbers and blends them — no path-finding while playing.
- **Endless world, bounded cost**: terrain chunks are built a few milliseconds per frame, nearest first, and
  dropped when far away.

## How it looks real (all visual only — the physics never sees any of it)
- **Mountains.** The 30 m DEM is interpolated with Catmull-Rom cubics (bilinear showed the grid as straight
  creases) on a mesh with 3 vertices per cell, plus ±2.5 m of fractal "micro-relief" (`lib/noise.ts`).
  `elevationAt()` in `lib/terrain.ts` is the *one* height function used by the mesh, trees, flames and units,
  so nothing floats.
- **No edge (`World.tsx`, `lib/landscape.ts`).** Outside the 3.84 km window the DEM blends over 1.8 km into
  procedural mountains (broad massifs + sharp ridges), with procedural forest, maquis, terraces, villages and
  bare karst; near the window the real land cover is dithered into it so the border doesn't show. The world is
  cut into 1.92 km chunks (the window is exactly 2×2 of them); chunks within 15 km of where the camera looks are
  built on demand (fine + forest clumps within 4.5 km, coarse beyond) and the haze hides where they stop. Sky,
  stars and the sun's shadow box travel with the camera. **Only the window is simulated** — the rest is context.
- **Ground.** A 1024² texture built once per map: land-cover colour with noise-shifted borders (no 30 m
  squares), fractal mottling, darker forest floor, and bare limestone where the slope is > ~25°.
  Fire states live in a separate 128² texture; a few lines of GLSL added to the standard material
  (`onBeforeCompile`) mix them on top while keeping the ground's grain (so burned slopes look like ash).
- **Trees & villages.** Cedar of Lebanon (flat tiers) in the cedar zone (value weight 50 or > 1500 m),
  otherwise umbrella pines and round oaks; crowns are noise-displaced spheres so they look organic.
  Houses use a canvas-drawn facade (windows, shutters); ~65 % flat concrete roofs, ~35 % red tiles;
  windows light up after sunset.
- **Fire.** `Fire.tsx`: 4 flame quads per burning cell. The vertex shader turns each quad to face the camera
  around the vertical axis and leans the tip downwind (`uWind`, from the episode wind); the fragment shader
  draws a teardrop with upward-scrolling noise and a red→orange→yellow→white ramp. Additive blending makes
  them glow. Flame height depends on fuel (forest crown fire 26 m, grass 6 m). Smoke = a fixed pool of 420
  soft puffs born over burning cells that rise, drift with the wind, grow and fade (lit orange from below at
  night). An orange point light at the fire centre lights the surroundings.
- **Sky.** A gradient sky dome + sun glow (`Environment.tsx`), day → dusk → night with the sim clock, stars at
  night, fog the same colour as the horizon. (drei's physical `<Sky>` was too bright for the bloom pass.)
- **Bloom** (`PostFx.tsx`, toggle "glow"): pixels brighter than 1.0 (flames, embers, sirens, lit windows)
  bleed light, like a camera sees fire. Uses three.js's own `UnrealBloomPass`, no extra package.

## How the units move (`lib/tracks.ts`)
The episode has one position per unit per sim-minute — a helicopter moves 2 km between two samples. The viewer
turns that into believable motion, precomputed once per episode (so scrubbing backwards shows the same thing):
- **Fire engines** drive between samples with the **same routing rules as the simulator** (`src/units/pathing.py`
  mirrored: no water, no cliffs > 35 %, no village cores, no burning cells, slow in forest), then the zig-zag
  grid path is straightened wherever the straight line is drivable. The truck tilts with the slope it is on.
- **Aircraft** follow a centripetal Catmull-Rom curve through the samples (no loops or overshoot), turn at a
  limited rate, **bank** into turns (tan bank = speed × turn rate / g) and pitch nose-down with speed.
- **Altitude** (aircraft): at least the terrain of the next 30 s + a clearance, cruise 150 m (drones 90 m) above
  ground, and **above the smoke column** — burning cells within 150 m raise the floor to the highest burning
  ground + 110 m (drones 70 m), so a fire high on a slope pushes the aircraft higher. For a water drop the
  helicopter descends to 35 m above the target; while filling it hovers 18 m over the reservoir with the bucket
  in the water; at the helibase and at night it sits on the pad with the rotor stopped. Climbs and descents are
  rate-limited (7.5 / 6 m/s), and a backward pass starts climbs early enough to clear the next ridge.
All of these heights are viewer assumptions (the physics has no altitude) — listed in `assumptions.md`.

## Water sources and bases (`Logistics.tsx`)
- **Reservoir** — the dip site the helicopters fill from (usually several km outside the window): a lake in a
  basin carved into the terrain, with ripples while a helicopter is filling.
- **Helibase** — apron, two helipads, hangar, fuel tanks, windsock: take-off, refuelling, night parking.
- **Staging / ICP** — command tent and gravel pad where engines and drones wait (drone battery swaps).
- **Water points** — blue tanks with a ring marker where engines refill: hydrants at the edge of each village
  and at lake shores (the simulator puts them on a cell a truck can reach).
The camera toolbar has "Helibase" and "Reservoir" buttons to fly there.

## Seeing the units
Real sizes (17 m helicopter, 1.5 m drone) vanish on a 3.8 km map, so each unit is scaled to stay at least
24–46 px on screen (`MIN_PIXELS` in `Units.tsx`); zoom in and it shrinks back to ~1.6× real size. Every unit
has a coloured ring on the ground below it, and aircraft a thin line down to it (height above ground).
Units of the same type often share exactly the same position (same base, same order) — they are then drawn
side by side (`SPREAD_M`, like a wingman / the next parking spot) with stacked labels; the physics positions are
unchanged. Off-map units (helibase, reservoir) are drawn where they really are. Labels show the order and the one
number that matters (litres for engines, height above ground for aircraft). Fire engines show their
4 firefighters (digging/spraying) in front of the truck while `working`; drones show a camera cone while
scanning; helicopters have rotors that spool down on the ground and a Bambi bucket that is stowed on the pad.

## Navigating with the mouse
| Input | Action |
|---|---|
| left-drag | pan across the map |
| right-drag | rotate / tilt |
| mouse wheel | zoom towards the point under the cursor |
| double-click terrain | fly there and zoom in |
| click a unit | camera follows it (Esc or dragging releases) |
| W A S D / arrows · Q E · R F · Shift | move · turn · zoom · faster |
| toolbar: overview · fire · helibase · reservoir · north-up | preset views (the compass needle shows the camera heading) |
| roster card in the side panel | follow that unit |
| Space · `,` `.` · H | play/pause · step one sim-minute · help |

Hovering the terrain shows the cell under the cursor (row/col, elevation, land cover, fire state, value).
`CameraRig.tsx` wraps drei's `MapControls` (pan/rotate/zoom-to-cursor with damping) and adds the keyboard,
smooth fly-to, follow, and keeps the camera ≥ 12 m above the ground. Requests (fly-to, follow, presets) go
through a tiny shared "mailbox" object (`lib/camera.ts`), so clicking never re-renders React.

## Interface
Top bar: episode picker, policy, map, **Display** menu (layers, relief) and Help. Over the 3D view: incident card
(local time, day/night, time since ignition, fuel moisture, wind compass), camera toolbar, legend, cursor
readout and a "Following …" chip. Side panel: situation (burned, value lost, water, flight time, each with the
last-10-minutes trend; active/out status), damage chart, and the resource roster (status, order, tank level;
click to follow). Bottom: transport bar with restart / step / play, a scrubbable timeline (night shaded, water
drops and crews caught as ticks, hover for the time) and the playback speed. Deep links for demos:
`?run=<id>&t=<min>&paused=1&view=fire|helibase|reservoir&follow=heli_1`.

## Scale honesty
Terrain is to scale horizontally (vertical relief adjustable ×1–3; the ±2.5 m micro-relief is decorative).
Trees (×1.7), houses and flames are drawn larger than life; units have a minimum on-screen size and are
offset when they overlap — stated in the UI.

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

Deep links: `?run=<id>&t=<minute>&paused=1&view=fire` (e.g. `?run=chouf_01_r42c82k0f_nearest_s8&t=150&view=fire`).

![Viewer](figures/viewer_chouf_s8.png)
