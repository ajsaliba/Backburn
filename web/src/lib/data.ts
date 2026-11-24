// Loading the static demo data (web/public/data/, written by scripts/make_sample_episode.py).
// Same shapes as the future FastAPI routes (PROJECT.md §10.1), so switching to the server later
// only means changing BASE.

import { normaliseEpisode, type Episode } from "./episode";
import type { RoadPiece } from "./roads";

const BASE = `${import.meta.env.BASE_URL}data`;

export interface RunEntry {
  id: string;
  map: string;
  policy: string;
  seed: number;
  split?: string; // "train" | "val" — test tiles never appear in the viewer
  sim_version?: number; // simulator that produced the run (configs/sim.yaml)
  metrics: Record<string, number | boolean>;
}

export interface MapFile {
  id: string;
  name: string;
  size: [number, number];
  cell_m: number;
  bbox: [number, number, number, number];
  fuel_keys: string[];
  meta: {
    staging?: [number, number];
    heli_base?: [number, number];
    dip_sites?: [number, number][];
    water_points?: [number, number][];
    /** Real places (D101, real tiles only): the nearest air base and the off-map dip sites, nearest first. */
    places?: {
      helibase?: { name: string; x: number; y: number; dist_km: number };
      dip_sites?: { name: string; kind: string; x: number; y: number; dist_km: number }[];
    };
    [key: string]: unknown;
  };
  layers: {
    elevation: number[];
    landcover: number[];
    fuel: number[];
    canopy: number[];
    value: number[];
    water_point: number[];
    dip_site: number[];
    flaming_min?: number[]; // the simulator's flaming minutes per cell (D123); absent in older map files
  };
  /** Optional, viewer only (D93): OpenStreetMap roads cut to the window, episode metres (lib/roads.ts). */
  roads?: RoadPiece[];
}

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  return (await res.json()) as T;
}

export const listRuns = () => getJson<RunEntry[]>(`${BASE}/runs/index.json`);

/** One tile's names and profile (scripts/tile_profiles.py, V2.5): metadata for the tile picker. Train + val tiles only. */
export interface TileProfile {
  tile_id: string;
  split: string;
  place: string; // nearest OpenStreetMap place, "" if none
  caza: string;
  governorate: string;
  landcover_pct: Record<string, number>;
  elevation_m: { min: number; p2: number; p98: number; max: number };
  villages: number;
  village_names: string[];
  type: string; // "reserve / forest" | "forest + villages" | "farmland + scrub"
}
export const listTiles = () => getJson<{ tiles: TileProfile[] }>(`${BASE}/tiles.json`).then((f) => f.tiles);

export const loadMap = (mapId: string) => getJson<MapFile>(`${BASE}/maps/${mapId}.json`);

/** Episodes are gzipped JSON; the browser's DecompressionStream unzips them (no library needed). Returns the raw file:
 * `openEpisode` turns it into the viewer's one shape once the map (window size) is known. */
export async function loadEpisode(runId: string): Promise<Record<string, unknown>> {
  const res = await fetch(`${BASE}/runs/${runId}.json.gz`);
  if (!res.ok || !res.body) throw new Error(`episode ${runId}: HTTP ${res.status}`);
  // Some static servers already send Content-Encoding: gzip and the browser has unzipped it.
  const bytes = new Uint8Array(await res.clone().arrayBuffer());
  const isGzip = bytes[0] === 0x1f && bytes[1] === 0x8b;
  const text = isGzip
    ? await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text()
    : new TextDecoder().decode(bytes);
  return JSON.parse(text) as Record<string, unknown>;
}

/** The raw episode + its map file → the viewer's episode (lib/episode.ts), checked against the map. */
export function openEpisode(raw: Record<string, unknown>, map: MapFile): Episode {
  const [rows, cols] = map.size; // window_cells × window_cells (192 since D89)
  if (rows !== cols || map.layers.fuel.length !== rows * cols) throw new Error(`map ${map.id} is not square: ${rows}×${cols}, ${map.layers.fuel.length} cells`);
  const ep = normaliseEpisode(raw, rows, map.cell_m);
  if (ep.contractVersion !== 1 && ep.contractVersion !== 2 && ep.contractVersion !== 3) throw new Error(`This episode uses contract v${ep.contractVersion}, the viewer reads v1, v2 and v3.`);
  if (ep.formatVersion > 2) throw new Error(`This episode uses format v${ep.formatVersion}, the viewer reads up to v2.`);
  if (ep.header.windowCells !== null && ep.header.windowCells !== rows) throw new Error(`episode window ${ep.header.windowCells} cells, map file ${rows}`);
  return hideDisabledDrones(ep);
}

/** v1 masks the drones (configs/units.yaml drone.enabled = false). Episodes say so in header.config.drones_enabled;
 * we drop their entries here, in one place, so the 3D scene, labels, roster and legend never show idle drones.
 * Episodes without the flag (v2: drones are visible scouts, D106) are left unchanged. */
function hideDisabledDrones(ep: Episode): Episode {
  const config = ep.header.config as { drones_enabled?: boolean };
  if (config.drones_enabled !== false) return ep;
  for (const frame of ep.frames) {
    frame.units = frame.units.filter((u) => u.type !== "drone");
    frame.events = frame.events.filter((e) => !String(e.unit ?? "").startsWith("drone"));
    if (frame.decision) frame.decision.units = frame.decision.units.filter((d) => !d.id.startsWith("drone"));
  }
  return ep;
}
