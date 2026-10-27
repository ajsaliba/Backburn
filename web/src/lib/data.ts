// Loading the static demo data (web/public/data/, written by scripts/make_sample_episode.py).
// Same shapes as the future FastAPI routes (PROJECT.md §10.1), so switching to the server later
// only means changing BASE.

import type { EpisodeFile } from "../contract";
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

export const loadMap = (mapId: string) => getJson<MapFile>(`${BASE}/maps/${mapId}.json`);

/** Episodes are gzipped JSON; the browser's DecompressionStream unzips them (no library needed). */
export async function loadEpisode(runId: string): Promise<EpisodeFile> {
  const res = await fetch(`${BASE}/runs/${runId}.json.gz`);
  if (!res.ok || !res.body) throw new Error(`episode ${runId}: HTTP ${res.status}`);
  // Some static servers already send Content-Encoding: gzip and the browser has unzipped it.
  const bytes = new Uint8Array(await res.clone().arrayBuffer());
  const isGzip = bytes[0] === 0x1f && bytes[1] === 0x8b;
  const text = isGzip
    ? await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text()
    : new TextDecoder().decode(bytes);
  return hideDisabledDrones(JSON.parse(text) as EpisodeFile);
}

/** v1 masks the drones (configs/units.yaml drone.enabled = false). Episodes say so in header.config.drones_enabled;
 * we drop their entries here, in one place, so the 3D scene, labels, roster and legend never show idle drones.
 * Older episodes without the flag are left unchanged. */
function hideDisabledDrones(ep: EpisodeFile): EpisodeFile {
  const config = ep.header.config as { drones_enabled?: boolean } | undefined;
  if (config?.drones_enabled !== false) return ep;
  for (const frame of ep.frames) {
    frame.units = frame.units.filter((u) => u.type !== "drone");
    if (frame.events) frame.events = frame.events.filter((e) => !String((e as { unit?: string }).unit ?? "").startsWith("drone"));
  }
  return ep;
}
