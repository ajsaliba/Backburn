# Web viewer v2.2.0: truth view, real unit motion, a new fire look, live mode (V1–V6b)

**Tag:** `web-viewer-v2.2.0` on bfb793c (merge of #56 into `main`) · **Date:** 2026-11-17 · **Track:** web viewer
(also published with the project website, which shares this tag) · **Tagged:** 2026-11-25, after the fact (D227)

The viewer's visual plan of 2026-11-14 (V1 to V6b, Charbel + Claude). The guiding rule is that the viewer draws exactly
what the simulator recorded, and a check proves it.

## Changes since v2.1.0
- **V1–V2c, truth:**
  - **D174–D178:** a truth view and an automated truth check, layer toggles that show recorded data only ("no data"
    otherwise), and a live start form.
  - **D179:** a map-first HUD.
  - **D180, D181:** ground materials by land cover (no satellite photo), plus trees, houses and sites drawn by rule
    from the map.
  - **D188:** each cell drawn exactly as recorded.
  - **D189:** tile names from OpenStreetMap.
  - **D190:** the station on a drivable road.
- **V3 / V3b, motion:**
  - **D191, D192:** unit motion and vetted unit models, with the helibase rebuilt.
  - **D193, D194:** the truth check runs on every committed episode, and a CI job `viewer-truth` is added.
- **V4 / V5, fire and live:**
  - **D195:** a new fire look with no cell squares (heat band, flames by fuel, embers, plumes, water on fire).
  - **D196:** a HUD pass.
  - **D197:** live mode: choose the map, click the ignition, set the wind, shift it mid-run.
- **V6 / V6b, UI:**
  - **D198:** episodes never mix.
  - **D199:** lossless performance work.
  - **D200:** a forest-palette HUD.
  - **D201:** one-click launchers (`Replay.bat`, `Live.bat`, `Dev.bat`).
  - **D202:** a console in three sizes, and the spread path drawn from the recorded heads.
- **CI under software WebGL (D203):** GitHub runners have no GPU. The smoke test loads the full scene, then plays with
  the decorative layers off. The truth check runs on a CI sample of 3 episodes × 5 frames, and the full check stays a
  local GPU command.
- Screenshots and the website's pictures and hero video were retaken from the V6b viewer.

## Known limits
- In CI, the decorative layers are only checked for errors, not played (D203).
- At 1440 px the "Following" card covers part of the value-lost card.

**Compare:** [`web-viewer-v2.1.0...web-viewer-v2.2.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/web-viewer-v2.1.0...web-viewer-v2.2.0)
