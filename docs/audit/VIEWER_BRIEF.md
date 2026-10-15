# VIEWER BRIEF (replaces and extends FIX_BRIEF Phases 7–8): Wildfire Commander viewer

**Date:** 2026-10-15 · **From:** Charbel + claude.ai review chat · **Branch:** `work` (same rules as FIX_BRIEF)
**Goal:** a viewer that looks good **and** runs fast on the RTX 4050. **Don't lower quality to gain FPS**: use LOD, impostors and
better shaders instead. Phases 9–10 and the stop rule from FIX_BRIEF still apply after this.

## What Charbel's 4 screenshots show (2026-10-15, sample runs after sim-v1)
1. **Crash** when flying north (cause unknown).
2. **Hard blocky land-cover edges:** dark green forest, yellow grass and grey built-up are painted per 30 m cell, so you see a staircase.
3. **Hard seam at the window edge** (screenshot 2): a vertical cut where the detailed map ends, and a stretched, blurry texture beyond it.
4. **Fire drawn as blocky orange squares** (one per cell); the front "pops" cell by cell; houses inside the fire stay white.
5. **Villages look like a city grid:** evenly spaced identical boxes, too regular and too dense.
6. **Drones are drawn** ("RETURN S0 · 60 m") although they are disabled in v1.
7. The HUD wind is in m/s only, and there's no north arrow that turns with the camera, so the fire direction can't be checked by eye.
8. Phase 7 numbers so far came from the Intel iGPU, not the RTX 4050.

## Order of work
### V1. Crash (first)
- Reproduce with Playwright: from the default view, pan or fly north (then E, S, W) for ~10 km over 2 min. Capture console errors and
  `webglcontextlost` events.
- Find the root cause (likely candidates: endless-world chunk generation at far coordinates, NaN/out-of-range heights, or GPU memory
  growth from chunks that are never disposed). Fix it. Don't just hide it.
- Then: clamp the camera target to the window + 2 km (Phase 8), dispose chunks out of range, and handle context loss
  (`webglcontextlost` → overlay message → restore). Add the 4-direction flight to the Playwright test.

### V2. Use the RTX 4050 and know which GPU is running
- `<Canvas gl={{ powerPreference: "high-performance" }}>`.
- Show the GPU renderer string (`WEBGL_debug_renderer_info`) in the `?perf=1` overlay, so every measurement says which GPU it ran on.
- Charbel does this: Windows Settings › Display › Graphics › Chrome → High performance, plus NVIDIA Control Panel › Manage 3D settings ›
  Program settings › Chrome → High-performance NVIDIA processor. Check with `chrome://gpu`.
- **Redo every Phase 7 measurement on the RTX.** Keep the Intel numbers as the "Low" reference.

### V3. Finish performance without losing quality
- **Trees:** chunked instancing + LOD: full mesh near the camera, low-poly at middle distance, **impostors** (billboards baked from the tree
  mesh) far away. Dense forest must still look dense from far away. Shadows only near the camera (or baked contact shadows).
- **Draw calls ≤ 150 on High:** one InstancedMesh per model per chunk, merge static props, one material per class (atlas).
- Hover tooltip: raycast with `three-mesh-bvh` (already a transitive dependency), throttled to ≤ 30 Hz.
- Compress textures (KTX2/Basis) if texture memory is significant.
- Measure memory over 3 replays.
- Targets on the RTX: **High ≥ 60 FPS at native resolution**, p95 frame time ≤ 20 ms, draw calls ≤ 150, heap stable within ±10 %, no crash in V1's flight test.

### V4. Ground: smooth and Lebanese
- **Use the 10 m ESA WorldCover for the visual ground** (3× finer than the 30 m sim grid; the sim stays at 30 m). Build per-class weight
  maps, blur them slightly and bend the borders with noise (domain warp), so classes **blend**: no staircase.
- **Detail textures per class**, faded in near the camera: pine-needle forest floor, dry golden grass, grey-green maquis, pale limestone
  rock, red Mediterranean soil (terra rossa) on bare ground.
- Slope-based rock blend; triplanar on steep slopes only.
- Late-summer palette (fire season): dry yellow-brown grass, dark olive pine, grey-green maquis.
- **Terrain:** smooth (bicubic) heights, normals from the smoothed surface, micro-relief only near the camera (FIX_BRIEF 8b).
- **Seam (screenshot 2):** real DEM + WorldCover around the window out to ~15 km at coarser resolution, a 300–600 m blend band at the
  window edge, correct UVs (no stretching), fog relative to the camera target. No visible cut, no mirrored copies.
- **Boundary:** a thin glowing line on the terrain at the 3.84 km window edge.

### V5. Fire that looks continuous
- **Smooth front:** build a per-cell **arrival-time field** (the minute each cell ignited), interpolate it bilinearly on the GPU, and draw
  the front as the contour where arrival = current time, with noise on the edge. The fire then moves smoothly between cells instead of popping square by square.
  - First check how often the episode file records frames. If frames are every sim-minute, derive arrival times from them (no format change).
  - Only if frames are every 5 min, propose adding an optional per-cell ignition time to the fire diffs. That is an **episode-format change**:
    `proposed` §16 row + `CONTRACT_VERSION` bump on both sides, with the observation and action spaces unchanged. Ask before doing it.
- **Three visual states from arrival time + fuel burn time:**
  - flaming band (tall flames, intensity by fuel);
  - smouldering (glowing embers, no tall flames);
  - burned (char, ash).
  Flames only on flaming cells.
- **Burned assets:** trees become charred trunks, houses become blackened/roofless when their cell burns.
- **Smoke drifts with the wind** (direction and speed from the frame), so the wind can be read from the scene.
- **Water drops:** spray curtain + a dark wet patch on the ground that fades as the WET timer runs out.
  **Firebreaks:** a brown strip that grows as the crew cuts it.

### V6. Villages
- House positions from the 10 m built-up fraction, Poisson-disk spacing (no grid), random rotation, 3–4 house models (8–14 m footprint,
  1–3 floors).
- Mostly flat-roofed beige/white concrete with some red-tile roofs; a few trees and gardens between houses.
- Fewer houses where the built-up fraction is low.

### V7. Units: movement and animation
- **Helicopters:** rotor spin, bank in turns, bucket on a long line that swings, hover and dip at the water source to fill, drop with a spray curtain.
- **Engine trucks:** follow the routed path, heading aligned to the path, pitch/roll with the terrain. Crew figures dismount when working:
  LINE shows the strip growing, ATTACK shows a hose spray arc. RETREAT is visible.
- **Drones:** hidden while disabled (v1). Keep the model ready for W5: small quad + scan footprint.
- Smooth interpolation at every playback speed (1×–40×); smooth follow camera.
- Labels: merge stacked units, declutter, never cover the HUD.

### V8. HUD and readability
- **Wind in km/h first**, m/s second (`10 km/h · 2.9 m/s · from SE`).
- A 3D wind arrow on the terrain, plus a compass/north arrow that **turns with the camera**.
- Round all tooltip numbers. Show the relief exaggeration.
- **Direction check (end-to-end, Playwright + data):** (a) flat synthetic map, 10 m/s wind *from* W → the fire must stretch **east** in the
  episode data **and** in a screenshot; (b) no wind, a single slope → the fire runs **upslope**. This proves the physics, the recorder and the viewer
  use the same "wind from" and north conventions.

### V9. Ready for live mode (don't build live mode now)
- The Director reads frames through a `FrameSource` interface: `ReplaySource` now, `LiveSource` (WebSocket, PROJECT.md §10.1) later.
- The W4 live mode (pick a map, click to ignite, change the wind) then plugs in without rewriting the viewer.
- No server work in this brief.

## Stack rule
Keep three.js + React Three Fiber + drei. **No switch** to WebGPU, Babylon or Unity now (rewrite risk, no clear gain at our scale).
Each new package (e.g. a KTX2 loader or an impostor helper) needs a `proposed` §16 row and a one-line reason.

## Report back
Same 5 camera positions **before and after** (screenshots in `docs/audit/screens/`), FPS/draw calls/triangles per preset **on the RTX**,
the crash root cause, the direction-check screenshots, and the Playwright test passing.
Then continue FIX_BRIEF Phases 9–10, the completion report, and stop.
