// Contract v3 — TypeScript mirror of src/contract.py (PROJECT.md §5 + §10).
// FROZEN 2026-10-13 (v1). The version number follows src/contract.py (v3, D221: reward terms only); the values below
// stay the v1 window the viewer was built on (episodes carry their own window size). Change only together with
// src/contract.py, a PROJECT.md §16 row and CONTRACT_VERSION + 1. `scripts/check_contract_sync.py` compares both files.

export const CONTRACT_VERSION = 3;

// ---- space & time (§5.1)
export const CELL_SIZE_M = 30.0;
export const MAP_CELLS = 128;
export const SECTOR_CELLS = 16;
export const SECTORS_PER_SIDE = 8;
export const N_SECTORS = 64;
export const PHYSICS_STEP_MIN = 1;
export const DECISION_EVERY_MIN = 5;
export const EPISODE_MAX_DECISIONS = 72;

// ---- cell states (§5.2) — order = numeric code
export const CELL_STATES = ["UNBURNED", "BURNING", "BURNED", "WET", "FIREBREAK", "NONFUEL"] as const;
export type CellStateName = (typeof CELL_STATES)[number];

// ---- observation channels (§5.5) — order = channel index
export const CHANNELS = [
  "BURNING", "BURNED", "WET", "FIREBREAK", "NONFUEL", "SPREAD_POTENTIAL", "ELEVATION",
  "SLOPE", "VALUE", "THREAT", "HELI_POS", "CREW_POS", "DRONE_POS", "SEEN",
] as const;

export const MOISTURE_SCENARIOS = ["very_dry", "dry", "moderate"] as const;

// ---- units & actions (§5.4, §5.6)
export const UNIT_TYPES = ["heli", "crew", "drone"] as const;
export type UnitTypeName = (typeof UNIT_TYPES)[number];

export const HELI_MODES = ["DROP", "REFILL", "HOLD"] as const;
export const CREW_MODES = ["LINE", "ATTACK", "REFILL", "RETREAT"] as const;
export const DRONE_MODES = ["SCAN", "HOLD", "RETURN"] as const;
export const MODES: Record<UnitTypeName, readonly string[]> = {
  heli: HELI_MODES,
  crew: CREW_MODES,
  drone: DRONE_MODES,
};

export const UNIT_STATUSES = ["idle", "traveling", "working", "refilling", "grounded"] as const;
export type UnitStatusName = (typeof UNIT_STATUSES)[number];

export const ACTION_NVEC_V1 = [64, 3, 64, 3, 64, 4, 64, 4, 64, 3, 64, 3];

// ---- reward / value (§5.6, §5.2)
export const VALUE_WEIGHTS_V1 = { village: 100, cedar: 50, farm: 20, forest: 1, shrub: 0.5, grass: 0.3 };

// ---- episode file (§10.2)
export const EVENT_TYPES = ["drop", "spray", "firebreak", "spot", "ignite", "caught", "wind_shift"] as const;
export type EventType = (typeof EVENT_TYPES)[number];

export interface EpisodeUnit {
  id: string; // e.g. "heli_1"
  type: UnitTypeName;
  x: number; // metres from the map's top-left corner (may be off-map: base, dip site)
  y: number;
  status: UnitStatusName;
  water: number; // litres on board (crews: tank, helis: bucket, drones: 0)
  order: [number, string]; // [sector, MODE]
}

export interface EpisodeEvent {
  type: EventType;
  x: number;
  y: number;
  liters?: number;
  [extra: string]: unknown;
}

export interface EpisodeFrame {
  t: number; // sim-minute since episode start
  fire: [number, CellStateName][]; // only cells that changed: [row * 128 + col, STATE]
  units: EpisodeUnit[];
  events: EpisodeEvent[];
  wind: { speed: number; dir: number }; // m/s, meteorological "from" direction in degrees
  metrics: { burned_ha: number; value_lost: number; [extra: string]: number };
}

export interface EpisodeHeader {
  map_id: string;
  policy: string;
  seed: number;
  config: Record<string, unknown>;
  start_hour: number;
}

export interface EpisodeFile {
  contract_version: number;
  header: EpisodeHeader;
  frames: EpisodeFrame[];
}

export const cellIndex = (row: number, col: number): number => row * MAP_CELLS + col;
export const cellRow = (index: number): number => Math.floor(index / MAP_CELLS);
export const cellCol = (index: number): number => index % MAP_CELLS;
