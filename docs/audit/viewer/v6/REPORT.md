# Viewer V6: correctness, lossless performance + fire, forest HUD, launchers (2026-11-16)

Branch `viewer/v6-ui` (from `viewer/v4-v5`). Decisions D198–D201 (proposed, PROJECT.md §16).

## Block 1: correctness (D198)

| Problem | Cause | Fix |
|---|---|---|
| After switching episodes the previous episode's fire was drawn (Chouf nearest_s13 at T+0:26: a km-long E–W strip instead of 56 cells / 5.0 ha) | three.js compiles the terrain material once and keeps the uniform objects of that compile (`onBeforeCompile` is not called again for the same program key), so the new episode's fire-time texture never reached the shader | The 3D scene is remounted per run id (`<Scene key={run.id}>`); per-episode textures sit in stable uniform boxes whose value is swapped; replaced textures / meshes are disposed; `lib/episodeReset.ts` clears the camera mailbox, probe registries and crowns; the vehicles' PMREM follows the renderer; the playhead is reset |
| "Graphics context lost" after a switch (found in the final check) | the old canvas's deliberate context loss on unmount (R3F `forceContextLoss`) was reported as a GPU reset | ignored while unmounting; the message resets on every episode change |
| Live sessions | one stream, never closed, no reconnect, unclear error when the server is down, setup drew the sampled fire | one session per Start; `POST /api/live/<id>/close` (sendBeacon on pagehide: reload, another map, tab closed); a dropped stream reconnects with `?from=<frames held>` (5 tries); `/api/health` first, with the start command in the message; the setup view draws no sampled fire, and the chosen ignition is the only fire in frame 0 (tested) |

## Block 2: lossless performance + the fire (D199)

Measured first (RTX 4050, High, fire view): the trees were ~95 % of 11 M triangles, drawn twice (camera + shadow map) and never culled.

| Technique (nothing lowered: same resolution, no billboards, no half-res) | Where |
|---|---|
| Trees in 960 m chunks, one InstancedMesh per chunk and species, culled per camera and per shadow pass | `lib/treeChunks.ts`, `Vegetation.tsx` |
| Beyond 1.4 km the same trees with simpler 3D shapes (20-triangle crowns, trunk without branches); also on the land outside the window | `makeFarGeometries`, `World.tsx` |
| Sun shadow map (same 2048², same box) redrawn only when the sun moves a 3-min step, the view moves 50 m, or trees / land chunks / relief change | `lib/shadowCache.ts`, `Environment.tsx` |
| Units out of that map, into their own per-frame depth pass; the terrain reads it only inside each unit's spot | `UnitShadows.tsx` |
| Render on demand when paused and untouched for 2.5 s | `RenderPump.tsx` |
| HUD ticks ≈ 7 Hz and only when the frame or play state changed | `Director.tsx` |
| Baked tileable noise for the flames (one read instead of ~16 hashes) | `lib/fireNoise.ts` |

Fire: flames are 3D tufts (three crossed planes, edge-on planes fade), plus a flame wall standing on every edge where a flaming cell meets unreached fuel (collinear segments share one along-the-edge noise coordinate: one continuous ragged wall); embers rise and drift with the recorded wind; 7 smoke columns (was 5) lean with it and thin out near the camera.

## Block 3: HUD redesign (D200)

Before-critique (design-critique): amber meant both "selected" and "fire" (the eye went to buttons, not flames); nine values at one weight in a 44 px strip; the right console took a quarter of the map; small muted labels; a generic spinner. After: forest palette (Forest Pine, Sage Leaf, Sandstone, Morning Mist + 75/50/25 % steps), orange / red only for fire and danger; a retractable left nav (Command, Incident, Layers, Live, Charts) with a gooey indicator and warm Sandstone tooltips; status cards (20 px corners, thin border, soft shadow, hover lift / glow) with big tabular numbers, a 10-minute trend chip and a sparkline; the thinking orb (recreated locally in CSS, no third-party code: breathing while loading, working while the simulator computes); no backdrop blur over the canvas; one font (Inter); live mode uses the same tokens.

![dark](hud-dark.jpg) ![light](hud-light.jpg) ![1280](hud-1280.jpg)

## Block 4: one-click launchers (D201)

`scripts/launch/Replay.bat`, `Live.bat`, `Dev.bat` → `scripts/launch/launch.py` (standard library): checks uv / Python 3.11 / Node / npm; `uv sync --extra gis --extra rl --extra speed`; web dependencies only when `package-lock.json` changed (`npm ci` on a first install, else `npm install`: a locked file can never leave `node_modules` half-deleted); builds the viewer only when its sources changed; starts the servers in order and waits for each port; opens the browser; Ctrl+C or a closed window stops every child (Windows Job Object with kill-on-close + `taskkill /T`).

## Final check (once, at the end; RTX 4050 laptop)

| Check | Result |
|---|---|
| Truth check, all 11 episodes × 20 frames | PASS (100 % cells, units within one cell), 0 console errors |
| Draw check (GPU pixels), all episodes with fire / water | 0 cells wrong (burn, glow, overlay), drops and sprays 0 wrong, 0 console errors |
| The same two checks right after switching episodes in the page (`SWITCH_FROM`) | PASS / 0 wrong, 0 console errors (after the two switch fixes above) |
| Live sessions | setup draws 0 burning cells (2 maps); one session per Start (s1–s4); after a map change the old run is closed on the server (404), the new one alive; 0 console errors. Simulator stopped → the page says so with `uv run python -m src.server.live`. **Not exercised in the browser:** the reconnect path (Playwright's offline mode did not cut the localhost stream); `?from=` and the close logic are covered by `tests/test_live_sessions.py` (3 passed) |
| FPS (Chouf nearest, T+1:40, fire view, 1707×1067 @ 1.5) | Low 114 · Medium 88 · High 35 (last run). The run before the unit-shadow fix: Low 68 · Medium 44 · High 33; V5: Low 74 · Medium 54 · High 21. The last run's warm-up row was also fast (98 vs 1 before), so part of the jump is the machine's state; the Medium bisection on the same run showed the unit shadows now cost nothing measurable |
| Launchers (`launch.py replay/live/dev --no-browser`) | Replay up in 17 s, closed with Ctrl+Break · Live (simulator + viewer) up in 7 s, Ctrl+Break · Dev up in 4 s, launcher killed hard (= window closed): every port free and no new node / python / uv process left after each. First attempt failed: `npm ci` could not delete a native file held by another Node process and left `web/node_modules` half-deleted (restored with `npm install`, lockfile unchanged); the launcher now uses `npm ci` only for a first install and `npm install` (same lockfile versions, never deletes) afterwards |

![fire close](fire-close.jpg) ![fire far](fire-far.jpg) ![smoke](smoke.jpg) ![embers at night](embers-night.jpg)

## Open

- Reconnect after a real network drop: test by hand (stop the network for a few seconds during a live run).
- The flame wall is thin at a distance (true height 1.5–7 m); close up it reads as a continuous front.
- Helicopter drop-minute speed peaks (from V4) unchanged.
