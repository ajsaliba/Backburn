# Web viewer v2.4.0: contract v3 episodes, slow playback, zoomable timeline

**Tag:** `web-viewer-v2.4.0` on 09f0298 (merge of #60 into `main`) · **Date:** 2026-11-24 · **Track:** web viewer (also
published with the project website, which shares this tag) · **Tagged:** 2026-11-25 (D227)

The viewer side of Phase 5. The simulator side is [`python-sim-v3.0.0`](python-sim-v3.0.0.md).

## Changes since v2.3.0
- **Reads contract v3 episodes (D221).** `web/src/contract.ts` follows `CONTRACT_VERSION` 3 and keeps its v1 window
  values. `lib/data.ts` reads v1, v2 and v3 episode headers.
- **Phase 5 land values (D216).** The viewer reads the new cedar value.
- **Demo episodes re-recorded** on contract v3, true north, starting at 09:00 (`web/public/data/runs/`).
- **Playback 0.25× and 0.5×.** The timeline zooms with the mouse wheel, pans with shift- or right-drag, resets on a
  double click, and shows minute ticks.
- `web/scripts/spread-check.mjs` accepts ties at equal distance.

## Known limits
- Performance was not re-measured for this release.

**Compare:** [`web-viewer-v2.3.0...web-viewer-v2.4.0`](https://github.com/ajsaliba/Wildfire-Multi-Agent/compare/web-viewer-v2.3.0...web-viewer-v2.4.0)
