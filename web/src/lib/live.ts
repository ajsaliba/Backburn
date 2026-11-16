// Live mode (PROJECT.md §10.1, D124): the viewer watches the Python simulator while it runs.
//
// `uv run python -m src.server.live` runs a WildfireEnv step by step and streams every frame as soon as it is
// computed (Server-Sent Events, src/server/live.py). Nothing here is pre-recorded or computed in the browser: the map
// file (terrain, the road lines the trucks drive on, flaming minutes) and every frame come from the running simulator.
// The frames arrive one decision (5 sim-minutes) at a time; after each batch the caller rebuilds its Replay from all
// frames received so far, the same way a recorded episode is opened (lib/data.ts openEpisode).
//
// Open it with ?live=1&tile=<tile>&policy=nearest|random|do_nothing&seed=<n>[&speed=<sim-minutes per second>][&hour=<start hour>].
// The dev server and `vite preview` forward /api to the live server (vite.config.ts).

import type { MapFile } from "./data";

const API = "/api";

export interface LiveOptions {
  tile?: string; // a training or validation tile (never test); none = a sampled training tile
  policy: string; // a baseline of src/baselines/simple.py
  seed: number;
  speed?: number; // sim-minutes streamed per second (server default 2)
  hour?: number; // local start hour in [0, 24) (D171); none = the scenario's own sampled hour
  ignition?: [number, number]; // window cell [row, col] to ignite instead of the sampled one (V5, D197)
  wind?: { speed: number; dir: number }; // m/s and degrees FROM, instead of the sampled wind (V5, D197)
  paused?: boolean; // the setup view: the server prepares the episode and runs nothing
}

/** The episode as received so far: the same raw shape as a recorded file (format v2). */
export interface LiveEpisode {
  format_version: number;
  contract_version: number;
  header: Record<string, unknown>;
  frames: Record<string, unknown>[];
  ending: Record<string, unknown> | null;
}

export interface LiveSession {
  id: string;
  runId: string;
  map: MapFile;
  /** Send a command to the simulator (pause, resume, speed in sim-minutes per second). */
  command(cmd: "pause" | "resume" | "speed", value?: number): Promise<void>;
  /** A wind shift in the next sim-minute (m/s, degrees FROM), through the simulator's own scheduled shift (D197). */
  windShift(speed: number, dir: number): Promise<void>;
  close(): void;
}

async function post<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(`${url}: ${(data as { error?: string }).error ?? `HTTP ${res.status}`}`);
  return data as T;
}

/**
 * Start a live episode. `onUpdate` is called after every batch of frames with the whole episode so far (and `done`
 * once the simulator has sent the ending); `onError` if the stream breaks.
 */
export async function startLive(opts: LiveOptions, onUpdate: (episode: LiveEpisode, done: boolean) => void, onError: (message: string) => void): Promise<LiveSession> {
  let started: { session_id: string; run_id: string; map_id: string };
  try {
    started = await post(`${API}/live`, opts);
  } catch (e) {
    throw new Error(`Could not start a live episode (is the simulator running? uv run python -m src.server.live). ${e}`);
  }
  const id = started.session_id;
  const res = await fetch(`${API}/live/${id}/map`);
  if (!res.ok) throw new Error(`live map: HTTP ${res.status}`);
  const map = (await res.json()) as MapFile;

  const episode: LiveEpisode = { format_version: 2, contract_version: 2, header: {}, frames: [], ending: null };
  const source = new EventSource(`${API}/live/${id}/events`);
  let done = false;
  source.addEventListener("header", (e) => {
    const data = JSON.parse((e as MessageEvent).data);
    episode.format_version = data.format_version;
    episode.contract_version = data.contract_version;
    episode.header = data.header;
  });
  source.addEventListener("frames", (e) => {
    episode.frames.push(...JSON.parse((e as MessageEvent).data));
    onUpdate(episode, false);
  });
  source.addEventListener("ending", (e) => {
    episode.ending = JSON.parse((e as MessageEvent).data);
    done = true;
    source.close();
    onUpdate(episode, true);
  });
  source.onerror = () => {
    if (done) return;
    source.close();
    onError("The live simulator stopped sending frames (server closed or restarted).");
  };
  return {
    id,
    runId: started.run_id,
    map,
    command: async (cmd, value) => {
      await post(`${API}/live/${id}/cmd`, { cmd, value });
    },
    windShift: async (speed, dir) => {
      await post(`${API}/live/${id}/cmd`, { cmd: "wind", speed, dir });
    },
    close: () => source.close(),
  };
}

/**
 * The setup view (V5, D197): the simulator prepares the episode on the chosen tile, seed and hour and runs nothing;
 * the viewer gets the map and frame 0 exactly as `env.reset` recorded them, so the user can explore the real window
 * and click where the fire starts. The run itself is a new start with the same tile, seed and hour (same window).
 */
export async function prepareLive(opts: LiveOptions): Promise<{ map: MapFile; episode: LiveEpisode; runId: string }> {
  let started: { session_id: string; run_id: string };
  try {
    started = await post(`${API}/live`, { ...opts, paused: true });
  } catch (e) {
    throw new Error(`Could not prepare a live episode (is the simulator running? uv run python -m src.server.live). ${e}`);
  }
  const [mapRes, firstRes] = await Promise.all([fetch(`${API}/live/${started.session_id}/map`), fetch(`${API}/live/${started.session_id}/first`)]);
  if (!mapRes.ok || !firstRes.ok) throw new Error(`live setup: HTTP ${mapRes.status} / ${firstRes.status}`);
  const map = (await mapRes.json()) as MapFile;
  const first = (await firstRes.json()) as { format_version: number; contract_version: number; header: Record<string, unknown>; frame: Record<string, unknown> };
  const episode: LiveEpisode = { format_version: first.format_version, contract_version: first.contract_version, header: first.header, frames: [first.frame], ending: null };
  return { map, episode, runId: started.run_id };
}
