# Block 2: regression check, tile names (2026-11-16)

Branch `viewer/v3-motion`, after V3b (`d975d7b`). Decisions D193, D194 (🟡 proposed). RTX 4050 laptop.

## a. "A long strip drawn burned ~1 h after ignition" (Chouf do-nothing)
- **Not reproduced in the current build.** The draw check (the GPU's own pixels vs the episode) on
  `chouf_01_r167c152k0_do_nothing_s13`: **0** cells wrong over 49 positions. Truth view, 2D map and 3D agree at T+1:02,
  1:07 and 1:12, on a fresh load, after switching episodes in the list and while playing. The episode file did not change
  meaningfully when re-recorded in Part 2 (8 bytes). Most likely the page was an old dev-server build.
- **Found on the way, fixed:** the fire's orange point light (since 2026-10-13: 2.6 km reach, full strength by day) tinted
  slopes hundreds of metres from the fire like scorched ground, plainly at Low quality. Now 12 % of its strength by day
  (full at night), reach 900 m.
- **Truth check on every committed episode** (was 3 hand-picked "nearest" runs): `scripts/viewer_truth_reference.py`
  replays all 11 runs of `web/public/data/runs/index.json` (synthetic ones too), 20 frames each.
  - Cells: **100 %** equal in the truth view, 3D and 2D, all 11 episodes.
  - Units: the first full run **FAILED** on the 4 do-nothing episodes: all trucks wait at the station on one recorded
    point and the viewer queued them 14 m apart along the road (the 7th drawn 84 m from its record; old rule D111). Fixed:
    they park three abreast (4 m lanes, 10 m rows). Re-check: **200 / 200 units within one cell** (largest 22 m) in all
    four; the other 7 episodes were already within 22 m. 0 console errors. **PASS.**
- **CI:** new job `viewer-truth` in `.github/workflows/integration.yml` (reference for every episode → build → headless
  Chromium with software WebGL, `TRUTH_CI=1` → truth check; fails the PR otherwise). Not run on GitHub yet (it runs on
  the next PR to `main`).

## b. Tile names
Every place a map is named on screen (episode list, top bar, HUD, incident panel, about card, live panel, live run line)
uses the tile catalogue: "Kfar Nabrakh, Chouf", "Al Qoubaiyat, Akkar", "Talya, Baalbek", "Fdar Et Tahta, Jbeil",
"Aaitanit, Western Beqaa". The incident panel shows the governorate instead of the tile id. Scripted scan of all visible
text (main view, episode list, Incident, Live, Command panels): **no raw tile id**; 0 console errors. README captions too.

## Skills used
`webapp-testing` (draw / truth checks, the switch and playback reproduction, the text scan), `realism-audit` (is the
strip in the data or in the drawing; the fire light by day), `frontend-design` + `impeccable` (one name per place in
every panel, governorate row instead of an id).
