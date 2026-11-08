// One episode shape for the whole viewer (VIEWER_V2_GUIDE, episode format v2: docs/audit/simv2/phase4_design.md §4).
//
// Python writes episodes in two shapes: today's files (contract v2, no `format_version`, the v1 frame keys) and the full
// format v2 (from Phase 4g: `format_version: 2`, `header.map`, `places`, `statuses`, per-unit `path` / `crew` / `reason`,
// `decision` on decision minutes, `ending`). `normaliseEpisode` turns either into the shape below, in one place, so
// the scene, tracks, side panel and legend read one format. Nothing is computed here that Python did not record:
// missing fields stay missing (null / undefined) and the components say so.

import { UNIT_STATUSES, type UnitTypeName } from "../contract";

/** A point in episode metres: x east, y south, from the window's top-left corner (may be off-map). */
export type XY = [number, number];

/** A recorded path point: [x, y] on the ground, [x, y, metres above the ground] for aircraft (D110). */
export type PathPoint = [number, number, number?];

export interface EpisodeCrew {
  x: number;
  y: number;
  on_foot: boolean;
  path?: XY[]; // what the crew walked this minute, ends at x, y
}

export interface EpisodeUnit {
  id: string; // "heli_1", "engine_2", "drone_1" (the file's id, kept)
  type: UnitTypeName; // "engine" (v2) is drawn as "crew" (truck + its crew, the v1 name)
  x: number;
  y: number;
  status: string; // one of `EpisodeHeader.statuses`
  water: number; // litres on board (v2 `water_L`)
  order: [number, string]; // [sector, MODE]
  path?: PathPoint[]; // what it moved this minute (engines: along the road; aircraft: with height), ends at x, y
  target?: XY | null;
  reason?: string; // v2: short code of what the script is doing ("intercept", "refuel", ...)
  fuel?: number | null; // v2: heli fuel minutes, drone battery minutes, ground units null
  crew?: EpisodeCrew | null; // v2, engines: the truck's crew on foot; null while aboard
}

export interface EpisodeEvent {
  type: string; // drop, spray, firebreak, spot, ignite, caught, wind_shift, escape (v2 names mapped, see EVENT_NAMES)
  x: number;
  y: number;
  liters?: number;
  unit?: string;
  cells?: number[];
  [extra: string]: unknown;
}

export interface DecisionEntry {
  id: string;
  order: [number, string];
  new_order?: boolean;
  masked?: boolean;
  reason?: string;
  target?: XY | null;
  eta_min?: number | null;
}

export interface EpisodeFrame {
  t: number; // sim-minute since episode start
  fire: [number, string][]; // cells that changed: [row * window_cells + col, STATE]
  units: EpisodeUnit[];
  events: EpisodeEvent[];
  decision?: { k: number; units: DecisionEntry[] } | null; // v2: only on decision minutes
  wind: { speed: number; dir: number };
  metrics: { burned_ha: number; value_lost: number; [extra: string]: number };
}

export type EndingReason = "fire_out" | "escaped" | "time_limit" | "stopped"; // stopped: a check run cut short

export interface EpisodeEnding {
  t: number;
  reason: EndingReason;
  escape_cells?: number[];
  burned_ha?: number;
  value_lost?: number;
  crews_caught?: number;
  /** false = Python did not write `ending` (before Phase 4g): the viewer read it from the frames (see Replay). */
  recorded: boolean;
}

export interface EpisodePlace {
  name?: string;
  kind?: string;
  x: number;
  y: number;
}

export interface EpisodeHeader {
  mapId: string;
  policy: string;
  seed: number;
  startHour: number;
  config: Record<string, unknown>; // today's header config (scenario, fleet, slots, routing); {} in v2 if absent
  simVersion: string | null;
  configHash: string | null;
  gitCommit: string | null;
  tileId: string | null;
  windowCells: number | null; // v2 header.map.window_cells; null = take it from the map file
  cellM: number;
  windowOriginRc: XY | null;
  originUtmM: XY | null;
  crs: string | null;
  statuses: string[]; // the status vocabulary of this file (5 in v1/today, 9 in v2)
  places: { helibases: EpisodePlace[]; dip_sites: EpisodePlace[]; water_points: EpisodePlace[]; stations: EpisodePlace[]; staging: EpisodePlace | null } | null;
}

export interface Episode {
  formatVersion: number; // 1 = today's files (no format_version), 2 = full v2
  contractVersion: number;
  header: EpisodeHeader;
  frames: EpisodeFrame[];
  ending: EpisodeEnding | null; // null = not recorded (the Replay derives one, `recorded: false`)
}

/** v2 event names → the names the viewer draws (the v1 names). */
const EVENT_NAMES: Record<string, string> = { line_cut: "firebreak", spot_ignition: "spot", crew_caught: "caught" };

/** v2 unit type names → viewer types. A hand crew (D140) is drawn like an engine crew: transport + crew on foot. */
const TYPE_NAMES: Record<string, UnitTypeName> = { heli: "heli", engine: "crew", handcrew: "crew", crew: "crew", drone: "drone" };

type Raw = Record<string, any>; // the parsed JSON, read field by field below (either shape)

/**
 * Any episode file → `Episode`. `n` and `cell` (window cells, metres per cell, from the map file) place events that
 * only list cells (v2 `line_cut`, `escape`) at their first cell's centre.
 */
export function normaliseEpisode(raw: Raw, n: number, cell: number): Episode {
  const h: Raw = raw.header ?? {};
  const m: Raw = h.map ?? {};
  const config: Raw = h.config ?? {};
  const scenario: Raw = config.scenario ?? {};
  const cellCentre = (idx: number): XY => [((idx % n) + 0.5) * cell, (Math.floor(idx / n) + 0.5) * cell];

  const header: EpisodeHeader = {
    mapId: m.map_id ?? h.map_id,
    policy: h.policy,
    seed: h.seed,
    startHour: h.start_hour,
    config,
    simVersion: h.sim_version != null ? String(h.sim_version) : config.sim_version != null ? String(config.sim_version) : null,
    configHash: h.config_hash ?? config.config_hash ?? null,
    gitCommit: h.git_commit ?? null,
    tileId: m.tile_id ?? scenario.tile_id ?? null,
    windowCells: m.window_cells ?? null,
    cellM: m.cell_m ?? cell,
    windowOriginRc: m.window_origin_rc ?? scenario.window_origin ?? null,
    originUtmM: m.origin_utm_m ?? null,
    crs: m.crs ?? null,
    statuses: Array.isArray(h.statuses) && h.statuses.length ? h.statuses : [...UNIT_STATUSES],
    places: h.places
      ? {
          helibases: h.places.helibases ?? [],
          dip_sites: h.places.dip_sites ?? [],
          water_points: h.places.water_points ?? [],
          stations: h.places.stations ?? [],
          staging: h.places.staging ?? null,
        }
      : null,
  };

  const frames: EpisodeFrame[] = (raw.frames as Raw[]).map((f) => ({
    t: f.t,
    fire: f.fire,
    wind: f.wind,
    metrics: f.metrics,
    decision: f.decision ?? null,
    units: (f.units as Raw[]).map((u) => ({
      id: u.id,
      type: TYPE_NAMES[u.type] ?? u.type,
      x: u.x,
      y: u.y,
      status: u.status,
      water: u.water_L ?? u.water ?? 0,
      order: u.order,
      path: u.path,
      target: u.target,
      reason: u.reason,
      fuel: u.fuel,
      crew: u.crew,
    })),
    events: (f.events as Raw[]).map((e) => {
      const first = e.cells?.[0] ?? e.cell;
      const [cx, cy] = first != null ? cellCentre(first) : [0, 0];
      return { ...e, type: EVENT_NAMES[e.type] ?? e.type, x: e.x ?? cx, y: e.y ?? cy, liters: e.litres ?? e.liters };
    }),
  }));

  const ending: EpisodeEnding | null = raw.ending ? { ...raw.ending, recorded: true } : null;
  return { formatVersion: raw.format_version ?? 1, contractVersion: raw.contract_version, header, frames, ending };
}
