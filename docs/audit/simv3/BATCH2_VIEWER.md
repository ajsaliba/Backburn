# Batch 2: viewer sync + terrain + roads + realism · Nov 10–20 (Antonios, in parallel with Batch 1)

**For:** Claude Code on Antonios's machine · **Base:** `main` (merge Batch 1 Step 6 first if it's ready; otherwise use the current episode v2)
**Read first:** `VIEWER_V2_GUIDE.md`, `docs/audit/realism_check_2026-11-08.md`, the vendored skills in `.claude/skills/`.

## Rules
- **The viewer only draws.** It never computes fire, water or unit movement. Every position, cell state, drop and status comes from the episode file / live stream. Interpolate between frames for smooth movement only, and never invent a path.
- One branch per step, commit locally, no push until OK, PRs with "Create a merge commit".
- Use `webapp-testing` (Playwright) for every check; save the screenshots in `docs/audit/viewer/`.

## Step 1: truth first (`viewer/truth-toggle`)
- **Truth toggle:** a flat 2D overlay of the raw cells (UNBURNED / BURNING / BURNED / extinguished / WET with time left / FIREBREAK / NONFUEL), the recorded unit positions as dots, and drops/sprays on their exact cell. Readable next to the 3D view.
- **Honest speed labels:** show "1 s = N sim-min" from `sim_minutes_per_frame`, not "5×".
- **North and tile:** a north arrow that turns with the camera, the tile name, and a warning badge if the episode was rotated/mirrored.
- **Test:** for 3 episodes, 20 random frames each: the drawn cell state matches the file in 100 % of cells, and every unit is within 1 cell of its recorded position.

## Step 2: terrain + roads accuracy (`viewer/terrain-roads`)
- Height from the episode's DEM, same grid and scale (30 m cells). Show the relief exaggeration in the HUD (default 1×; any other value is labelled).
- **Test:** sample 50 cells: the rendered height matches the DEM within 1 m (×exaggeration). The ridges and valleys of Bentael and Damour line up with the real map (screenshot next to an OSM/topo image, same north and scale).
- Roads drawn from the OSM data in the episode, by class (width/colour). **Test:** recorded engine positions lie on a drawn road in ≥ 99 % of frames; off-road only when the crew is on foot.
- Dip sites, helibases and stations drawn at their recorded positions.

## Step 3: unit movement (`viewer/unit-motion`): most important after truth
- Helicopters: fly the recorded path; climb/hover; dip at the real dip site; drop at the exact cell; rotor spin; bank in turns.
- Engines: follow the road path, heading along the road, pitch/roll with the terrain, stop at the recorded parking spot.
- Crews: dismount, walk the recorded path, show LINE (strip growing cell by cell as cut) and ATTACK (hose spray to the 1-cell target), RETREAT, CAUGHT.
- Status/decision log panel: click a unit → its order, status, target, reason code over time.
- Use the Emil motion skills for easing; smooth at every playback speed.

## Step 4: fire + water look (`viewer/fire-look`)
- Flames only on BURNING cells, height by intensity/fuel; smouldering embers; char on BURNED; a different look for extinguished (wet black) vs burned out (grey ash).
- WET patch darkness fades with the WET time left. Firebreak = a brown strip.
- Smoke drifts with the recorded wind.
- Textures from land cover (forest/maquis/grass/village); optional satellite later.
- Use `frontend-design` + `impeccable` for the HUD and panels. Keep the frame rate ≥ 30 fps on the laptop; report it.

## Step 5: live + replay
- The same code path draws live (`?live=1`) and recorded episodes. **Test:** the same seed live and from file gives identical truth-overlay screenshots at 5 fixed frames.

## Step 6: heat-vision / IR map layer (`viewer/ir-layer`, added by Charbel 2026-11-08)
- A map layer the user switches on (like the 2D/3D switch): a **thermal (IR) picture** of the window. BURNING cells are
  hottest (by fire intensity / fuel), smouldering cells warm, freshly BURNED cells cooling over the minutes since they went
  out, extinguished and WET cells cold, the ground at a background temperature (sun-warmed slopes slightly warmer by day).
  The units show as warm dots.
- **Data only:** temperatures are a drawing of recorded data (cell state, ignite / out minute from the diffs, burn
  minutes, fuel from the map file, time of day). The viewer never computes spread. If a real intensity per cell is
  needed, Python must record it (a format addition: ask first, bump on both sides).
- Colour scale: a standard thermal palette (white-hot / iron), with a legend in °C-like *relative* units, labelled
  "simulated IR, not a sensor measurement".
- This ties in with the drone sensor (`seen` mask, channel 13): later, the IR layer can be limited to what drones and
  aircraft have seen.
- **Test:** for 3 episodes at 10 frames, every BURNING cell is in the hottest colour band and no UNBURNED cell is.

## Note from Batch 1 (2026-11-08): the viewer must handle the new `extinguish` event
- Batch 1 Step 1 appends the event type **`extinguish`** to `EVENT_TYPES` (contract v2 amendment, format version stays
  2, as `escape` was): `{"type": "extinguish", "x", "y", "cell", "unit"}` when water puts a BURNING cell out (it becomes
  BURNED for good).
- **Implication for the viewer (to fix in this batch):** today the viewer ignores unknown events, so a put-out cell
  is drawn exactly like a burned-out one. Steps 1 (truth toggle: "extinguished" state), 4 (wet-black look vs grey ash) and
  6 (IR: extinguished = cold) must read the `extinguish` events. `web/src/contract.ts` gets the new event name.

## Note from Batch 1 Step 2 final (2026-11-08): draw the hose, not a jet from the truck
- Engines spray only cells within **90 m** (straight line) of the truck's road cell; the old drawing of a 90–127 m jet
  from the truck is wrong now.
- The crew stands at the **nozzle**, next to the sprayed cell, and is recorded there in the engine's existing `crew`
  field (`on_foot: true`, its own `path`). While the engine's `reason` is **`hose_setup`** (laying the hose out, 3 min
  per new nozzle position) or **`hose`** (spraying), draw the **hose as a line from the truck (`x`, `y`) to the crew
  (`crew.x`, `crew.y`)** and the stream from the crew to the `spray` event's cell. No format change (reason codes are
  free strings; `crew` already exists).
- Step 3 (unit motion) "ATTACK (hose spray to the 1-cell target)" means exactly this.

## Report back: `docs/audit/batch2_report.md`
- Each step → done / partly / not, with screenshots, test results and the fps.
- Any mismatch found between the data and the drawing (these may be sim bugs; tell Charbel).
