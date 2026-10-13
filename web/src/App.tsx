// Wildfire Commander replay viewer (PROJECT.md §9). Loads the run list, then the chosen episode
// and its map, and plays it in 2.5D. Works from static files only — no backend needed for the demo.

import { useCallback, useEffect, useRef, useState } from "react";
import type { Playhead } from "./components/Director";
import { Legend, MetricsPanel, Timeline } from "./components/Hud";
import Scene, { type SceneOptions } from "./components/Scene";
import { CONTRACT_VERSION, MAP_CELLS } from "./contract";
import { listRuns, loadEpisode, loadMap, type MapFile, type RunEntry } from "./lib/data";
import { Replay } from "./lib/replay";

// Deep links for demos/screenshots: ?run=<id>&t=<minute>&paused=1
const params = new URLSearchParams(window.location.search);
const START_T = Number(params.get("t") ?? 0);
const START_PAUSED = params.get("paused") === "1";

interface Loaded {
  run: RunEntry;
  map: MapFile;
  replay: Replay;
}

export default function App() {
  const [runs, setRuns] = useState<RunEntry[]>([]);
  const [runId, setRunId] = useState<string>("");
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [error, setError] = useState<string>("");
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [options, setOptions] = useState<SceneOptions>({ exaggeration: 1.5, showSectors: false, showLabels: true, showVegetation: true });
  const playhead = useRef<Playhead>({ position: 0, playing: true, speed: 5 });

  useEffect(() => {
    listRuns()
      .then((list) => {
        setRuns(list);
        const wanted = params.get("run");
        if (list.length) setRunId(list.find((r) => r.id === wanted)?.id ?? list[0].id);
      })
      .catch((e) => setError(`Could not load runs/index.json — run scripts/make_sample_episode.py (${e})`));
  }, []);

  useEffect(() => {
    if (!runId) return;
    const run = runs.find((r) => r.id === runId);
    if (!run) return;
    let cancelled = false;
    Promise.all([loadEpisode(run.id), loadMap(run.map)])
      .then(([episode, map]) => {
        if (cancelled) return;
        if (episode.contract_version !== CONTRACT_VERSION) {
          setError(`Episode contract v${episode.contract_version} ≠ viewer v${CONTRACT_VERSION}`);
          return;
        }
        const nonfuel = Uint8Array.from(map.layers.fuel, (f) => (f < 0 ? 1 : 0));
        if (nonfuel.length !== MAP_CELLS * MAP_CELLS) throw new Error("map is not 128×128");
        const start = Math.max(0, Math.min(episode.frames.length - 1, episode.frames.findIndex((f) => f.t >= START_T)));
        playhead.current = { ...playhead.current, position: start, playing: !START_PAUSED };
        setFrame(start);
        setLoaded({ run, map, replay: new Replay(episode, nonfuel) });
      })
      .catch((e) => setError(String(e)));
    return () => {
      cancelled = true;
    };
  }, [runId, runs]);

  const onTick = useCallback((f: number) => {
    setFrame(f);
    setPlaying(playhead.current.playing);
  }, []);
  const syncPlayhead = useCallback(() => setPlaying(playhead.current.playing), []);
  const toggle = (key: keyof SceneOptions) => setOptions((o) => ({ ...o, [key]: !o[key] }));

  return (
    <div className="flex h-full flex-col">
      <header className="flex flex-wrap items-center gap-3 border-b border-white/10 bg-panel px-4 py-2">
        <h1 className="text-base font-semibold">
          <span className="text-ember">●</span> Wildfire Commander — replay
        </h1>
        <select
          className="max-w-[28rem] rounded bg-white/10 px-2 py-1 text-sm"
          value={runId}
          onChange={(e) => setRunId(e.target.value)}
          aria-label="Episode"
        >
          {runs.map((r) => (
            <option key={r.id} value={r.id} className="bg-panel">
              {r.policy} · seed {r.seed} · {r.map} · {String(r.metrics.burned_ha)} ha
            </option>
          ))}
        </select>
        <div className="ml-auto flex items-center gap-3 text-xs text-white/70">
          <label className="flex items-center gap-1">
            relief ×
            <input
              type="range"
              min={1}
              max={3}
              step={0.25}
              value={options.exaggeration}
              onChange={(e) => setOptions((o) => ({ ...o, exaggeration: Number(e.target.value) }))}
            />
          </label>
          {(["showVegetation", "showLabels", "showSectors"] as const).map((k) => (
            <label key={k} className="flex items-center gap-1">
              <input type="checkbox" checked={options[k]} onChange={() => toggle(k)} />
              {{ showVegetation: "trees", showLabels: "labels", showSectors: "sectors" }[k]}
            </label>
          ))}
        </div>
      </header>

      {error && <div className="bg-red-900/60 px-4 py-2 text-sm">{error}</div>}

      <main className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <section className="relative min-h-[50vh] flex-1">
          {loaded ? (
            <Scene map={loaded.map} replay={loaded.replay} playhead={playhead} options={options} onTick={onTick} />
          ) : (
            <div className="flex h-full items-center justify-center text-white/50">Loading…</div>
          )}
          <div className="pointer-events-none absolute bottom-2 left-3 rounded bg-black/50 px-2 py-1">
            <Legend />
          </div>
        </section>
        {loaded && (
          <aside className="w-full overflow-y-auto border-l border-white/10 bg-panel p-3 lg:w-[22rem]">
            <MetricsPanel replay={loaded.replay} frame={frame} policy={loaded.run.policy} />
            <p className="mt-3 text-[11px] leading-snug text-white/40">
              Map {loaded.map.name}. Drag to rotate, scroll to zoom, right-drag to pan. Trees, houses and units are drawn larger
              than life so they stay visible; physics runs on 30 m cells.
            </p>
          </aside>
        )}
      </main>
      {loaded && <Timeline replay={loaded.replay} playhead={playhead} frame={frame} playing={playing} onChange={syncPlayhead} />}
    </div>
  );
}
