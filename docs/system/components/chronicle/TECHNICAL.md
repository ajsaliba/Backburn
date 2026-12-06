# CHRONICLE — technical reference

`src/env/recorder.py` · `scripts/check_episode.py` · `scripts/make_sample_episode.py` · owner **A** · episode format
v2 (D122), key lists `EPISODE_*` in PACT · D171 (true-north demo episodes), D172 (flame length in frames), D173 (whole-episode checks) · D162 (one responsibility per component) · checked against `feat/viewer-v1-v6b` on 2026-11-17. Format spec:
`docs/audit/simv2/phase4_design.md` §4, `PROJECT.md` §10.2.

## Responsibilities
**Does:** read a running env (never change it) and turn it into the episode format; accumulate frames (sparse cell diffs, units, events, wind, metrics), attach decision logs and the ending,
save `runs/<run_id>.json.gz` and `maps/<map_id>.json`, maintain `runs/index.json`; validate a file against the contract.
**Does not:** decide anything; run during training (`record=False` by default); draw (PANORAMA).

## Code map
| File | Role |
|---|---|
| `src/env/recorder.py` · storage | `EpisodeRecorder(header, initial)`: `record(...)`, `decide(decision)`, `finish(ending)`, `save(path)`; `map_to_json` |
| `src/env/recorder.py` · env → format (D162) | `start_recording(env)`, `record_minute(env, events)`, `episode_ending(env, truncated, stopped)`, `episode_header(env)`, `unit_entry(env, unit)`, `map_file(env)`, `save_recording(env, out_dir, run_id)` |
| `src/env/wildfire_env.py` | only the four hooks: `start_recording` (reset), `record_minute` (each minute), `recorder.decide` (each decision), `episode_ending` (end); no formatting |
| `scripts/make_sample_episode.py` | the demo set → `web/public/data/` (test tiles refused); recorded true north (D171) with `demo_options()` + `play()`, the same reset options and policy seeding as the live server, so live = replay (`tests/test_live.py`); `--policy` also takes a trained model `ppo:<run>/model` (run id `<tile>_ppo_s<seed>`, index `policy: "ppo"` + `model`), the scenario Brain mode explains (D241) |
| `scripts/check_episode.py` | format v2 check (keys, monotonic `t`, paths end at x/y, states, events, map file) and, since D173, whole-episode checks: header orientation and start hour, metric keys, continuous unit paths, allowed cell-state changes replayed from the static map, water / firebreak / extinguish events matched to cells, ending vs the replayed fire. `--all --true-north` checks every committed demo episode (CI) |

## Interfaces
| Item | Format |
|---|---|
| Episode file | gzipped JSON `{format_version: 2, contract_version: 2, header, frames[], ending}` |
| Frame | `{t, fire: [[cell_index, STATE], ...changes], units: [...], events: [...], wind, metrics, decision?}`; `metrics` adds `flame_length_max_m` (Byram flame length at the hottest burning cell, D172, no version bump) |
| Unit entry | id, type, x, y (metres, x east, y south), status, mode, sector, `path` (minute polyline), reason, target, fuel, water_L, crew (engines) |
| Map file | plain JSON: meta + static layers as flat row-major lists + roads + places |
| `runs/index.json` | list the viewer shows (same shape as a future `GET /api/runs`) |

## Diagrams
```mermaid
erDiagram
  EPISODE ||--|| HEADER : has
  EPISODE ||--|{ FRAME : "one per sim-minute"
  EPISODE ||--|| ENDING : has
  HEADER }o--|| MAPFILE : "map_id points to"
  FRAME ||--o{ CELLDIFF : "fire changes"
  FRAME ||--|{ UNIT : "13 slots (present units)"
  FRAME ||--o{ EVENT : events
  FRAME ||--o| DECISION : "decision minutes only"
  DECISION ||--|{ ORDER : "one per unit"
  UNIT ||--|{ PATHPOINT : "path this minute"
```
The episode file's structure; key names are the `EPISODE_*` lists in `src/contract.py`.

```mermaid
sequenceDiagram
  participant E as ARENA
  participant R as EpisodeRecorder
  participant D as disk (web/public/data)
  participant C as check_episode.py
  E->>R: EpisodeRecorder(header, initial state)
  loop every sim-minute
    E->>R: record(t, state diff, units, events, wind, metrics)
  end
  E->>R: decide(decision) on decision minutes
  E->>R: finish(ending)
  E->>R: save(runs/<id>.json.gz)
  R->>D: gzip JSON + maps/<map>.json + index.json
  C->>D: validate against PACT key lists
```
Recording is opt-in (`WildfireEnv(record=True)`); CI runs the checker after recording a fresh episode.

## Data and state
Frames in memory for one episode, then written once. Diffs against the previous frame's state.

## Performance
Off in training. With recording on, the frame building adds per-minute dictionary work (unit entries, rounding of
path points); not measured separately in this pass.

## Configuration
None; the header copies the config (`config_hash`, `sim_version`, fleet, weather).

## Tests
`tests/test_env.py::test_recorder_frames_rebuild_the_final_state`, `tests/test_check_episode.py`,
`.github/workflows/integration.yml` (record → check → viewer build → headless browser); `ci.yml` runs `check_episode.py --all --true-north` on every committed demo episode.

## Change recipe
New or renamed key → PACT `EPISODE_*` lists (`/contract-change`), `check_episode.py`, PANORAMA loader
(`web/src/lib/episode.ts`), regenerate the demo set.

## Known limits and next steps
JSON is simple and debuggable but large for long episodes; a binary frame format is only worth it if viewer load times
become a problem.
