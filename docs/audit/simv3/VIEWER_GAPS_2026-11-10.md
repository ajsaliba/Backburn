# Viewer gaps after Batch 1 Steps 1–2b (for Antonios, Batch 2), 2026-11-10

**From:** Charbel + Claude (read-only check; nothing in `web/` was changed). **For:** Antonios (Batch 2 viewer).
**Viewer:** `main` `9e19362` (web-viewer v2.1.0), built with `npm --prefix web run build` into a scratch folder.
**Episode:** a fresh one recorded on `main` on 2026-11-10 (Chouf, nearest-flames, seed 13, 10:00, fleet 3·4·3·3), added
to the scratch copy's `runs/index.json`. Live mode: `python -m src.server.live` + `npm --prefix web run dev`.
**How:** Playwright, real Chrome on the GPU (same launch options as `web/scripts/quick-shot.mjs`), 1600×900, console
errors / warnings, failed requests and HTTP ≥ 400 collected.

## Result in one line
Everything loads and plays with **0 console errors** (5 replay views + live mode). The new data reaches the viewer, but
three Batch 1 changes are **not drawn honestly yet**: put-out cells, the hose during set-up and the nozzle position.

## What works
| Check | Result |
|---|---|
| Contract / format | `scripts/check_contract_sync.py`: "contract.py (v2) and the frozen contract.ts (v1) agree on every shared value". The fresh episode is `format_version` 2, `contract_version` 2, and `normaliseEpisode` reads it. |
| Fresh episode (replay) | loads at `?run=…&t=34`, `t=54` (2D), `t=120`, `t=200` (2D); 0 errors; roster, labels, charts and events fill in. |
| Re-recorded demo episodes (D145) | `chouf_01_r167c152k1_nearest_s13` loads, 0 errors. |
| Live mode `?live=1&tile=chouf_01&policy=nearest&seed=13&speed=20` | streams frames: T+5:00 reached in 45 s, 0 errors; roster and map update. |
| Hand crews (fleet 3·4·3·3) | `handcrew` → drawn as a crew unit (`episode.ts` `TYPE_NAMES`); roster and labels say "Hand crew 1–3", "Cut line". |
| Reasons `hose_setup` / `hose` | shown as words in the roster ("Hose setup", "Hose") via `reasonLabel`. |
| Crew on foot | drawn walking its recorded `crew.path` while the truck waits on the road (D122). |

## Gaps (what does not work yet), most important first
1. **Put-out cells look like burned-out cells.** `web/src` has no handler for the `extinguish` event (D135, since
   `fix/water-control`). A cell put out by water becomes BURNED in the cell diffs and gets the same char / ash as a cell
   that burned out. The fresh Chouf episode has 39 minutes with `extinguish` events (first at T+0:55). *Wanted:* a different
   look for put-out cells (e.g. wet dark ground, no ash, steam for a minute), driven by the event's `cell`.
2. **No hose during set-up.** The hose line and the jet are drawn only in a minute with a `spray` event
   (`WaterFx.tsx`). During `hose_setup` (3 min per new nozzle position, D136) the crew walks out but no hose is drawn.
   *Wanted:* while `reason` is `hose_setup` or `hose`, draw the hose from the truck (`x`, `y`) to the crew (`crew.x`,
   `crew.y`); the jet only in `spray` minutes. (Spec: `BATCH2_VIEWER.md`, note from Batch 1 Step 2 final.)
3. **The nozzle is placed by geometry, not at the recorded crew.** The jet starts `JET_REACH_M` = 22 m from the target on
   the line from the crew, and the hose runs truck → that point. The simulator records the crew next to the sprayed
   cell: in the fresh episode crew → target is 30–54 m (truck → crew 42–66 m, reach now 120 m, D139). So the drawn
   nozzle and the crew figure can be ~10–30 m apart. *Wanted:* nozzle = recorded `crew` position; jet from there to the
   `spray` cell; drop `JET_REACH_M`.
4. **Flame length / fireline intensity are not in the episode.** D139 put `flame_length_max_m` and
   `fireline_intensity_max_kW_m` in `info` only (adding them to frames is a format change; ask the team first). The
   viewer cannot show them. If wanted in the HUD: per-frame `metrics.flame_length_max_m` is the smallest change (one
   optional key), still a format decision.
5. **Hand crews show "0 L".** Labels and roster print the water (`… · 0 L`) for hand crews, which carry no water
   (D140). *Wanted:* no water figure for hand crews.
6. **Live mode starts at a random hour.** `?live=1&tile=chouf_01&seed=13` started at 23:46 (night, aircraft grounded),
   not at the demo's 10:00: the live API has no start hour. *Wanted (small, Python side):* an `hour` parameter in
   `POST /api/live` and `?hour=` in the viewer, so a live demo can match the replay. The episode picker also reads
   "Choose an episode" in live mode.

## Not checked here
- Visual quality at other qualities and on phones; the 2D/3D toggle beyond loading; IR layer; the hero clip.
- Screenshots of this check (not committed): fresh hose T+0:34 (3D, following Engine 1), put-out T+3:20 (2D), hand crew
  T+2:00, demo Chouf T+1:00, live T+5:00.
