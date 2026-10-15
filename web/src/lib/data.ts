// Loading the static demo data (web/public/data/, written by scripts/make_sample_episode.py).
// Same shapes as the future FastAPI routes (PROJECT.md §10.1), so switching to the server later
// only means changing BASE.

import type { EpisodeFile } from "../contract";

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
  return JSON.parse(text) as EpisodeFile;
}
