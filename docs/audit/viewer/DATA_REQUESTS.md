# Viewer data requests

**Rule (VIEWER_PLAN_2026-11-14, rule 2):** the viewer only draws what the episode file or the live stream records. When
it needs something that is not recorded, the field goes here and the viewer shows a clear "no data" state. Nothing in
`src/`, `configs/` or the contract is changed by a viewer batch: each row below is a request to the team. Adding a key
to the episode file is a format decision (`/contract-change`, a `PROJECT.md` §16 row).

| # | Asked in | Field | Why the viewer needs it | Proposed format | What the viewer shows today |
|---|---|---|---|---|---|
| 1 | V1 | Per-cell fire intensity or flame length | The heat / IR layer should show how hot each burning cell is. The file has one number per minute (`metrics.flame_length_max_m`, the hottest cell). | Per frame, sparse, only cells that are BURNING: `heat: [[cell, flame_length_m], …]` (1 decimal), or the same with `fireline_intensity_kW_m`. Optional key, no version bump needed if readers ignore it. | Heat layer coloured by burning stage (flaming / smouldering / cooling) from the recorded ignite and burn-out minutes. The panel says it is not a temperature. The one recorded flame length is shown as a number. |
| 2 | V1 | Threat map (observation channel 9) | The "threat / arrival" layer of the plan: what the commander is told will burn soon. | On decision frames only (every 5 min): `threat: [..]`, the pooled W/2 × W/2 grid as 8-bit values (0–255), row-major, or a sparse list of cells above a threshold. | "Threat map: no data" (the option is greyed out). The **Fire arrival** layer shows the minute the fire actually reached each cell, which the file does record. |
| 3 | V1 | Wet time left per cell | The wet layer should show how long a wet cell still protects. | Either `wet_min` in the header config (how long a wetted cell stays wet, by litres), or per WET diff the minute it dries: `[cell, "WET", dry_at_t]`. | In a finished episode the file shows when each wet cell dries (the diff back from WET), so the time left is exact. In a live episode the end is not known yet: the layer shows full strength and the readout says "end not recorded yet". |
| 4 | V1 | Cells wetted by each drop | A `drop` event carries one point (`x`, `y`) and the litres. The cells it wetted appear as WET diffs in the same frame, but with two drops in one minute they cannot be told apart. | `cells: [..]` on the `drop` event (like `line_cut`). | The truth view marks the cell that contains the drop point; the WET cells are drawn from the diffs. |
| 5 | V1 | Units switched off (`drones_enabled: false`) | The demo episodes record 3 drones that never act (drones are off). The viewer hides them (`lib/data.ts`, since sim-v1), so 3 of 13 recorded units are not drawn. | Nothing to add. Decision wanted: keep hiding them, or record no entry for a unit type that is off. | Hidden in every view, the truth view included. The truth check counts them apart ("hidden"), not as an error. |
| 6 | V2 audit 2026-11-15 | The helicopter's drop time `drop_min` (and, better, the minute share at which each drop starts) | The helicopter hovers over the target for `drop_min` before the water leaves; the viewer draws that hover. The file does not say how long, nor when inside the minute. | Header `units: {heli: {drop_min: 0.5}}` (optional key), or per `drop` event `t_start` (minutes, 2 decimals). | `tracks.ts` `DROP_MIN = 0.5`, a commented mirror of `configs/units.yaml`; the hover starts where the recorded flight reaches the drop point (the flying shares the rest of the minute). |
| 7 | V3b 2026-11-15 | Roads around the helibase (and from it to the window) | The helibase is 8–30 km outside the episode window (Beirut, Rayak, Hamat, Kleyate air bases); the map file's roads are cut to the window, so the base's access road cannot be joined to the recorded network. | `roads_outside`: OSM polylines in a corridor from the window to the helibase (same format as `roads`), or the base's own access road only. Viewer-only data, no simulator change. | A 6 m access road from the back of the hardstand, 320 m long, ending in the open; the report says it is not connected. |

## Not requests, but noted for the simulator team
- **Spray distance.** In the recorded Chouf episode a crew sprays a cell 30–54 m from where it stands (hose reach 120 m,
  D139). A real handline jet carries about 20–30 m. The viewer now starts the jet at the recorded crew position and makes
  it land on the recorded cell, so the drawn jet is faster than a real one when the distance is long. If the crew should
  stand next to the cell it sprays, that is a simulator change.
- **Units at one point.** Parked helicopters share one recorded position (the helibase). The viewer draws them 22 m apart,
  centred on that point, so each stays within one cell of its record. Separate parking spots would need recorded positions.
- **Dams and rivers (V2c, 2026-11-15).** The map file has land cover (water cells) and roads, but no dam or river
  lines. The viewer draws the Qaraoun reservoir from its water cells and draws no dam wall and no river: guessing the
  dam's place from the terrain would be a guess. Wanted: OSM `waterway=dam` / `river` / `stream` lines in the map file,
  like the roads.
- **Water points on a lake (V2c, 2026-11-15).** On `bank_42` the map's `meta.water_points` has 8,946 records: one per
  lake cell, snapped to the nearest ground a truck reaches, so the same shore points repeat many times. The viewer now
  keeps each distinct point once and draws nothing for points in or next to water. Wanted: one record per distinct
  reachable shore point, or a flag that says "this is the lake".
- **A truck recorded off the road (V2, 2026-11-15).** Chouf, seed 13: `engine_4` is recorded 22.6 m from the nearest
  road for 18 minutes ("traveling / refill"). The viewer draws it there, so "engines on a drawn road" is 98.61 % on
  that episode. If the truck should stay on the road while the crew walks, that is a simulator change.
