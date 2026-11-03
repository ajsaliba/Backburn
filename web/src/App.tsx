// Wildfire Commander replay viewer (PROJECT.md §9). Loads the run list, then the chosen episode
// and its map, and plays it in 2.5D. Works from static files only — no backend needed for the demo.
//
// Layout: top bar (episode, display options, help) · 3D view with floating cards (incident clock +
// wind, camera controls, legend, cursor readout, "following" chip) · side panel (situation, chart,
// resources) · transport bar (play, step, timeline, speed).
// Keyboard: Space play/pause · , / . step one minute · H help · (camera keys: see CameraRig.tsx).

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Playhead } from "./components/Director";
import { clock, IncidentCard, Legend } from "./components/Hud";
import LabelDeclutter from "./components/LabelDeclutter";
import { IconClose, IconCompass, IconDroplet, IconFlame, IconHeli, IconHelp, IconLayers, IconMap, IconTarget, Logo } from "./components/icons";
import EpisodePicker from "./components/EpisodePicker";
import { ENDING, hectares, mapLabel, mapTitle, unitShortName } from "./lib/labels";
import Scene, { type SceneOptions } from "./components/Scene";
import { RideCard, SensorPanel, ViewButtons } from "./components/RidePanels";
import { Dock, Sidebar, type SidebarTab } from "./components/Shell";
import type { SensorMode } from "./lib/selection";
import { makeCameraBus } from "./lib/camera";
import { listRuns, loadEpisode, loadMap, openEpisode, type MapFile, type RunEntry } from "./lib/data";
import { FLAGS } from "./lib/perf";
import { higher, lower, QUALITY_LEVELS, type Quality } from "./lib/quality";
import { startLive, type LiveSession } from "./lib/live";
import { Replay } from "./lib/replay";

// Deep links for demos/screenshots: ?run=<id>&t=<minute>&paused=1&view=fire|helibase|reservoir&follow=heli_1&quality=low|medium|high
const params = new URLSearchParams(window.location.search);
const START_T = Number(params.get("t") ?? 0);
// Built with `vite build --mode site`: the copy inside the project website (/simulator/, D97), which names the project only.
const IN_SITE = import.meta.env.MODE === "site";
const START_PAUSED = params.get("paused") === "1";
const START_QUALITY = (["auto", "low", "medium", "high"] as const).find((q) => q === params.get("quality")) ?? "auto"; // ?quality=low|medium|high
// Live mode (D124): ?live=1&tile=<tile>&policy=<baseline>&seed=<n>[&speed=<sim-min/s>] watches the running simulator.
const LIVE = params.get("live") === "1";

interface Loaded {
  run: RunEntry;
  map: MapFile;
  replay: Replay;
}

/** Ignore shortcuts while the user types in a form control. */
const typing = () => {
  const el = document.activeElement;
  return el instanceof HTMLInputElement || el instanceof HTMLSelectElement || el instanceof HTMLTextAreaElement;
};

export default function App() {
  const [runs, setRuns] = useState<RunEntry[]>([]);
  const [runId, setRunId] = useState<string>("");
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>("");
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [help, setHelp] = useState(false);
  const [options, setOptions] = useState<SceneOptions>({ exaggeration: 1.5, showSectors: false, showHistory: true, showPeaks: true, map2d: params.get("map") === "2d", showWind: params.get("wind") === "1", showLabels: true, showVegetation: true, bloom: true, quality: START_QUALITY });
  // Auto quality: start at Medium; PerformanceMonitor steps down below 30 FPS, up above 58 FPS — but never up
  // again after a step down, so it settles instead of oscillating (each step rebuilds the trees).
  const [autoLevel, setAutoLevel] = useState<Quality>("medium");
  const [sensor, setSensor] = useState<SensorMode>((["eo", "ir", "off"] as const).find((m) => m === params.get("sensor")) ?? "eo"); // followed aircraft's camera (D129), ?sensor=ir|off
  const [, redraw] = useState(0); // camera-view buttons: show the new choice at once
  const [tab, setTab] = useState<SidebarTab>("command"); // sidebar tab (D132)
  const stepped = useRef(false);
  const onAuto = useMemo(
    () => ({
      decline: () => {
        stepped.current = true;
        setAutoLevel(lower);
      },
      incline: () => {
        if (!stepped.current) setAutoLevel(higher);
      },
    }),
    [],
  );
  const level: Quality = options.quality === "auto" ? autoLevel : options.quality;
  const [glLost, setGlLost] = useState(false);
  const playhead = useRef<Playhead>({ position: 0, playing: true, speed: 5 });
  const bus = useRef(makeCameraBus()).current; // camera requests from buttons / clicks
  // The followed unit is set inside the 3D scene (a click) or by a deep link; while paused nothing else re-renders App,
  // so check 4 times a second and redraw when it changes (the chip, ride card and sensor panel then appear).
  useEffect(() => {
    let last = "";
    const id = window.setInterval(() => {
      const now = bus.follow?.name ?? "";
      if (now !== last) {
        last = now;
        redraw((k) => k + 1);
      }
    }, 250);
    return () => window.clearInterval(id);
  }, [bus]);
  const hover = useRef<HTMLDivElement>(null); // "what's under the cursor" readout

  useEffect(() => {
    listRuns()
      .then((list) => {
        setRuns(list);
        const wanted = params.get("run");
        if (LIVE) return; // the live episode is loaded by the effect below, not from the list
        if (list.length) setRunId(list.find((r) => r.id === wanted)?.id ?? list[0].id);
        else setLoading(false);
      })
      .catch((e) => {
        setError(`Could not load the run list (runs/index.json). Generate demo data with scripts/make_sample_episode.py. ${e}`);
        setLoading(false);
      });
  }, []);

  useEffect(() => {
    if (!runId) return;
    const run = runs.find((r) => r.id === runId);
    if (!run) return;
    let cancelled = false;
    setLoading(true);
    setError("");
    Promise.all([loadEpisode(run.id), loadMap(run.map)])
      .then(([raw, map]) => {
        if (cancelled) return;
        const episode = openEpisode(raw, map); // throws a readable message on a version / size mismatch
        const nonfuel = Uint8Array.from(map.layers.fuel, (f) => (f < 0 ? 1 : 0));
        const start = Math.max(0, Math.min(episode.frames.length - 1, episode.frames.findIndex((f) => f.t >= START_T)));
        playhead.current = { ...playhead.current, position: start, playing: !START_PAUSED };
        bus.follow = null;
        setFrame(start);
        setPlaying(!START_PAUSED);
        setLoaded({ run, map, replay: new Replay(episode, nonfuel, map.layers.landcover, map.layers.flaming_min) });
        const view = params.get("view");
        if (view === "fire" || view === "helibase" || view === "reservoir" || view === "overview" || view === "top") {
          bus.preset = view;
          bus.snap = true;
        }
      })
      .catch((e) => setError(String(e)))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [runId, runs, bus]);

  // Live mode (D124): every batch of frames from the simulator becomes a new Replay of all frames so far; the playhead
  // keeps its place (it plays up to the newest frame and waits there for the next decision).
  useEffect(() => {
    if (!LIVE) return;
    let session: LiveSession | null = null;
    let cancelled = false;
    setLoading(true);
    const policy = params.get("policy") ?? "nearest";
    const seed = Number(params.get("seed") ?? 0);
    const speed = params.get("speed") ? Number(params.get("speed")) : undefined;
    startLive(
      { tile: params.get("tile") ?? undefined, policy, seed, speed },
      (raw, done) => {
        if (cancelled || !session) return;
        const map = session.map;
        const episode = openEpisode(raw as unknown as Record<string, unknown>, map);
        const nonfuel = Uint8Array.from(map.layers.fuel, (f) => (f < 0 ? 1 : 0));
        const replay = new Replay(episode, nonfuel, map.layers.landcover, map.layers.flaming_min, !done);
        const run: RunEntry = { id: session.runId, map: map.id, policy, seed, split: "live", metrics: {} };
        setLoaded({ run, map, replay });
        setLoading(false);
      },
      (message) => !cancelled && setError(message),
    )
      .then((s) => {
        if (cancelled) s.close();
        session = s;
        bus.follow = null;
        playhead.current = { ...playhead.current, position: 0, playing: !START_PAUSED };
      })
      .catch((e) => {
        setError(String(e));
        setLoading(false);
      });
    return () => {
      cancelled = true;
      session?.close();
    };
  }, [bus]);

  const onTick = useCallback((f: number) => {
    setFrame(f);
    setPlaying(playhead.current.playing);
  }, []);
  const syncPlayhead = useCallback(() => {
    setPlaying(playhead.current.playing);
    setFrame(Math.floor(playhead.current.position));
  }, []);

  // Deep link ?follow=<unit id>: once the unit exists in the scene, zoom in on it and follow it.
  useEffect(() => {
    const id = params.get("follow");
    if (!loaded || !id) return;
    let raf = 0;
    const poll = () => {
      const unit = bus.units.get(id);
      if (!unit) return void (raf = requestAnimationFrame(poll));
      bus.follow = unit;
      const ride = params.get("ride"); // ?ride=chase|cockpit (D129)
      if (ride === "chase" || ride === "cockpit") bus.view = ride;
      bus.goal = { target: unit.position.clone(), distance: 420 };
      bus.snap = true;
    };
    poll();
    return () => cancelAnimationFrame(raf);
  }, [loaded, bus]);

  // Playback shortcuts (camera keys live in CameraRig).
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (typing() || !loaded) return;
      const p = playhead.current;
      const last = loaded.replay.length - 1;
      if (e.key === " ") {
        e.preventDefault();
        if (p.position >= last) p.position = 0;
        p.playing = !p.playing;
      } else if (e.key === "," || e.key === ".") {
        p.position = Math.max(0, Math.min(last, Math.floor(p.position) + (e.key === "," ? -1 : 1)));
        p.playing = false;
      } else if (e.key === "h" || e.key === "?") {
        setHelp((h) => !h);
        return;
      } else if (e.key === "Escape") {
        setHelp(false);
        return;
      } else return;
      syncPlayhead();
    };
    window.addEventListener("keydown", down);
    return () => window.removeEventListener("keydown", down);
  }, [loaded, syncPlayhead]);

  const followed = bus.follow?.name ?? null; // re-read on every (throttled) render

  return (
    <div className="flex h-full flex-col bg-bg text-fg">
      <TopBar
        runs={runs}
        runId={runId}
        setRunId={setRunId}
        options={options}
        setOptions={setOptions}
        onHelp={() => setHelp(true)}
        mapName={loaded ? mapTitle(loaded.map) : undefined}
        span={loaded ? `${clock(loaded.replay.startHour)} – ${clock(loaded.replay.hourAt(loaded.replay.frames.length - 1))}` : undefined}
        live={loaded ? !loaded.replay.complete : false}
      />

      {/* Workspace (D132): the view and its dock on the left, the console sidebar full height on the right. */}
      <main className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <section className="relative min-h-[50vh] flex-1 overflow-hidden">
          {loaded && <Scene map={loaded.map} replay={loaded.replay} playhead={playhead} options={options} bus={bus} hover={hover} onTick={onTick} level={level} onAuto={options.quality === "auto" ? onAuto : undefined} onContextLost={setGlLost} sensor={sensor} />}
          {glLost && (
            <div className="absolute inset-0 z-30 grid place-items-center bg-bg/70 p-4 text-center backdrop-blur-xs">
              <div className="glass max-w-sm p-5">
                <h2 className="text-xl">Graphics context lost</h2>
                <p className="mt-1 text-[12.5px] text-muted">The GPU driver reset the 3D view. It may come back by itself; if not, reload (try Display › Quality › Low).</p>
                <button className="btn-primary mt-4" onClick={() => window.location.reload()}>Reload</button>
              </div>
            </div>
          )}
          {FLAGS.perf && (
            <div id="perf-overlay" className="pointer-events-none absolute left-2 top-2 z-20 rounded-sm bg-black/70 px-2 py-1 font-mono text-[11px] text-white">
              measuring…
            </div>
          )}

          {loading && (
            <div className="absolute inset-0 z-20 flex flex-col items-center justify-center gap-3 bg-bg/80 backdrop-blur-xs">
              <svg className="spinner" width="28" height="28" viewBox="0 0 24 24" fill="none" aria-hidden>
                <circle cx="12" cy="12" r="10" stroke="var(--line)" strokeWidth="2.5" />
                <path d="M22 12a10 10 0 0 0-10-10" stroke="var(--accent)" strokeWidth="2.5" strokeLinecap="round" />
              </svg>
              <div className="text-[13px] text-muted">Loading episode and terrain…</div>
            </div>
          )}
          {error && (
            <div role="alert" className="absolute inset-x-0 top-4 z-30 mx-auto w-fit max-w-xl rounded-xl border border-danger/40 bg-surface px-4 py-3 text-[13px] shadow-float">
              <div className="font-semibold text-danger">Something went wrong</div>
              <div className="mt-0.5 text-muted">{error}</div>
            </div>
          )}

          {loaded && (
            <>
              {/* right-16 on phones: the card stays clear of the camera toolbar */}
              <div className="pointer-events-none absolute left-3 top-3 right-16 z-10 *:pointer-events-auto sm:right-auto">
                <IncidentCard replay={loaded.replay} frame={frame} bus={bus} />
              </div>

              <div className="glass absolute right-3 top-3 z-10 flex flex-col gap-0.5 p-1">
                <button className="icon-btn" data-tip="Overview" aria-label="Overview" onClick={() => (bus.preset = "overview")}>
                  <IconMap />
                </button>
                <button className="icon-btn" data-tip="Go to the fire" aria-label="Go to the fire" onClick={() => (bus.preset = "fire")}>
                  <IconFlame />
                </button>
                <button className="icon-btn" data-tip="Helibase" aria-label="Fly to the helibase" onClick={() => (bus.preset = "helibase")}>
                  <IconHeli />
                </button>
                <button className="icon-btn" data-tip="Reservoir (dip site)" aria-label="Fly to the reservoir" onClick={() => (bus.preset = "reservoir")}>
                  <IconDroplet />
                </button>
                <div className="mx-1.5 my-0.5 h-px bg-line-soft" />
                <button className="icon-btn" data-tip="North up" aria-label="North up" onClick={() => (bus.preset = "north")}>
                  <span ref={(el) => (bus.compass = el)} className="inline-flex">
                    <IconCompass size={18} />
                  </span>
                </button>
                <div className="mx-1.5 my-0.5 h-px bg-line-soft" />
                <button className="icon-btn" data-tip="Controls & shortcuts (H)" aria-label="Help" onClick={() => setHelp(true)}>
                  <IconHelp />
                </button>
              </div>

              {followed && (
                <div className="glass absolute left-1/2 top-3 z-10 flex -translate-x-1/2 items-center gap-2 py-1.5 pl-3 pr-1.5 text-[12.5px]">
                  <IconTarget size={14} className="text-accent-ink" />
                  Following <span className="font-medium">{unitShortName(followed)}</span>
                  <ViewButtons bus={bus} onChange={() => redraw((k) => k + 1)} />
                  <button className="icon-btn h-6 w-6" aria-label="Stop following" onClick={() => (bus.follow = null)}>
                    <IconClose size={13} />
                  </button>
                </div>
              )}

              {/* Episode ending banner (format v2 `ending`, D104), once the playhead reaches the end. */}
              {loaded && loaded.replay.complete && loaded.replay.frames[Math.min(frame, loaded.replay.frames.length - 1)].t >= loaded.replay.ending.t && (
                <div
                  role="status"
                  className={`glass absolute left-1/2 z-10 -translate-x-1/2 px-3 py-1.5 text-[12.5px] ${followed ? "top-14" : "top-3"} ${loaded.replay.ending.reason === "escaped" ? "text-danger" : loaded.replay.ending.reason === "fire_out" ? "text-success" : "text-warning"}`}
                >
                  <span className="font-semibold">{(ENDING[loaded.replay.ending.reason] ?? { title: loaded.replay.ending.reason }).title}</span>
                  <span className="text-muted"> · {ENDING[loaded.replay.ending.reason]?.line}</span>
                </div>
              )}

              {options.showLabels && <LabelDeclutter />}
              {followed && <RideCard />}
              {/* 2D topographic map / 3D view (D130) */}
              <div className="glass absolute bottom-[4.6rem] right-3 z-10 flex p-0.5 text-[12px]" role="group" aria-label="Map or 3D view">
                {([false, true] as const).map((flat) => (
                  <button
                    key={String(flat)}
                    className={`rounded px-2.5 py-1 ${options.map2d === flat ? "bg-fg text-bg" : "text-muted hover:text-fg"}`}
                    onClick={() => setOptions((o) => ({ ...o, map2d: flat }))}
                  >
                    {flat ? "2D" : "3D"}
                  </button>
                ))}
              </div>
              {followed && loaded && (
                <SensorPanel
                  mode={sensor}
                  setMode={setSensor}
                  clock={(() => {
                    const h = loaded.replay.hourAt(frame);
                    return `${String(Math.floor(h)).padStart(2, "0")}:${String(Math.floor((h % 1) * 60)).padStart(2, "0")} LOCAL`;
                  })()}
                />
              )}
              {/* Scale bar at the orbit point (true-size scene, REALISM_BRIEF Part C) */}
              <div ref={(el) => (bus.scaleBar = el)} className="glass pointer-events-none absolute bottom-3 right-3 z-10 flex flex-col items-start gap-0.5 px-2.5 py-1.5" aria-label="Scale bar">
                <span className="block h-1.5 border-x-2 border-b-2 border-fg" style={{ width: 60 }} />
                <span className="font-mono text-[10.5px] text-fg">…</span>
              </div>
              <div className="pointer-events-none absolute bottom-3 left-3 z-10 flex flex-col items-start gap-2 *:pointer-events-auto">
                <div ref={hover} className="glass px-2.5 py-1 font-mono text-[11px] text-fg empty:hidden" />
                <Legend unitTypes={loaded ? (["heli", "crew", "drone"] as const).filter((t) => loaded.replay.frames[0]?.units.some((u) => u.type === t)) : undefined} />
              </div>
            </>
          )}
        </section>

          {loaded && <Dock replay={loaded.replay} map={loaded.map} frame={frame} playing={playing} playhead={playhead} onChange={syncPlayhead} followed={followed} />}
        </div>

        {loaded && (
          <Sidebar
            tab={tab}
            setTab={setTab}
            replay={loaded.replay}
            map={loaded.map}
            mapName={mapTitle(loaded.map)}
            run={loaded.run}
            frame={frame}
            bus={bus}
            followed={followed}
            options={options}
            setOptions={setOptions}
          />
        )}
      </main>

      {help && <HelpDialog onClose={() => setHelp(false)} />}
    </div>
  );
}

// ---------------------------------------------------------------- top bar

interface TopBarProps {
  runs: RunEntry[];
  runId: string;
  setRunId: (id: string) => void;
  options: SceneOptions;
  setOptions: React.Dispatch<React.SetStateAction<SceneOptions>>;
  onHelp: () => void;
  mapName?: string;
  span?: string; // simulated local time covered by the episode
  live?: boolean; // a live episode still running (D124)
}

function TopBar({ runs, runId, setRunId, options, setOptions, onHelp, mapName, span, live }: TopBarProps) {
  const run = runs.find((r) => r.id === runId);
  // Laid out like the website's header (site/client/src/components/Header.tsx): the mark on the left, the episode in
  // the middle, the actions on the right; ivory bar, soft bottom line.
  return (
    <header className="relative z-30 flex h-16 shrink-0 items-center gap-3 border-b border-line-soft bg-bg px-4 sm:gap-4 sm:px-5">
      {IN_SITE ? (
        <a href="../" aria-label="Wildfire RL, project site" className="rounded-lg">
          <Logo />
        </a>
      ) : (
        <Logo />
      )}
      <span className="hidden rounded-md border border-line-soft bg-panel px-2 py-0.5 text-[12px] font-medium text-muted md:inline">{IN_SITE ? "Live viewer" : "Live viewer · COE550"}</span>
      <div className="mx-1 hidden h-7 w-px bg-line-soft sm:block" />
      <div className="flex min-w-0 items-center gap-2">
        <span className="eyebrow hidden xl:inline">Episode</span>
        <EpisodePicker runs={runs} value={runId} onChange={setRunId} />
      </div>
      {run && (
        <span className="hidden items-center gap-1.5 text-[12.5px] text-muted 2xl:inline-flex">
          Seed <span className="font-mono text-fg">{run.seed}</span> · {hectares(Number(run.metrics.burned_ha))} burned by the end
        </span>
      )}
      {/* The full place name, when it says more than the picker's short one (Chouf → "Chouf — Barouk / Shouf …"). */}
      {mapName && run && mapName !== mapLabel(run.map) && <span className="hidden truncate text-[12.5px] text-faint 2xl:inline">{mapName}</span>}
      {span && (
        <span className="hidden items-center gap-2 lg:inline-flex">
          <span className="inline-flex items-center gap-1.5 rounded-md border border-line-soft px-2 py-0.5 text-[12px] text-muted">
            <span className={`h-1.5 w-1.5 rounded-full ${live ? "animate-pulse bg-danger" : "bg-success"}`} />
            {live ? "Live" : "Replay"}
          </span>
          <span className="rounded-md border border-line-soft px-2 py-0.5 font-mono text-[12px] text-muted">{span}</span>
        </span>
      )}
      <div className="ml-auto flex shrink-0 items-center gap-2">
        <DisplayMenu options={options} setOptions={setOptions} />
        <button className="btn" onClick={onHelp} aria-label="Help">
          <IconHelp size={15} />
          <span className="hidden sm:inline">Help</span>
        </button>
        {IN_SITE && (
          <a href="../" className="btn-primary hidden md:inline-flex">
            Project site
          </a>
        )}
      </div>
    </header>
  );
}

type Theme = "dark" | "light";
/** The saved console theme (D132); storage can be blocked, so every access is guarded. */
function savedTheme(): Theme {
  const asked = params.get("theme");
  if (asked === "light" || asked === "dark") return asked;
  try {
    return window.localStorage.getItem("viewer-theme") === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}
function applyTheme(t: Theme) {
  document.documentElement.dataset.theme = t;
  try {
    window.localStorage.setItem("viewer-theme", t);
  } catch {
    /* private mode: the choice lasts for this page only */
  }
}
applyTheme(savedTheme());

function DisplayMenu({ options, setOptions }: { options: SceneOptions; setOptions: React.Dispatch<React.SetStateAction<SceneOptions>> }) {
  const [open, setOpen] = useState(false);
  const [theme, setTheme] = useState<Theme>(savedTheme);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: PointerEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    window.addEventListener("pointerdown", close);
    return () => window.removeEventListener("pointerdown", close);
  }, [open]);
  return (
    <div ref={box} className="relative">
      <button className="btn" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <IconLayers size={15} />
        <span className="hidden sm:inline">View</span>
      </button>
      {open && (
        <div className="glass absolute right-0 top-10 w-64 p-2">
          <div className="px-2 py-1">
            <div className="text-[13px]">Theme</div>
            <div className="mt-1.5 grid grid-cols-2 gap-1">
              {(["dark", "light"] as const).map((t) => (
                <button
                  key={t}
                  className={`rounded-md px-1 py-1 text-[11.5px] capitalize transition-colors ${theme === t ? "bg-fg text-bg" : "bg-panel text-muted hover:text-fg"}`}
                  onClick={() => {
                    applyTheme(t);
                    setTheme(t);
                  }}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>
          <div className="px-2 pb-1 pt-1 text-[11.5px] text-muted">Map layers are in the sidebar's Layers tab.</div>
          <div className="my-1.5 h-px bg-line-soft" />
          <div className="px-2 py-1">
            <div className="text-[13px]">Quality</div>
            <div className="mt-1.5 grid grid-cols-4 gap-1">
              {(["auto", ...QUALITY_LEVELS] as const).map((qv) => (
                <button
                  key={qv}
                  className={`rounded-md px-1 py-1 text-[11.5px] capitalize transition-colors ${options.quality === qv ? "bg-fg text-bg" : "bg-panel text-muted hover:text-fg"}`}
                  onClick={() => setOptions((o) => ({ ...o, quality: qv }))}
                >
                  {qv}
                </button>
              ))}
            </div>
          </div>
          <div className="my-1.5 h-px bg-line-soft" />
          <label className="block px-2 py-1">
            <span className="flex items-center justify-between text-[13px]">
              Relief exaggeration <span className="font-mono text-muted">×{options.exaggeration.toFixed(2)}</span>
            </span>
            <input
              type="range"
              className="mt-1.5 w-full"
              min={1}
              max={3}
              step={0.25}
              value={options.exaggeration}
              onChange={(e) => setOptions((o) => ({ ...o, exaggeration: Number(e.target.value) }))}
            />
          </label>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- help

function HelpDialog({ onClose }: { onClose: () => void }) {
  const rows: [string, string[]][] = [
    ["Pan the map", ["Left-drag", "W A S D", "Arrows"]],
    ["Rotate / tilt", ["Right-drag", "Q", "E"]],
    ["Zoom", ["Wheel", "R", "F"]],
    ["Move faster", ["Shift"]],
    ["Fly to a point", ["Double-click"]],
    ["Follow a unit", ["Click unit", "Roster card"]],
    ["Stop following", ["Esc"]],
    ["Play / pause", ["Space"]],
    ["Step one sim-minute", [",", "."]],
    ["This help", ["H"]],
  ];
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-fg/30 p-4 backdrop-blur-xs" onClick={onClose}>
      <div className="max-h-full w-full max-w-lg overflow-y-auto rounded-2xl border border-line-soft bg-surface shadow-float" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Controls and shortcuts">
        <div className="flex items-center justify-between border-b border-line-soft px-5 py-4">
          <h2 className="text-2xl">Controls & shortcuts</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close">
            <IconClose />
          </button>
        </div>
        <div className="grid gap-x-6 gap-y-2.5 px-5 py-4">
          {rows.map(([what, keys]) => (
            <div key={what} className="flex items-center justify-between gap-4 text-[13px]">
              <span className="text-muted">{what}</span>
              <span className="flex flex-wrap justify-end gap-1">
                {keys.map((k) => (
                  <span key={k} className="kbd">
                    {k}
                  </span>
                ))}
              </span>
            </div>
          ))}
        </div>
        <div className="border-t border-line-soft px-5 py-3 text-[12px] leading-relaxed text-muted">
          The world has no edge: fly out to the helibase and the water the helicopters dip from. Units are shown only where the simulation put them: inside
          each minute they move along the path Python recorded (or straight between its 1-minute positions when the file has none). Aircraft height is
          drawn by the viewer; the simulation has none.
        </div>
        <div className="border-t border-line-soft px-5 py-3 text-[11px] leading-relaxed text-faint">
          Map data: © OpenStreetMap contributors (ODbL 1.0) · Copernicus DEM GLO-30 (© DLR e.V., © Airbus Defence and Space, provided under COPERNICUS by
          the EU and ESA) · ESA WorldCover 2021 (CC BY 4.0).
        </div>
      </div>
    </div>
  );
}
