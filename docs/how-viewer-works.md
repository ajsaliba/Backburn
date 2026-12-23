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
- **Two small textures for the fire.** A 128² *fire-time* texture (half floats, built once per episode) holds when
  each cell ignited and went out; the shader compares it with the clock every frame, so the front moves without
  any texture upload. A second 128² texture holds WET / FIREBREAK and is rewritten only when the state changes.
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
  Water and firebreaks live in a separate 128² texture mixed on top (`onBeforeCompile`), keeping the ground's
  grain. (The land-cover borders are still dithered 30 m cells — the 10 m WorldCover blend is V4, not done yet.)
- **Relief shading and the dry-summer palette (D128).** The ground texture also carries the *relief light* of
  every cell: how far the land around it (30, 90 and 240 m away, in four directions) rises above it. In a gully the
  surroundings are higher, so it is drawn darker (it sees less sky); on a crest they are lower, so it is lighter.
  This is ambient occlusion baked once from the DEM, instead of a screen-space pass that would draw the scene twice.
  Open ground gets scattered dark bushes (most on maquis, a few on grass), and the land-cover colours are those of
  a dry Lebanese summer: golden grass, olive maquis, pale limestone.
- **Fire history on the map (D128, `FireHistory.tsx`, Display → Fire history).** Dashed lines show where the fire
  edge was every hour (yellow early → orange late), each labelled with its clock time at the head of the fire. They
  are contour lines of the minute each cell ignited (marching squares on the recorded frames), so they are exactly
  what the simulator did. A thick orange line with arrows joins the ignition to the head of each hour (which way and
  how fast the head ran). A glowing marker shows the ignition, and "New ignition" any later start ≥ 150 m from
  every cell lit before it (spot fire or a second fire). The highest summits carry their elevation (▲ 1,289 m).
  The cursor readout gives the slope and which way it faces.
- **A fire that moves continuously (V5, `Terrain.tsx` + `lib/fireTiming.ts`).** The episode has a frame every
  sim-minute, so the viewer reads, for every cell, the minute it ignited and the minute it stopped burning (no
  file-format change). Those times go into a texture that the GPU samples **bilinearly**: between two cell centres
  the ignition time is blended, and the shader draws "burned" wherever *ignition time + a little noise < now*, with
  `now` the continuous playback time. So the front is a smooth, ragged line that creeps between cells at the simulated
  speed instead of popping 30 m squares. Since the V2 audit (2026-11-15) the blended times stay within
  `FRONT_SLACK` = 1.5 min 🔴 of the cell's own recorded minutes, so the smooth front never shows a burning cell as
  unburned for long; a cell that never burns (a wet patch that held, an unburned island) never glows; glow (flames,
  front, embers) only while the cell burns, gone ≤ 3 min after it is put out or burns out. The wet / firebreak /
  put-out overlay blends with its neighbour only in a band of 0.2 cell each side of an edge (`OVERLAY_BAND` 🔴;
  before: from centre to centre, a wet patch half a cell too wide). Per-cell squares were tried and rejected (they
  read as squares, Charbel 2026-11-15). Three looks, from the cell's age:
  **flaming** (age < its flaming time — grass 2, maquis 8, forest 20, village 30 min, mirroring
  `configs/fire.yaml burn_minutes`): bright orange glow with a yellow rim at the very front;
  **smouldering** (still BURNING after that — the physics keeps an edge cell alive while a slow front, e.g. into a
  village, is still advancing; REALISM audit A2): dark ground with scattered embers, **no tall flames**, trees
  charred; **burned**: char that fades to grey ash over two hours. Cells that never burn get a time just after
  their burned neighbours, so the burn stops at the cell edge. Worked example: a maquis cell lit at minute 40
  is flaming until 48, smoulders while its neighbour into a village is still catching, goes out at minute 95,
  and is ash-grey by about minute 160.
- **Trees & villages.** Cedar of Lebanon (flat tiers) in the cedar zone (value weight 50 or > 1500 m),
  otherwise umbrella pines and round oaks; crowns are noise-displaced spheres so they look organic.
  Houses use a canvas-drawn Lebanese facade (limestone courses, wooden door, green shutters, the arched triple
  window of the village house); ~65 % flat concrete roofs with a parapet, 1–3 black (or white) water tanks and,
  on about half, a solar water heater; ~35 % red-tile hip roofs (a ridge and four slopes, tile courses); a
  concrete balcony on each upper floor. Windows light up after sunset (D127).
- **Flames.** `Fire.tsx`: 4 flame quads per **flaming** cell (not smouldering ones). The vertex shader turns each quad to face the camera
  around the vertical axis and leans the tip downwind (`uWind`, from the episode wind); the fragment shader
  draws a teardrop with upward-scrolling noise and a red→orange→yellow→white ramp. Additive blending makes
  them glow. Flame height depends on fuel, near real size (forest 14 m, maquis 7 m, grass 2.5 m). Smoke = a fixed pool
  of 420 soft puffs born over burning cells (flaming and smouldering) that rise, drift with the wind, grow and fade (lit orange from below at
  night). An orange point light at the fire centre lights the surroundings: at night at full strength, by day at 12 %
  and within 900 m (D193; at full strength by day it tinted slopes far from the fire like scorched ground).
- **Sky.** A gradient sky dome + sun glow (`Environment.tsx`), day → dusk → night with the sim clock, stars at
  night, fog the same colour as the horizon. (drei's physical `<Sky>` was too bright for the bloom pass.)
- **Bloom** (`PostFx.tsx`, toggle "glow"): pixels brighter than 1.0 (flames, embers, sirens, lit windows)
  bleed light, like a camera sees fire. Uses three.js's own `UnrealBloomPass`, no extra package.

## How the units move (`lib/tracks.ts`)
The simulator records, for every unit and every sim-minute, the polyline it **actually moved along** in that minute
(episode format v2 `path`, Phase 4g, D122): a fire engine's road cells one after the other, a helicopter's straight
flight with its turning points (the dip site, the drop target). The viewer draws **only that** (D98): it never routes
a unit. Precomputed once per episode (so scrubbing backwards shows the same thing):
- **One path per unit, smooth speed (D111).** Each unit's recorded minute paths are joined into one polyline for the
  whole episode, and the unit's position is read exactly off it. Inside a minute the distance along the path follows a
  cubic Hermite curve whose end speeds are shared with the next minute: speed changes smoothly, the unit eases into
  every stop and out of it (speed 0 next to a still minute or where it turns back), and it still passes every
  recorded minute position. Only this timing inside the minute is the viewer's.
- **Fire engines on the drawn road (D122).** The simulator drives a truck from road cell to road cell on the
  OpenStreetMap road layer (`src/units/roaddrive.py`, D119) and records each cell it passed. The drawn ribbon is the
  same OpenStreetMap road (D101), so each recorded point is laid onto the **nearest point of a drivable road within
  22 m** (half the diagonal of a 30 m cell, 🔴); off the window, or with no road that close, it stays where it is.
  Nothing is added between the recorded points. The truck's heading is the line from its rear to its front axle on
  the path (±3 m), so it turns with the road, and it tilts with the slope it is on. The old truck router (A\* over the
  road graph, off-road legs mirroring `pathing.py`, trips spread over still minutes; D111) is deleted: it could show
  routes the simulation never drove.
- **The crew on foot (D103, D122).** While an engine's crew walks (out to cut line, along the line, back to the truck),
  the frame carries `crew = {x, y, on_foot, path}`: the viewer draws 4 firefighters walking that recorded path at
  constant speed inside the minute, then digging / spraying, while the truck waits on the road. In the minute the crew
  gets off, it rides in the truck until the truck passes the point where it got off; in the minute it boards, the walk
  back is recorded too (`on_foot: false`). `crew: null` = aboard (drawn at the truck). The old guess "an engine more
  than 15 m from a road = its crew on foot" (D109/D111) is deleted.
- **Aircraft** follow a centripetal Catmull-Rom curve through the recorded points (no loops or overshoot; a bucket
  drop's point is passed exactly), turn at a limited rate, **bank** into turns (tan bank = speed × turn rate / g), pitch nose-down with speed and tilt the
  rotor with acceleration (tan = a / g: nose down to speed up, flare nose-up to slow down).
- **Altitude** (aircraft): at least the terrain of the next 30 s + a clearance, cruise 150 m (drones 90 m) above
  ground, and **above the smoke column** — burning cells within 150 m raise the floor to the highest burning
  ground + 110 m (drones 70 m), so a fire high on a slope pushes the aircraft higher. For a water drop the
  helicopter descends to 35 m above the target; while filling it hovers 18 m over the reservoir with the bucket
  in the water; at the helibase and at night it sits on the pad with the rotor stopped. Climbs and descents are
  rate-limited (7.5 / 6 m/s), and a backward pass starts climbs early enough to clear the next ridge.
All of these heights are viewer assumptions (the physics has no altitude) — listed in `assumptions.md`.

### V3: bucket, crews, lines, alarms, the unit card (D191)
- **Bucket on its line.** A damped pendulum under the hook, integrated once per episode in sim time (so a scrub or a
  rewind shows the same swing): gravity pulls it plumb, the helicopter's acceleration makes it lag or swing ahead, and
  air drag on the bucket (½ρ·CdA·v²) makes an empty bucket trail far behind at cruise while a full one (mass from the
  recorded `water`) hangs almost plumb. During the 0.5 min drop hover it settles, and the water leaves from plumb.
- **Crews in single file.** All recorded crew walks of an engine are joined into one path. The lead firefighter is
  exactly on the record; the others follow 2.4 / 4.5 / 6.3 m behind on the same path, so they step off the truck one
  after another and close up on the lead when they walk back to board. Legs swing with the metres walked (no sliding
  feet at 16× playback, still when paused). A hand crew (~20 people) is drawn as 8 and rides its own truck, not a fire
  engine (since V3b an army cargo truck, below).
- **Hose** lies along the path the crew walked, from the back of the truck to the nozzle.
- **Fire line** (`FireLines.tsx`): a 1.2 m scraped strip in a 3 m cleared band through every cell the simulator
  recorded as cut, joined to the crew's previous and next cuts. It grows across the cell from the first minute the
  crew is recorded at the cell to the recorded minute, so at that frame the cell is complete (the overlay shows the
  FIREBREAK cell at the same frame). One mesh, one uniform: nothing is rebuilt while playing.
- **Caught**: fire shelters where the crew is, a beating red ring (steady with reduced motion), a red "CAUGHT" label.
  **Retreat** (reason `retreat` or `to_staging`): amber ring, a chevron pointing the way it drives, "RETREAT" label.
- **Target**: the recorded `target` is a ring with a cross on the ground, always for drones, and for the followed unit.
- **Unit card** (click a unit): order, status, what it is doing (the recorded reason in words, "Not recorded" when the
  file has none), speed / height or water / heading / distance to the recorded target (or "To sector"), and a strip of
  its activity over the whole episode (work, travel, refill, retreat, caught, idle, from the reason codes) with the
  playhead.

### V3b: real models, the helibase (D192)
- **Model files.** The helicopter, the firefighter, the hand crew's army truck and the helibase's decks, hangar,
  windsock, fuel bowser and floodlights are free Polyfork models (CC BY 4.0, credits and every change in
  `web/ASSETS.md`), loaded once by `lib/unitAssets.ts`. Each one is turned to face −Z like every model, scaled to the
  real thing it stands for, and repainted with vertex colours. The parts that move (rotors, wheels, the windsock)
  keep their own pivot; the rest is one mesh. The fire engine and the drone are still ours.
- **Helicopter.** The airframe ×1.13 is a Bell 212 / Huey II (12.9 m long, 4.4 m tall), the type `configs/units.yaml`
  names. The file's rotor belongs to a lighter helicopter, so the rotor alone is scaled to the real 14.6 m. Paint:
  the Lebanese Air Force's olive and sand. The bucket and its pendulum are unchanged.
- **Firefighter.** One rigged person (31 bones) with the file's Idle and Walk clips. The Walk clip is not played on
  the clock: its time is set from the metres the figure has walked along the recorded walk (1.4 m per cycle), so the
  feet never slide at 16× and a paused replay stands still. The file has no work clip, so work is a pose added on top
  in code: digging (body bent, the tool lifted slowly and chopped down, each figure out of step) when the minute's
  recorded reason is `cut_line`, holding the hose (two figures; the others wait) on `spray` / `hose`, idle otherwise.
  Engine crews keep the tan coat (Civil Defence); hand crews ride the army truck and wear olive.
- **Getting on and off.** Near its truck (7 m) each figure is drawn on the line from the tailgate (the engine's rear
  step) to its recorded point, so the crew climbs out over the back instead of walking out of the body.
- **Helibase** (`lib/helibase.ts`, `Logistics.tsx`). The simulator records every helicopter at the base point. The base
  is laid out for the wind of the episode's first minute: three 15 m decks in a row across the wind, 22 m apart (the
  rotor 14.6 m + 7.4 m), the middle one on the base point. Each helicopter has its own deck: within 80 m of the base it
  is drawn on it (≤ 22 m from its record, inside one cell), the offset fades out by 600 m, and in the last 30 m of the
  descent it turns into the wind (a pedal turn), so it lands and takes off facing the wind. Behind the row, downwind
  and out of the take-off path: the hangar, the fuel bowser and the water tank; beside it the windsock (it follows the
  recorded wind) and the weather mast; floodlights at the back corners and green edge lights around each deck glow at
  night. The access road leaves the back of the hardstand; the episode's roads stop at the window, 8–30 km away, so it
  is not joined to them (`docs/audit/viewer/DATA_REQUESTS.md` #7).
- **Debug helpers** (`?dist=`, `window.__viewer.crews()`, `.events()`, `.heliSpeeds()`) exist only in the dev server or
  a `VITE_VIEWER_DEBUG=1` build (`lib/debug.ts`).

## The land around the window (`World.tsx`, `lib/patch.ts`)
The physics only runs in the 3.84 km window, but the world has no edge. Around the window the land is procedural
(`lib/landscape.ts`) and streamed in 1.92 km chunks. Chunks near the point the camera looks at (within 2–2.4 km,
by quality preset) are drawn **exactly like the window**: the same 10 m mesh, the same ground-texture recipe at the
same 3.75 m texels, and individual cedars, pines, oaks, shrubs and houses from the same layout code. Each such
chunk takes a few hundred ms to build, so it is built a slice per frame while a cheaper version stands in. Farther
chunks keep forest clumps, then a coarse mesh, and the haze hides the far edge. Flying anywhere, the land you look
at is detailed.

## Water (`WaterFx.tsx`, reservoir shader in `Logistics.tsx`)
- **Reservoir:** wind waves (six directional deep-water waves around the episode's wind, steeper in strong wind)
  and fine ripples tilt the surface normal; the surface reflects the current sky (Fresnel: ~2 % looking down, a
  mirror at grazing angles) and the real sun's glint; below it, light is absorbed with depth (red first), so the
  shallow shore is clear over its brown bed and fades into the bank while the middle is dark teal.
- **Interactive water at the dip site (D125, `lib/waterSim.ts`):** a 160 m square of the lake around the dip point
  is a real wave simulation on the GPU (the technique of the `threejs-water` reference: a height texture updated
  every frame). It solves the wave equation ∂²h/∂t² = c²∇²(h + p/ρg) in metres and seconds, c = 2.5 m/s (the speed of
  a 4 m ripple in deep water). Two things push the water:
  - the **rotor downwash**: a hovering helicopter pushes air down with a force equal to its weight (4,500 kg × g =
    44 kN), so that force presses on the water over a disc that widens with height: 1.9 cm of dimple at a 14 m
    hover, with gusts that make the chop. The air then runs outward along the water at U = √(T / ρ_air π R²) ≈ 12 m/s;
    the shader treats it as a local wind, so the waves run outward from the rotor and spray appears above 11 m/s;
  - the **Bambi bucket**: the helicopter now hovers 12 m above the water, so the bucket really goes in (1.5 m deep).
    As it moves, the water it occupies moves with it (Archimedes): going in pushes out a ring, lifting out leaves a
    hole that refills.
  Worked example: bucket 1.5 m under, radius 0.95 m → 4.3 m³ of water pushed aside; spread over a 2 m-wide ring 5 m
  out (63 m²) that is a 7 cm wave. Where the surface gets steeper than 0.3 it breaks (white water). Waves run in real
  seconds, like the wind waves, and the patch's border absorbs them (no invisible wall).
- **Helicopter drop:** ~3,000 particles leave the Bambi bucket over 1.6 s. Most are the coherent core that falls
  almost freely (it hits the ground ~2.7 s later from 35 m); a third is mist that falls slowly and drifts with the
  wind; on the ground they splash and vanish (the wet ground is the WET overlay). The release point is upwind of the
  target, like a pilot aims, so the water lands where the sim wetted (the event records the landing point: the target
  cell centre + the simulator's aim error, σ 12 m). The helicopter **hovers over its target cell centre for
  `drop_min` = 0.5 min** (mirror of `configs/units.yaml`, not in the file yet: DATA_REQUESTS #6) and the water leaves
  at the end, as the simulator drops; in a minute it also flew in, the flying shares the rest of the minute
  (`tracks.ts` holds). A frame's drop happened during the minute before it.
- **Hose spray:** while an engine sprays, its crew has laid a hose from the truck to a nozzle near the flames, and
  a jet arcs from the **recorded nozzle** (the crew's recorded position at the end of that minute) onto the
  **recorded cell**: the elevation (−35° … 40°) and speed are solved so the core lands there with the wind the
  particles feel (≤ 2.1 m off in the draw check). Drawn in the minute the spray was recorded (before 2026-11-15: one
  minute late, and uphill jets landed at the crew's feet).
With the glow on, the scene is drawn into a 4× multisampled buffer so edges stay smooth (D125).
Every particle's flight is one formula with air drag, evaluated on the GPU. Water effects run in real seconds, so
at fast playback the helicopter has moved on while its water is still falling.

## Sensor view, ride-along, 2D map, analysis (D129–D131)
- **Sensor view (`SensorView.tsx`).** Follow a helicopter (or a drone) and its camera picture appears top right: what
  an EO/IR sensor under it sees, aimed at the centre of the sector it was ordered to. The scene is drawn a second
  time from that camera into a small off-screen picture every 4th frame and pasted into the corner; map symbols
  (icons, rings, routes, annotations) are on a render layer that camera does not see. **IR** maps brightness to the
  "ironbow" thermal palette, so flames are white-hot: an approximation from the visible picture, not a heat model
  (smouldering ground, dark in the picture, shows cool). The HUD gives height, ground speed, heading, the ordered
  sector and the range to it, all from the recorded track.
- **Ride along.** The Following chip has Orbit / Chase / Cockpit (Cab for engines): the camera sits behind the unit
  or in its cockpit and turns with it; a telemetry card shows speed, height (or water), heading and distance to its
  target. Esc returns to the map. Deep links: `?follow=heli_1&ride=chase&sensor=ir`.
- **2D map (`lib/mapMode.ts`, 2D/3D switch, `?map=2d`).** The same terrain drawn as a topographic map from straight
  above: paper and light-green woodland, a north-west hillshade, contour lines every 20 m (heavy every 100 m), a
  1 km grid, the burned area in orange and the flaming edge in red, with roads, perimeters and units on top. One
  shader patch on every ground material does it; trees, houses and flames are hidden and tone mapping is off so the
  map colours show as written.
- **Analysis (`Analysis.tsx`, side panel).** Key events read from the frames (ignition, the hour of fastest growth,
  spot fires, wind shifts, first water drop, crews caught, escape, end; click one to jump there), the rate of
  spread in ha/h, the followed unit's elevation profile (the ground under its recorded positions against the
  distance it covered) and a log of the latest water drops and hose streams.
- **Wind (`WindFlow.tsx`, Display → Wind, `?wind=1`).** White streaks drifting with the frame's recorded wind over
  the window, 60× faster than the real wind so the flow is readable, following the ground.

## Roads, tracks and footpaths (`Roads.tsx`, `lib/roads.ts`)

**Short gaps joined (D190).** OpenStreetMap ways often stop a few metres short of the road they meet. A drivable road end less than 20 m from another drivable road is drawn joined to it by a straight piece of its own class (`drawnRoads`), because the simulator's 30 m road raster is continuous there and its trucks drive through. Longer gaps are real dead ends and stay. The Civil Defence station faces a drivable road and stands on a levelled pad, like the helibase.
Real maps carry the OpenStreetMap road network of their window (`roads` in the map file, written by
`scripts/add_viewer_roads.py` from the cache in `data/roads/`, already rotated/flipped like the map). Drawn as
flat ribbons at true width: asphalt main roads (7 m) and village streets (4.5 m), dirt tracks (3.2 m) and
footpaths (1.2 m). Each class has a small surface texture laid *along* the road (texture v = metres along the road
/ its repeat length), so markings keep their real size everywhere: main roads have white edge lines and a 3 m
centre dash every 12 m, village streets patched asphalt without markings, tracks two wheel ruts with dry grass
between, footpaths trampled earth; paved roads sit on a gravel shoulder (1.0 / 0.5 m each side) (D127). Every ribbon vertex sits on the exact height of the terrain mesh (`meshGroundY`: the same two
triangles per quad the mesh uses), plus 0.25 m and a polygon offset, so roads never sink into slopes or flicker.
No tree or house stands on a road, and houses near a street are turned parallel to it, so villages line their
streets. The cursor readout names the road under the mouse. Synthetic maps have no roads.
Road data © OpenStreetMap contributors (ODbL 1.0).

## Water sources and bases (`Logistics.tsx`)
Water points (the blue tanks) are drawn at the **roadside** of their cell, not at the bare cell point the simulator
gives: beside the nearest drivable road within 30 m, the marker ring just clear of the road, never in water or on
another tank (`lib/waterPoints.ts`). No tree, shrub or house is placed in a tank's footprint, and an engine that
is refilling there is drawn parked on the road next to it.

- **Dip sites** — where the helicopters fill their bucket. Each dip site outside the window is drawn as a lake. On
  real tiles these are **real places** (D101: the nearest sea point, Lake Qaraoun, Chabrouh, Marj el Khail, ...),
  labelled with their name and distance from the map's `places`; the round lake stands in for the shore, because
  the land outside the window is procedural. Synthetic maps **assume** one, labelled "Dip site (assumed)". Smooth
  shoreline (low-frequency noise, 256 segments) and a small water shader: deep → shallow tint, sky reflection at
  grazing angles (fresnel), two drifting ripple layers, a sun glint and a foam line at the shore; around the dip point
  the water reacts to the helicopter's downwash and bucket (see Water above, D125).
- **Helibase** — apron, two helipads, hangar, fuel tanks, windsock: take-off, refuelling, night parking. On real
  tiles it is the nearest air base (Beirut, Rayak, Hamat or Kleyate), labelled by name.
- **Staging / ICP** — command tent and gravel pad where engines and drones wait (drone battery swaps).
- **Water points** — blue tanks with a ring marker where engines refill: hydrants at the edge of each village
  and at lake shores (the simulator puts them on a cell a truck can reach).
The camera toolbar has "Helibase" and "Reservoir" buttons to fly there.

## Seeing the units
A hand crew (D140) is drawn like an engine crew, as a transport plus a crew on foot (`TYPE_NAMES` in `lib/episode.ts`); the roster and the labels name it *Hand crew*, and its map icon is the same E.
Every unit is drawn at **true size** (17 m helicopter, 8.6 m engine). From far away that is a few pixels, so
between 0.8 and 1.3 km of camera distance a round **map icon** of constant screen size fades in (H = helicopter,
E = engine; `ICON_PX`, `ICON_NEAR/FAR` in `Units.tsx`). The icon is a symbol, not the object: the old rule scaled
the model itself up to ~150 m at the overview, which made a helicopter look like a stadium. Every unit also has a
coloured halo ring on the ground (true size close up, ≥ ~12 px far away), and aircraft a thin line down to it
(height above ground). Units of the same type often share exactly the same position (same base, same order) —
aircraft are then drawn side by side (`SPREAD_M`, like a wingman / the next parking spot) and fire engines queue
14 m behind each other along the road they came on, so they stay on it (D111). Since Phase 4d engines never park
within 2 cells of each other, so this only shows at the station before they leave; the recorded positions are unchanged.

**One fire per map (D161).** Episodes have one fire, so the viewer has no per-fire labels or fire list (the D121
`FireLabels.tsx` and `fires` reader were removed with it in #46).

**Labels never overlap** (`LabelDeclutter.tsx`): ten times a second the screen rectangles of all labels are read
and walked in priority order (units first, then places). A label that would overlap one already shown, or any HUD
panel, is hidden; when the hidden one is another unit's label, the visible one shows "+1", "+2"… (stacked units
merged). Drones are hidden everywhere in v1 (3D, labels, roster, legend) because the episode says
`drones_enabled: false` (`lib/data.ts`). Off-map units (helibase, reservoir) are drawn where they really are. Labels show the order and the one
number that matters (litres for engines, height above ground for aircraft). Fire engines show their
4 firefighters (spraying) in front of the truck while `working` from the road, or on foot along their recorded
walk (D122); drones show a camera cone while
scanning; helicopters have rotors that spool down on the ground and a Bambi bucket that is stowed on the pad.

**The models (D127, `UnitModels.tsx`).** Still primitives, but shaped like the real equipment. The helicopter's
fuselage is a *lathe* shape: one side profile (radius along the length) spun around the length axis, so nose,
cabin and tail cone flow into each other; cockpit glass, engine cowling and exhaust, a tapered boom with a swept
fin and a stabiliser, four blades with yellow tips that **droop about 4° when stopped**, a tail rotor, tubular
skids, navigation lights (red on the left, green on the right, as on every aircraft), a flashing red beacon and a
white tail strobe. A turning rotor is drawn as a blurred disc, the way a camera sees it. The Bambi bucket hangs on
its line with eight cables and stays **plumb** when the helicopter banks (its bottom is still 13.5 m below the
origin, which the dip and the drops rely on). The fire engine is a 4×4 wildland engine: rounded cab with
windscreen, grille, bumper, mirrors and headlights, rear body with aluminium roll-up doors, reflective stripe,
hose reel and roof rails. Its **wheels turn by the distance it really drove** along the recorded path
(angle += Δs / 0.55 m) and the **front wheels steer** with the turn rate (bicycle model: steer = atan(wheelbase ×
Δheading / Δs)); a timeline jump of more than 40 m is not "driven". At night the headlights, tail lights and
navigation lights glow and the engine throws faint light beams. Paint, glass and chrome reflect a small image of
the current sky (`lib/vehicleLook.ts`: three.js `PMREMGenerator`, rebuilt only when the light changes), only on the
vehicles, so the calibrated colours of trees and ground do not change.

**Motion cues (D127, `UnitFx.tsx`).** Follow a unit (click it or its card) and its **recorded route** appears on
the ground like a GPS track: faint and solid where it has been, bright and dashed where the recording says it goes
next (the dashes flow the way it travels). It is the episode's `path`, never a route the viewer computes (D98).
A helicopter below ~35 m blows rings of dust out from under the rotor; an engine on a dirt track or off the road
raises a dust trail (paved roads stay clean); every vehicle has a soft contact shadow where it touches the ground
(cheaper than screen-space ambient occlusion, which would draw the 28 M-triangle scene twice). Zooming with the
wheel keeps following; only grabbing the map stops it.

## Navigating with the mouse
| Input | Action |
|---|---|
| left-drag | pan across the map |
| right-drag | rotate / tilt |
| mouse wheel | zoom towards the point under the cursor |
| double-click terrain | fly there and zoom in |
| click a unit | camera follows it and shows its recorded route (Esc or dragging releases; zooming keeps following) |
| W A S D / arrows · Q E · R F · Shift | move · turn · zoom · faster |
| toolbar: overview · fire · helibase · reservoir · north-up | preset views (the compass needle shows the camera heading) |
| roster card in the side panel | follow that unit |
| Space · `,` `.` · H | play/pause · step one sim-minute · help |

Hovering the terrain shows the cell under the cursor (row/col, elevation, land cover, fire state, value).
`CameraRig.tsx` wraps drei's `MapControls` (pan/rotate/zoom-to-cursor with damping) and adds the keyboard,
smooth fly-to, follow, and keeps the camera ≥ 12 m above the ground. Requests (fly-to, follow, presets) go
through a tiny shared "mailbox" object (`lib/camera.ts`), so clicking never re-renders React.

## Truth view and layers (viewer batch V1, D174–D178)
The viewer has three views of the same episode (switch on the map, or Layers → View):

- **3D** and **2D** are drawings: smooth fire front, trees, models, units moving between the recorded minutes.
- **Truth** (`TruthView.tsx`) is the episode as it is: north up, one flat square per simulator cell in a fixed colour
  (unburned, burning, burned, wet, firebreak, non-fuel, put out by water), a dot at each unit's recorded position of the
  current minute, a small white dot for a crew on foot (joined to its truck), and this minute's events on their cell.
  No smoothing and no interpolation. A unit outside the frame (helibase, dip site) is a ring on the edge with the words
  "(off the picture)". It can also sit as a small inset beside the 3D view (Layers → Truth inset).

**Why:** the pretty views must never drift from the data. The truth view is the reference they are checked against.

**The truth check** (`web/scripts/truth-check.mjs`): a Python script (`scripts/viewer_truth_reference.py`) plays three
demo episodes again in memory and writes the state of every cell and every unit position at 20 random frames. The
browser check then compares the viewer with it: the truth view pixel by pixel (the middle of each cell is decoded back
to a state by its colour), the data the 3D / 2D terrain uploads to the GPU (`window.__viewer.cells()`), and where
every unit is drawn. Pass = 100 % of cells and every unit within one cell (30 m). Result 2026-11-14: 2,211,840 cells,
100 % in the three views; again 2026-11-15 after the water fix and the draw rules below. Runs recorded with a trained
model (index entry with `model`, D241) are skipped by the reference script: the weights are not in git and CI has no
PyTorch, so they cannot be played again there (`check_episode.py --all` still checks their files).

**The draw check** (`web/scripts/draw-check.mjs`, V2 audit 2026-11-15) asks the GPU instead of the data: the viewer
renders the terrain mesh alone from straight above with the real shader in check mode (`window.__viewer.drawCheck()`,
`Terrain.tsx` `uDrawCheck`: R = burn drawn, G = glow drawn, B = overlay alpha), 6 × 6 pixels per cell, and every pixel
must match the episode at that minute (whole frames and half-way between them), judged on each cell's core (its 0.2-cell
edge band may blend) with the smooth front's ±3 min: no burn and no glow on a cell that never burns, burn everywhere on a
cell ignited > 3 min ago, glow only on cells BURNING within 3 min, the wet (with its time left) / put-out / firebreak
colour exactly the cell's own. It also checks every
helicopter drop (a `drop_min` hover, the water at its end) and up to 30 jets per episode (from the recorded nozzle,
landing ≤ 3 m from the recorded cell). Result 2026-11-15, 5 demo episodes: 0 cells wrong (before the audit, same rules but exact: 51,000–64,000
per fire), 456 drops, 216 jets, all pass. The bloom post-effect still spreads bright glow optically on the screen.

**Layers** (`lib/layers.ts`, Layers panel). Every layer is read from the episode; nothing is computed like a simulator:

| Layer | What it shows | From |
|---|---|---|
| Heat / IR | flaming (bright), smouldering (red), ground cooling for 30 min after it burned out | the minutes each cell ignited and stopped burning (the cell diffs). **Not a temperature**: per-cell intensity is not recorded |
| Fire arrival | the minute the fire reached each cell, yellow (early) to purple (late) | the cell diffs |
| Threat map | greyed out: "no data" | not in the episode (`docs/audit/viewer/DATA_REQUESTS.md`) |
| Wet cells | blue, stronger = more wet time left | WET diffs; the end of a wet span is known once the file shows the cell dry |
| Firebreaks, roads, sectors | switches | cell diffs, the map file's roads, the 8 × 8 sectors of the action |
| Unit paths | every unit's path so far | the recorded per-minute `path` |

Worked example (wet time left): a cell is wetted at T+50 and the file shows it dry again at T+80. At T+60 the span is
30 min long and 20 min are left, so the layer draws it at 20 / 30 = 67 % strength; the readout says "wet 10 min, dry in
20 min". In a live episode the dry minute has not arrived yet, so the strength stays full and the readout says so.

**Put-out cells** (D176): a cell with an `extinguish` event is drawn as dark wet ground without ash, not like a cell
that burned out. **Hose:** drawn from the truck to the recorded crew position while the unit's reason is `hose_setup`
or `hose`; the jet runs from the recorded crew to the recorded `spray` cell. **Hand crews** carry no water, so no
litres are shown. **Flame length** (the longest flame of the minute, D172) is on the clock card.

**Live mode** has a start form in the console's Live panel (tile, commander, seed, start hour). The tile is chosen from a list grouped by governorate and type (reserve / forest, forest + villages, farmland + scrub); each entry shows the nearest place, the caza, the forest share and the elevation range (`public/data/tiles.json`, made by `scripts/tile_profiles.py` from OpenStreetMap, D189; test tiles are never listed; "Other…" types any id). Deep links:
`?map=2d|truth` · `?inset=1` · `?layer=heat|arrival` · `?on=paths,sectors` · `?off=roads,wet,firebreaks` · `?hour=10`.

Flagged numbers (🔴, `docs/knowledge/assumptions.md`): heat cooling 30 min, aircraft spacing 22 m, jet speed up to 90 m/s.
## V4 fire look (D195)

The episode records fire per 30 m cell. The viewer never draws those cells as squares, and never draws anything the cells do not say:

- **Shapes.** Each yes/no per cell (burned, burning now, wet / put out / scraped) becomes a smooth field: the quadratic B-spline of the 3x3 cells around a point, looked up at a point pushed sideways by noise (about a 60 m wavelength). Cutting that field at 0.5 with an anti-aliased edge gives wavy, natural outlines: a lone cell becomes a round blob, a staircase a curve. In the middle of each cell (within 0.2 of a cell of its centre) the cell's own recorded answer is used, which is what the truth and draw checks look at.
- **The front and the heat band.** The front creeps between cells with the ignition time. Behind it the ground glows yellow-orange, then orange-red, deep red, and goes black; it cools faster in grass (flames ~2 min) than in forest (~20 min). Later the char greys to ash, white where shrubs and trees burned. The glow moves in real time even when paused, and appears only on cells still burning.
- **Flames** depend on the fuel: a low dense line in grass, medium flames in shrub, crown flames on the drawn trees in forest. **Embers** are GPU sparks: each one's whole life is computed from the time on the graphics card, rising, carried by the recorded wind, cooling from yellow to red. **Smoke** comes from a few plumes, born above the front so it never hides it, and thins when the camera is close.
- **Water on fire.** Steam rises where a drop or a hose stream lands, where wet ground touches burning ground, and over cells just put out; under water the glow dies.
- **Unit timing** inside a minute is a trapezoid (speed ramps over the first and last quarter, steady in between), so a helicopter that stops at a drop never shoots to twice its speed in between.

## V6: separate episodes, fast trees, the fire wall, the forest HUD (D198–D201)

**Episodes never mix (D198).** Switching episodes remounts the whole 3D scene (keyed on the run id), so every texture,
particle buffer and memo is rebuilt and the old WebGL context is released; `lib/episodeReset.ts` clears what lives
outside the scene (the camera mailbox, the probe registries, the crown positions). The bug it fixes: three.js compiles
the terrain material once and keeps the uniform objects of that compile, so a new episode's fire-time texture was
never seen by the shader. Per-episode textures now sit in stable "boxes" whose value is swapped.

**Live sessions (D198).** One session per Start; closed on the server when the page goes (reload, another map, tab
closed); a dropped stream reconnects and asks only for the frames it does not have; if the simulator is not running the
page says so with the command to start it; the setup view shows no sampled fire. The truth and draw checks also run right
after a switch inside the page (`SWITCH_FROM=<run>,<run> node scripts/draw-check.mjs …`).

**Lossless speed (D199).** The trees were 95 % of the work and were never culled. They are now cut into 960 m chunks
(culled per camera and per shadow pass) and drawn with simpler 3D crowns beyond 1.4 km, where a crown is a few pixels.
The sun's shadow map (same resolution) is redrawn only when the sun moves a 3-minute step, the view moves 50 m, or trees
change; units cast their shadow through their own small per-frame pass. A paused, untouched replay stops rendering.

**The fire (D199).** Flames are 3D: three crossed planes per tuft, and a flame wall standing on every edge where a
flaming cell meets fuel the fire has not reached, so the front reads as one continuous ragged wall. Embers rise and
drift with the recorded wind; up to 7 smoke columns lean with it and thin out near the camera.

**The HUD (D200).** Forest palette (Forest Pine, Sage Leaf, Sandstone, Morning Mist); orange and red are kept for fire
and danger. The console is a retractable nav on the left (Command, Incident, Layers, Live, Charts); the status cards
show the clock, the wind, burned area and value lost (with a 10-minute trend chip and a sparkline) and the units out.
The thinking orb breathes while loading and turns while the simulator computes.

## V7: the "Fireline" look (D205)

The interface now looks like a wildfire incident tool rather than a park map. The palette was read from the stylesheets
of tools that crews and analysts use (Watch Duty, OroraTech, Technosylva, Overstory):

- **Char** surfaces (burned ground: a warm near-black) and **ash** text, instead of the forest greens.
- **Nomex yellow** `#F5C400`, the colour of a wildland firefighter's shirt, for the interface: the main button, the
  selected option, the nav bar, tooltips. **Fire keeps its own ember red-orange** and danger its red, so a button never
  reads as flames (the D200 rule still holds: orange = fire). Blue stays water.
- **Telemetry labels:** the status cards' labels (WIND, BURNED, VALUE LOST, UNITS OUT) in small capitals, as incident
  tools set their data. One font family everywhere (D206): Inter, also for readouts and labels that were mono.
- **Contour lines:** faint topographic lines behind every surface (decorative, generated by `web/scripts/make-topo.mjs`;
  they are not the real terrain), and a warm fire-lit glow in each surface's top-left corner.
- **Heat line:** the played part of the timeline runs from ember to yellow. **Hazard band:** yellow and char stripes on
  the ending card when the fire escaped. **Live dot:** in a live run the red dot sends out a soft ring every 2 s (the only
  thing that keeps moving; off under reduced motion). The loading orb is a glowing coal.
- **Day mode** is the parchment of a printed incident map: char text, a char main button with yellow text, accent text
  in a dark amber (5.6:1). Unit icons on the panel are darkened there so the helicopter's yellow stays readable.

## V6b: the console in three sizes, one grid (D202)

**Three sizes, never hidden.** The console on the left is a Rail (72 px: icons and small labels), a Panel (360 px) or a Large detail view (600 px). Large shows more at once: Command puts the four numbers in a row, adds the damage chart and lists the units as a table (unit, status, order, reason now, fuel, water); Incident puts the two fact sheets side by side with the damage and spread charts; Layers uses two columns. The chevron at the bottom of the rail opens or folds the panel; `[` and `]` step one size narrower or wider; the browser remembers the size and section. A link can ask for one: `?console=rail|panel|large`.

**Where you are.** The open section sits on a soft sage pill with a thin accent bar on the rail's edge; when you pick another section the pill glides there on a spring. Sections cross-fade and each keeps its scroll position.

**One grid.** Every surface (rail, panel, status cards, charts drawer) stands 8 px from the window and from its neighbour, and the rail, the panel and the cards share one top edge, so the panel never covers a card: the cards move aside. Surfaces are a smoke-to-char gradient with faint contour lines (V7; a forest gradient with a fine grain before); only the small status cards blur the map behind them.

**The orange spread path (Fire history).** One arrow per hour, from where the fire edge stood an hour earlier to the head of the fire (the burned cell farthest from the ignition, read from the recorded cells: a spot fire or a cell on the window's edge counts). Each arrow starts on the previous perimeter, not on the previous head, because the farthest point can jump to another part of the fire; a head-to-head line once crossed 3.9 km of burned ground the fire never ran over. An hour whose head did not move a cell further out draws no arrow. `web/scripts/spread-check.mjs` compares the drawn heads with the simulator's own cells.

## Live mode V5 (D197)

Live → pick a map, commander, seed and start hour → **Open the map**. The page shows the real window the simulator will use, with nothing simulated yet; move around freely and click where the fire should start (a cell that cannot burn is refused). Set the wind (km/h and the direction it comes FROM) and press **Start the fire**: the page reopens as a live run (`?ign=row,col&wind=m/s,deg`), so the same link replays the same start. During the run the Live panel has **Shift the wind now**: the simulator applies it from the next minute and records it like any wind shift. When playback catches up with the simulator, the top bar says "computing the next minutes…". Start the server with `uv run python -m src.server.live`.

## Interface

V5 (D196): the status strip at the top left of the map is the HUD's summary, readable with every panel closed: clock (with ▶ speed or paused), wind, burned area and value lost with their change over the last 10 minutes, and the units by type ("3/3" = three out of three out working, travelling or refilling; the tooltip lists the statuses). The timeline under the map marks one event per minute, the most important one: crew caught or escape (red), spot fire (amber), put out (green), drop (blue). The console panel starts closed on screens narrower than 1500 px.
The interface uses the same design as the project website (D144, on the workspace layout of D132; `Shell.tsx`):

- **Top bar:** see-through, over the map (its contents take clicks; the map can be dragged between them). The mark and
  wordmark, the episode picker, *Replay* or *Live*, the simulated local time the episode covers (from 1400 px),
  **Side Brain** (B) and **Big view Brain** (Shift + B, only on episodes with a brain trace; D243, see Brain mode below),
  **Display** (quality, relief exaggeration, theme) and Help.
- **The view** (3D terrain or the 2D map), running to the top of its column: incident card (local time, day/night, time since ignition, fuel moisture,
  wind compass), camera toolbar, legend (folded at first), cursor readout, 3D/2D switch, scale bar, the Following
  chip with Orbit / Chase / Cockpit, the ride-along card and the sensor picture.
- **The dock** under the view: transport bar (restart / step / play, scrubbable timeline with night shading and
  event ticks, playback speed) and four foldable columns: damage over time, rate of spread, the followed unit's
  elevation profile, key events / water log.
- **The sidebar**, full height, three headings; the open one expands and the others stay as large grey titles.
  **Command** (open at first): situation (burned, value lost, water, flight
  time with their 10-minute trends; active/out status), the ending card (fire out · escaped · time limit, D104),
  the resource roster (status, order, reason, fuel/battery, tank; click to follow) and the **decision log** (the
  latest decision, NEW orders, ETA and reason in format v2). **Incident**: overview (map, commander policy and
  seed, start, status, burned, value lost), weather & fire behaviour at the current minute (wind, fuel moisture,
  burning cells, rate of spread, day/night) and the episode's identity. **Layers**: 3D terrain / 2D map and the
  layer switches (trees & houses, labels, fire history, peaks, wind, sector grid, fire glow).

Look (V7 "Fireline", D205, see above): char by default and a parchment day variant (View → Theme, remembered per
browser and shared with the website, `?theme=light`; the top bar stays dark because it sits on the map). Inter with
tabular figures for all text and numbers (the only font family, D206), small capitals for data labels, Nomex yellow for the interface, ember for fire.
Colours come only from the tokens in `web/src/tokens.css`; the 3D scene keeps its own colours.

A **scale bar** (bottom right) shows
the longest round length (5 m … 5 km) that fits in ~110 px at the point the camera looks at. Deep links for demos:
`?run=<id>&t=<min>&paused=1&view=fire|helibase|reservoir|top&follow=heli_1` (`top` = straight down, north up).

## Screenshots (viewer on `main` after D243, retaken 2026-12-06, RTX 4050 laptop GPU, quality High)
Taken with `node scripts/docs-shots.mjs` (the deep links are listed in that script; the FPS overlay is hidden). The
website's copies in `site/client/public/images/` are taken from the site's `/simulator/` build instead (the site's look).
The top bar shows the **Side Brain** button (D243) on every episode; **Big view Brain** appears only on episodes with a
brain trace (none of the baseline runs below).

| | |
|---|---|
| ![Overview: nearest-flames at Talya, Baalbek (bank_28) at T+2:30](figures/screens/viewer-overview.jpg) | ![Fire close-up: burned ground, smouldering cells around village houses](figures/screens/viewer-fire.jpg) |
| **Overview** — `bank_28`, nearest-flames, seed 13, T+2:30: burned area, flaming front, engine label, staging area, scale bar, the sidebar's situation and roster | **Fire close-up** (`view=fire`) — burned and smouldering cells ring the houses (finding for B8 in the realism audit) |
| ![Helibase at T+0:40](figures/screens/viewer-helibase.jpg) | ![Following helicopter 1 on a DROP order with an empty bucket: its camera picture and unit card](figures/screens/viewer-follow-heli.jpg) |
| **Helibase** (`view=helibase`) — pads, hangar and fuel tanks at true size | **Follow** (`follow=heli_1`) — helicopter 1 on a DROP order to sector 35 at T+1:00, bucket empty, with its camera picture (EO / IR), telemetry and activity strip |
| ![Top-down view of Kfar Nabrakh, Chouf at T+3:20](figures/screens/viewer-top.jpg) | ![Do-nothing baseline at Talya, Baalbek (bank_28) at T+2:50](figures/screens/viewer-do-nothing.jpg) |
| **Top view** (`view=top`, north up) — Kfar Nabrakh, Chouf, nearest-flames, seed 13, T+3:20: recorded true north (D171); under a west wind (282°) the burn has run east toward the village | **Do-nothing** on the same scenario as the overview, T+2:50, for comparison |

## Frames come from a FrameSource (V9)
`Director.tsx` only needs `length`, `complete` and `seek()` (`lib/frameSource.ts`). Today the source is a `Replay`
(a whole recorded file). A live source for the W4 live mode will append frames from the WebSocket (§10.1) and keep
the same per-cell arrays, so the scene components do not change; while it is not `complete`, the playhead waits at
the newest frame instead of stopping.

## Direction check (REALISM audit A1, VIEWER_BRIEF V8)
Two synthetic episodes are part of the demo set: a flat map with a 10 m/s wind **from the west** and a windless
slope rising to the **north-east**. `web/tests/direction.spec.ts` opens each with `?view=top`, screenshots T+0 and
T+60 and takes the centroid of the pixels that turned dark or orange: it must point east (90°) and north-east
(45°) within ±30° (measured 89–90° and 41–57°). Together with the Python check on the recorded data
(`tests/test_realism.py`) this proves the sampler, physics, recorder, HUD and 3D use the same "wind from" and
north conventions. Screenshots: `docs/audit/screens/direction-*.jpg`.

## Scale honesty (REALISM_BRIEF Part C, 2026-10-16)
Terrain is to scale horizontally (vertical relief adjustable ×1–3; the ±2.5 m micro-relief is decorative).
Trees, houses, the hangar, water tanks, helicopters and engines are drawn **1:1** (they were ×1.36–×10 before;
the old factors are in the realism audit, `docs/audit/2026-10-16-realism.md` §A5). To keep forests as dense as
the canopy fraction says, a full-canopy cell now gets ~24 true-size trees instead of 8 inflated ones (tree budget
per preset raised: 110k / 50k / 16k). Flames are near real size. Only two things are not to scale, and the UI says
so: unit **icons** far away (a symbol), and units **offset** when they share a spot.
Measured after the change (RTX 3050 laptop GPU — not the RTX 4050 of the "before" numbers, so compare with care;
1339×950 @ 1.5): High ≈ 100 FPS, p95 ≤ 16 ms, 51–153 draw calls, ≤ 10 M triangles (`docs/audit/screens/after-perf.json`).

## Run it
```
npm --prefix web install
npm --prefix web run dev        # http://localhost:5173
npm --prefix web run build      # static site in web/dist (deployable to Netlify, no backend)
```
New episodes: `uv run python scripts/make_sample_episode.py --policy nearest --seed 8 --tile chouf_01`.
Browser tests: `cd web && npx playwright test` (add `PW_CHANNEL=chrome` to use the installed Google Chrome when
Playwright's own Chromium is missing). Screenshots of any deep link: `node scripts/quick-shot.mjs <dir> "name=query"`
(with `npm run preview -- --port 4173` running); the documentation screenshots: `node scripts/docs-shots.mjs`;
the 5-view before/after report: `node scripts/viewer-report.mjs <label>`.

## Next steps (owner: Person B)
Open from VIEWER_BRIEF: V4 ground (10 m WorldCover blend, detail textures, seam), V6 villages (Poisson-disk houses),
V7 unit animation (roads after B4), V5 extras (water-drop curtain, fading wet patch, growing firebreak strip),
tree LOD/impostors. (The 4-direction flight's "stopped at the edge" check was flaky; fixed 2026-10-30, D108: the
camera now stops at the roam edge whenever it was inside the area the frame before.)

P1 live mode via the FastAPI WebSocket (§10.1) — `lib/data.ts` already uses the same shapes as the API ·
side-by-side RL vs baseline (two `Replay`s, one playhead) · P2 threat-map overlay (record channel 9),
wind particles, Sentinel-2 texture as the terrain `map`.

## The HUD layout (viewer batch V1.5, D179)

The map fills the window. Everything else is a flat plate on one of its edges, always in the same place:

| Place | What |
|---|---|
| Top bar | the mark, the episode (or the live run in words), replay / live status, Side Brain + Big view Brain (D243), Display (theme, quality, relief), Help |
| Top left | status strip (time, wind, longest flame, tile) and the map tools |
| Bottom left | the view bar: 3D / 2D / Truth, the colour layer, the legend on or off |
| Top right, beside the console | the unit column: the followed unit, its sensor picture, its telemetry |
| Right edge | the console: a rail of four buttons and one panel that opens over the map (Command, Incident, Layers, Live) |
| Bottom | the charts drawer (closed at start) and the transport bar with the timeline |

Why panels open *over* the map: the 3D canvas keeps its size, so opening a panel costs no re-layout of the scene and
no jump of the camera. The plates beside the console move aside with a CSS transform; two CSS variables set by
`App.tsx` (`--console-w`, `--drawer`) tell them how far. The one thing drawn inside the canvas, the sensor picture,
reads its place from `PIP.right` (`lib/selection.ts`), which `App.tsx` sets from the same state.

All sizes, the type scale and the motion times are in `web/src/tokens.css`. Motion happens only when a state changes
(a panel opens, a button is pressed). Deep links: `?panel=command|incident|layers|live|0`, `?charts=1`, `?legend=1`.
Critique, spec and checks: `docs/audit/viewer/v1.5/REPORT.md`.

## Phase 5 (2026-11-24): slow motion and a zoomable timeline (D220)

Playback speeds now include ¼× and ½× (0.25 and 0.5 sim-minutes per second). On the timeline, the mouse wheel zooms in
around the pointer (down to a 10-minute span), Shift + wheel, a sideways wheel or a right / middle-button drag pans, and a
double click shows the whole episode again. Zoomed in, the timeline draws minute ticks with labels (every 5, 10, 30 or 60
min, depending on the span) and shows the visible span at the right. Map files recorded since Phase 5 store the cedar
value 15 (was 50); `Vegetation.tsx` accepts both.

## Brain mode (D241): how the trained commander decides
Press **B** (or **Side Brain** in the top bar, D243) on an episode played by the trained commander. A panel opens on the right, the
console folds to its rail and the 3D view moves left so the fire stays in sight. Everything in it comes from the brain
trace COMMANDER wrote for that episode (`docs/how-training-works.md`, "Looking inside the trained network"); the viewer
runs no network.

- **Map + version switcher (D246):** under the header chips, a **Map** list (every fire with a brain trace) and one button per RL version, **Original PPO (72 h)** and **Fine-tuned (U1b)**, each with its burned area and return on that fire from the trace's own ending (★ = better return). A pick switches the episode (`setRunId`), and the trace follows; in the big view it reopens the tab on that run. A unit-centric model (`model.kind` "unit") gets its own stage names, a "Holds now" figure instead of the keep bonus, and its own architecture table.
- **Decision stepper:** the decision in force at the playhead (one every 5 sim-minutes), `<` / `>` to step, "Stop at each
  decision" to pause on every new order. The strip under it has one bar per decision, coloured by the GAE advantage
  (green: better than the critic expected, amber: worse); click one to jump.
- **Decision view:** the forward pass as a pipeline (input map → conv 3×3 → sector conv → dense → actor → orders, plus
  the critic's V(s)), each stage drawing its own activations, with one pulse along the connectors when a new decision
  arrives; the orders of every unit with confidence, kept / new, and the rule's order; for the selected unit three
  pictures (what it sees, where it looked, how likely each sector), what the order leaned on, the mode probabilities
  and a paragraph in plain words built from these numbers.
- **Network view:** the 14 input channels, the strongest conv filters, the 64 sector-conv channels, the dense layers as
  neuron grids, and the architecture table (output shapes, weights, what each layer does).
- **Critic view:** V(s) against the return that really came, rewards, TD errors and advantages over the episode, and
  what PPO's clipped update does with this decision's advantage.
- **Training view:** teacher → behaviour cloning → PPO curriculum → validation next to the baselines, with the BC and PPO
  curves and the learning settings of the run. A smoke-test model is labelled as such.
- **In 3D:** the selected unit's probability for each of the 64 sectors is draped on the terrain (brighter = more
  likely), its chosen sector outlined, and each unit has an arc from where it stood at the decision to its ordered sector.

The header shows whether every traced order matches the episode's decision log. Deep link: `?run=<tile>_ppo_s<seed>&brain=1`.
Next to the tabs, one line says what the open tab shows.

**Big view Brain (D242, D243).** **Big view Brain** (top bar, the Side Brain's header, or **Shift + B**) opens Brain mode on a whole browser tab
(`?run=<id>&brain=page`, `components/BrainPage.tsx`): the same panel without the 3D scene, two columns (forward pass and
orders on the left, the why on the right), pictures sized to the width (up to 420 px), a taller decision strip. It
loads the same three files as the simulator. The two tabs talk through one `BroadcastChannel` (`lib/brainLink.ts`,
same browser only): the simulator sends its playhead five times a second and the big view follows it (chip "● linked
to the simulator tab"); a step, play / pause or a click on the strip in the big view moves the simulator, and the unit
chosen in the big view is the one explained in the simulator's panel and 3D overlay. With no simulator tab the big
view plays the episode alone (5 sim-minutes per second) and offers **3D simulator** to open one. Keys there: `<` `>`
or ← →, Space.

**Two names, two looks (D243).** The panel beside the 3D replay is the **Side Brain**: framed in the accent colour
with a labelled band on top ("Side Brain · explains the replay on the left"), so it is not taken for one of the
simulator's own panels; while it is open the status cards stop before it and wrap instead of running under it. The
big view is the **Big view Brain**, laid out as a dashboard on the project's background (char ground, contour lines,
warm glow, `.brain-dashboard`): a header plate (title, model chips, help), six key-figure cards for the decision on
screen (decision and time, burned so far, critic V(s), advantage, units agreeing with the rule, the explained unit's
order), the timeline plate, a **Views** menu on the left (Decision · Network · Critic · Training, each with one line
on what it shows) and the open view's boxes on the right, each its own plate (`glass`).

**Help for first-time viewers (D242).** Every box and every picture has an **ⓘ**: what it shows, how to read it, why it
matters. **Explain all** opens every explanation at once (remembered in this browser), **Glossary** lists 32 terms
(searchable), and **Guide** is a seven-step tour that outlines each part it talks about and switches tab when needed;
it opens by itself the first time Brain mode is opened in a browser. On decision 1 a "New here?" box says what Brain
mode is. All the words are in `web/src/lib/brainHelp.ts` (`HELP`, `GLOSSARY`, `TOUR`), apart from the drawing code.

Screens (2026-12-06, RTX 3050 laptop, quality High, `chouf_01_r167c152k0_ppo_s13` at 10:00, decision 13 of 72, the
local smoke-test model; `web/scripts/brain-shots.mjs`; the Decision view retaken 2026-12-23 on
`val_chouf_01_09_v2_lab_ppo_demo1207`, Original PPO (72 h), decision 13, D259):

| | |
|---|---|
| ![Brain mode, Decision view](figures/screens/brain-decision.jpg) | ![Why Engine 1 got its order](figures/screens/brain-why.jpg) |
| Side Brain beside the 3D replay (D243: accent frame and band; the status cards stop before it): forward pass, every unit's order, confidence and the rule's order | Why Engine 1 got its order: what it sees, where it looked, how likely each sector is, what it leaned on |
| ![Network view](figures/screens/brain-network.jpg) | ![Critic view](figures/screens/brain-critic.jpg) |
| Network view: the 14 input channels and the strongest 3×3 filters | Critic view: V(s), reward, TD error, advantage, return, and what PPO does with them |
| ![Training view](figures/screens/brain-training.jpg) | |
| Training view: teacher → behaviour cloning → PPO curriculum → validation next to the baselines; the smoke-test warning | |
| ![Big view Brain](figures/screens/brain-bigview.jpg) | ![One box explained](figures/screens/brain-explain.jpg) |
| Big view Brain, the dashboard on its own tab (1920 × 1080, D243): header, key figures, timeline, Views menu, then forward pass and orders beside why Engine 1 got its order | The ⓘ of "Where it looked" open: what it shows, how to read it, why it matters |
| ![Guide](figures/screens/brain-guide.jpg) | |
| The guide on its "why" step: the box is outlined, the card sits on the other side | |
