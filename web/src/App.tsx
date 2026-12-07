// Wildfire Commander replay viewer (PROJECT.md §9). Loads the run list, then the chosen episode
// and its map, and plays it in 2.5D. Works from static files only — no backend needed for the demo.
//
// Layout (V1.5, D179; the picture is in components/Shell.tsx): the map fills the window; the HUD sits on its edges in
// fixed places: top bar · status strip and map tools (left) · view bar (bottom left) · unit column (top right) ·
// console rail + panel (right) · charts drawer and transport bar (bottom). Panels open over the map: the 3D canvas
// is never resized by the HUD.
// Keyboard: Space play/pause · , / . step one minute · B Side Brain (< / > one decision; Shift+B Big view Brain in a new tab) · H help · (camera keys: see CameraRig.tsx).

import { DEBUG_TOOLS } from "./lib/debug";
import { SUN_OVERRIDE } from "./components/Environment";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Playhead } from "./components/Director";
import { clock, IncidentCard, Legend } from "./components/Hud";
import { rememberConsole, rememberedConsole, startConsole, stepConsole, type ConsoleSize } from "./lib/consoleSize";
import LabelDeclutter from "./components/LabelDeclutter";
import TruthView, { TruthLegend } from "./components/TruthView";
import { IconClose, IconCompass, IconDroplet, IconFlame, IconHeli, IconHelp, IconLayers, IconMap, IconTarget, Logo, IconArrowRight } from "./components/icons";
import { PIP, SELECTED } from "./lib/selection";
import EpisodePicker from "./components/EpisodePicker";
import { ENDING, hectares, mapLabel, mapTitle, policyLabel, registerTiles, tileName, tileOf, unitShortName } from "./lib/labels";
import Scene, { type SceneOptions } from "./components/Scene";
import { RideCard, SensorPanel, ViewButtons } from "./components/RidePanels";
import { ChartsDrawer, Console, Dock, type SidebarTab } from "./components/Shell";
import type { SensorMode } from "./lib/selection";
import { makeCameraBus } from "./lib/camera";
import { listRuns, listTiles, loadEpisode, loadMap, openEpisode, type MapFile, type RunEntry } from "./lib/data";
import { setView, viewOf, VIEWS, type ColourLayer } from "./lib/layers";
import { FLAGS } from "./lib/perf";
import { installProbe } from "./lib/probe";
import { higher, lower, QUALITY_LEVELS, type Quality } from "./lib/quality";
import { prepareLive, startLive, type LiveSession } from "./lib/live";
import { Replay } from "./lib/replay";
import { resetEpisodeState } from "./lib/episodeReset";
import ThinkingOrb from "./components/ThinkingOrb";
import BrainPanel, { BrainEmpty } from "./components/BrainPanel";
import BrainSwitcher from "./components/BrainSwitcher";
import { brainBus, listBrains, loadBrain, type BrainIndexEntry, type BrainTrace } from "./lib/brain";
import { bigViewUrl, openLink } from "./lib/brainLink";
import { IconBrain, IconWiden } from "./components/icons";

// Deep links for demos/screenshots: ?run=<id>&t=<minute>&paused=1&view=fire|helibase|reservoir&follow=heli_1&quality=low|medium|high
const params = new URLSearchParams(window.location.search);
const START_T = Number(params.get("t") ?? 0);
// Built with `vite build --mode site`: the copy inside the project website (/simulator/, D97), which names the project only.
const IN_SITE = import.meta.env.MODE === "site";
const START_PAUSED = params.get("paused") === "1";
const START_QUALITY = (["auto", "low", "medium", "high"] as const).find((q) => q === params.get("quality")) ?? "auto"; // ?quality=low|medium|high
// Live mode (D124): ?live=1&tile=<tile>&policy=<baseline>&seed=<n>[&speed=<sim-min/s>] watches the running simulator.
const LIVE = params.get("live") === "1";
// Live setup (V5, D197): ?live=1&setup=1&tile=…&seed=… shows the map the run will use (frame 0, nothing simulated);
// a click places the ignition, the Live panel sets the wind, and Start reopens the page with ?ign=r,c&wind=speed,dir.
const SETUP = LIVE && params.get("setup") === "1";
const pair = (key: string): [number, number] | undefined => {
  const v = params.get(key)?.split(",").map(Number);
  return v && v.length === 2 && v.every(Number.isFinite) ? [v[0], v[1]] : undefined;
};
// VIEWER_PLAN V1 deep links: ?map=2d|truth · ?inset=1 (small truth view) · ?layer=heat|arrival · ?on=paths,sectors ·
// ?off=roads,wet,firebreaks · ?truthraw=1 (truth view, cells only: the pixel check) · ?hour=<live start hour>
const ON = new Set((params.get("on") ?? "").split(","));
const OFF = new Set((params.get("off") ?? "").split(","));
const TRUTH_RAW = params.get("truthraw") === "1";
const START_COLOUR = (["heat", "arrival"] as const).find((c) => c === params.get("layer")) ?? "normal";
// V1.5 deep links: ?panel=command|incident|layers|live opens that console panel, ?panel=0 closes it · ?charts=1 opens
// the charts drawer · ?legend=1|0 shows / hides the map key · ?relief=1.5 exaggerates the heights (1–1.5; 1 = true scale, the default since V2c).
// Brain mode (D241): ?brain=1 opens it (on an episode played by the trained commander, with a brain trace).
const START_BRAIN = params.get("brain") === "1";
const START_TAB = (["command", "incident", "layers", "live"] as const).find((t) => t === params.get("panel"));
const COLOURS: { id: ColourLayer; label: string; hint: string }[] = [
  { id: "normal", label: "Normal", hint: "The terrain with the fire on it" },
  { id: "heat", label: "Heat", hint: "Flaming, smouldering, cooling ground (recorded times, not a temperature)" },
  { id: "arrival", label: "Arrival", hint: "The minute the fire reached each cell (recorded)" },
];
const EDGE_PX = 8; // --edge of tokens.css, for the one thing drawn inside the canvas (the sensor picture)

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
  const [options, setOptions] = useState<SceneOptions>({ exaggeration: Math.min(1.5, Math.max(1, Number(params.get("relief") ?? 1) || 1)), showSectors: ON.has("sectors"), showHistory: !SETUP, showPeaks: true, map2d: params.get("map") === "2d", truth: params.get("map") === "truth" || TRUTH_RAW, truthInset: params.get("inset") === "1", colour: START_COLOUR, showWet: !OFF.has("wet"), showFirebreaks: !OFF.has("firebreaks"), showRoads: !OFF.has("roads"), showPaths: ON.has("paths"), showWind: params.get("wind") === "1", showLabels: true, showVegetation: true, bloom: true, quality: START_QUALITY });
  // Auto quality: start at Medium; PerformanceMonitor steps down below 30 FPS, up above 58 FPS — but never up
  // again after a step down, so it settles instead of oscillating (each step rebuilds the trees).
  const [autoLevel, setAutoLevel] = useState<Quality>("medium");
  const [sensor, setSensor] = useState<SensorMode>((["eo", "ir", "off"] as const).find((m) => m === params.get("sensor")) ?? "eo"); // followed aircraft's camera (D129), ?sensor=ir|off
  const [, redraw] = useState(0); // camera-view buttons: show the new choice at once
  const [tab, setTab] = useState<SidebarTab>(START_TAB ?? (SETUP ? "live" : (rememberedConsole()?.tab ?? "command"))); // console section (D132, V1.5)
  // V6b: the console has three sizes and is never hidden: Rail · Panel · Large. A deep link wins, then the size this
  // browser remembers, then: the panel when the window is wide enough to keep a large map beside it (V5, D196).
  const [size, setSize] = useState<ConsoleSize>(() => startConsole(params, START_TAB != null || SETUP || window.innerWidth >= 1500 ? "panel" : "rail"));
  const lastOpen = useRef<ConsoleSize>(size === "large" ? "large" : "panel"); // the chevron reopens at this size
  const panel = size !== "rail";
  const [charts, setCharts] = useState(params.get("charts") === "1"); // charts drawer: closed unless asked (the map comes first)
  const [legend, setLegend] = useState<boolean | null>(params.get("legend") === "1" ? true : params.get("legend") === "0" ? false : null); // null = open in the truth view only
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
  useEffect(() => {
    if (size !== "rail") lastOpen.current = size;
    rememberConsole(size, tab); // V6b: per browser, a convenience only
  }, [size, tab]);
  const level: Quality = options.quality === "auto" ? autoLevel : options.quality;
  const [glLost, setGlLost] = useState(false);
  const playhead = useRef<Playhead>({ position: 0, playing: true, speed: 5 });
  const syncPlayheadRef = useRef<() => void>(() => undefined); // for the big view's link (set below, next to syncPlayhead)
  const liveSession = useRef<LiveSession | null>(null); // live run: commands (speed, wind shift)
  const [pick, setPick] = useState<{ x: number; y: number } | null>(null);
  // Brain mode (D241): the runs that have a brain trace, and the trace of the run on screen (loaded when Brain mode opens).
  const [brainOn, setBrainOn] = useState(START_BRAIN && !LIVE);
  const [brains, setBrains] = useState<BrainIndexEntry[]>([]);
  const [trace, setTrace] = useState<BrainTrace | null>(null);
  const [brainError, setBrainError] = useState(""); // live setup: the clicked ignition point (episode m)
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
  // Tile names (place, caza) from the tile catalogue for every label that names a map (lib/labels.ts tileName).
  useEffect(() => {
    listTiles()
      .then((tiles) => {
        registerTiles(tiles);
        redraw((k) => k + 1);
      })
      .catch(() => undefined); // no catalogue: the built-in names (never a raw id)
  }, []);

  useEffect(() => {
    if (!LIVE) listBrains().then(setBrains);
  }, []);
  const hasBrain = !!loaded && brains.some((b) => b.run_id === loaded.run.id);
  useEffect(() => {
    setTrace(null);
    setBrainError("");
    if (!brainOn || !hasBrain || !loaded) return;
    let cancelled = false;
    loadBrain(loaded.run.id)
      .then((t) => !cancelled && setTrace(t))
      .catch((e) => !cancelled && setBrainError(e instanceof Error ? e.message : String(e)));
    return () => {
      cancelled = true;
    };
  }, [brainOn, hasBrain, loaded]);
  brainBus.on = brainOn && !!trace;
  brainBus.trace = trace;
  // Big view (D242): Brain mode on its own browser tab. This tab sends it the playhead 5 times a second and obeys its
  // buttons (lib/brainLink.ts); the unit it explains is explained here too.
  const [linkedSlot, setLinkedSlot] = useState<number | null>(null);
  const brainRun = hasBrain && loaded ? loaded.run.id : null;
  const openBigView = useCallback(() => {
    if (brainRun) window.open(bigViewUrl(brainRun), "_blank");
  }, [brainRun]);
  const openBigViewRef = useRef(openBigView);
  openBigViewRef.current = openBigView;
  useEffect(() => {
    if (!brainRun) return;
    const link = openLink((m) => {
      if (m.run !== brainRun) return;
      if (m.kind === "cmd") {
        if (m.position != null) playhead.current.position = m.position;
        if (m.playing != null) playhead.current.playing = m.playing;
        syncPlayheadRef.current();
      } else if (m.kind === "slot") setLinkedSlot(m.slot);
    });
    const id = window.setInterval(() => {
      const p = playhead.current;
      link.send({ kind: "sim", run: brainRun, position: p.position, playing: p.playing, speed: p.speed });
    }, 200);
    return () => {
      window.clearInterval(id);
      link.close();
    };
  }, [brainRun]);
  // The 3D overlay draws only with a trace; the console folds to its rail so the map keeps room beside the panel.
  useEffect(() => {
    setOptions((o) => (o.brain === (brainOn && !!trace) ? o : { ...o, brain: brainOn && !!trace }));
    if (brainOn) setSize((s) => (s === "rail" ? s : "rail"));
  }, [brainOn, trace]);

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
        resetEpisodeState(bus); // V6: nothing of the previous episode survives (the scene itself remounts, keyed on the run id)
        setGlLost(false); // the old canvas's deliberate context loss is not a GPU reset
        setFrame(start);
        setPlaying(!START_PAUSED);
        setLoaded({ run, map, replay: new Replay(episode, nonfuel, map.layers.landcover, map.layers.flaming_min) });
        const view = params.get("view");
        if (view === "fire" || view === "helibase" || view === "reservoir" || view === "overview" || view === "top") {
          bus.preset = view;
          bus.snap = true;
        }
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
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
    const hour = params.get("hour") ? Number(params.get("hour")) : undefined; // local start hour (D171); none = sampled
    // Started on the next tick: React StrictMode (dev server) mounts, unmounts and mounts again at once, and the
    // unmount cancels this timer, so only ONE episode is started. Two starts made the server replace the first
    // session while its stream was opening ("stopped sending frames", VIEWER_PLAN V1).
    const ign = pair("ign");
    const wind = pair("wind");
    if (SETUP) {
      let closeSetup: () => void = () => undefined;
      prepareLive({ tile: params.get("tile") ?? undefined, policy, seed, hour })
        .then(({ map, episode: raw, runId, close }) => {
          if (cancelled) return close();
          closeSetup = close;
          const episode = openEpisode(raw as unknown as Record<string, unknown>, map);
          const nonfuel = Uint8Array.from(map.layers.fuel, (f) => (f < 0 ? 1 : 0));
          const replay = new Replay(episode, nonfuel, map.layers.landcover, map.layers.flaming_min, true);
          setLoaded({ run: { id: runId, map: map.id, policy, seed, split: "live", metrics: {} }, map, replay });
          setLoading(false);
          playhead.current = { ...playhead.current, position: 0, playing: false };
          bus.pick = (x, y) => setPick({ x, y });
        })
        .catch((e) => !cancelled && (setError(e instanceof Error ? e.message : String(e)), setLoading(false)));
      // V6: the prepared (paused) session is closed when the page goes: Start, reload, another map, tab closed.
      const leave = () => closeSetup();
      window.addEventListener("pagehide", leave);
      return () => {
        cancelled = true;
        window.removeEventListener("pagehide", leave);
        closeSetup();
        bus.pick = null;
        bus.mark = null;
      };
    }
    const timer = window.setTimeout(() => {
    startLive(
      { tile: params.get("tile") ?? undefined, policy, seed, speed, hour, ignition: ign, wind: wind ? { speed: wind[0], dir: wind[1] } : undefined },
      (raw, done) => {
        if (cancelled || !session) return;
        const map = session.map;
        const episode = openEpisode(raw as unknown as Record<string, unknown>, map);
        const nonfuel = Uint8Array.from(map.layers.fuel, (f) => (f < 0 ? 1 : 0));
        const replay = new Replay(episode, nonfuel, map.layers.landcover, map.layers.flaming_min, !done);
        const run: RunEntry = { id: session.runId, map: map.id, policy, seed, split: "live", metrics: {} };
        setLoaded({ run, map, replay });
        setError(""); // frames arrive again: a "reconnecting" note is over
        setLoading(false);
      },
      (message) => !cancelled && setError(message),
    )
      .then((s) => {
        if (cancelled) return s.close();
        session = s;
        resetEpisodeState(bus);
        liveSession.current = s;
        bus.follow = null;
        playhead.current = { ...playhead.current, position: 0, playing: !START_PAUSED };
      })
      .catch((e) => {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : String(e));
        setLoading(false);
      });
    }, 0);
    // V6: the session is closed on the server when the page goes (reload, Replays, another map, tab closed).
    const leave = () => session?.close();
    window.addEventListener("pagehide", leave);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
      window.removeEventListener("pagehide", leave);
      session?.close();
    };
  }, [bus]);

  // Live (V5, D197): the simulator streams at least as fast as the playback speed, so a faster replay never waits on a
  // slower stream; checked twice a second (the speed buttons write the playhead, not React state).
  useEffect(() => {
    if (!LIVE || SETUP) return;
    let sent = 0;
    const id = window.setInterval(() => {
      const s = liveSession.current;
      const want = playhead.current.speed;
      if (s && want !== sent) {
        sent = want;
        s.command("speed", Math.max(2, want)).catch(() => undefined);
      }
    }, 500);
    return () => window.clearInterval(id);
  }, []);

  // window.__viewer: what the scene draws, for the truth check (lib/probe.ts).
  useEffect(() => {
    if (loaded) installProbe(loaded.replay, bus.units, loaded.map.cell_m, playhead);
    // V6 (D198): the checks switch episodes the way the picker does, then check the new one without a reload.
    const w = window as unknown as { __viewerRun?: string; __switchRun?: (id: string) => void };
    w.__viewerRun = loaded?.run.id;
    w.__switchRun = (id: string) => setRunId(id);
  }, [loaded, bus]);

  const onTick = useCallback((f: number) => {
    setFrame(f);
    setPlaying(playhead.current.playing);
  }, []);
  const syncPlayhead = useCallback(() => {
    setPlaying(playhead.current.playing);
    setFrame(Math.floor(playhead.current.position));
  }, []);
  syncPlayheadRef.current = syncPlayhead;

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
      bus.goal = { target: unit.position.clone(), distance: (DEBUG_TOOLS && Number(params.get("dist"))) || 420 }; // ?dist=<m>: debug builds only (lib/debug.ts)
      bus.snap = true;
    };
    poll();
    return () => cancelAnimationFrame(raf);
  }, [loaded, bus]);

  // Playback shortcuts (camera keys live in CameraRig).
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (typing() || !loaded) return;
      if ((e.key === "[" || e.key === "]") && !e.ctrlKey && !e.metaKey && !e.altKey) {
        setSize((s) => stepConsole(s, e.key === "]" ? 1 : -1)); // V6b: one console size narrower / wider
        return;
      }
      const p = playhead.current;
      const last = loaded.replay.length - 1;
      if (e.key === " ") {
        e.preventDefault();
        if (p.position >= last) p.position = 0;
        p.playing = !p.playing;
      } else if (e.key === "," || e.key === ".") {
        p.position = Math.max(0, Math.min(last, Math.floor(p.position) + (e.key === "," ? -1 : 1)));
        p.playing = false;
      } else if (e.key === "B" && e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey && !LIVE) {
        openBigViewRef.current(); // Brain mode's big view in a new tab (D242)
        return;
      } else if ((e.key === "b" || e.key === "B") && !e.ctrlKey && !e.metaKey && !e.altKey && !LIVE) {
        setBrainOn((on) => !on);
        return;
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

  const showLegend = legend ?? options.truth; // the truth view's colours need their key; the 3D / 2D key opens on request
  PIP.right = EDGE_PX; // V6: the console is on the left; the sensor picture keeps to the right edge (read by SensorView every frame)
  const unitTypes = loaded ? (["heli", "crew", "drone"] as const).filter((t) => loaded.replay.frames[0]?.units.some((u) => u.type === t)) : undefined;
  const ended = loaded && loaded.replay.complete && loaded.replay.frames[Math.min(frame, loaded.replay.frames.length - 1)].t >= loaded.replay.ending.t;
  const layout = {
    // Right edge of the console (V6b, 8 px grid): edge + rail, + edge + panel (360 or 600) when a panel is open.
    "--console-w": size === "rail" ? "calc(var(--edge) + var(--rail-w))" : `calc(2 * var(--edge) + var(--rail-w) + var(${size === "large" ? "--panel-lg-w" : "--panel-w"}))`,
    "--drawer": charts ? "calc(var(--drawer-h) + var(--edge))" : "0px",
  } as React.CSSProperties;
  const below = "top-[calc(var(--bar-h)+var(--edge))]"; // first row of plates under the top bar: the rail's top edge too (V6b)
  const nearConsole = "right-edge"; // V6: the console is on the left; right-side plates only keep clear of the drawer

  return (
    <div className="flex h-full flex-col bg-bg text-fg" style={layout}>
      {/* The stage (V1.5, D179): the map fills it; every other element is a plate on one of its edges. */}
      <main className="relative min-h-0 flex-1 overflow-hidden">
        <TopBar
          runs={runs}
          runId={runId}
          setRunId={setRunId}
          options={options}
          setOptions={setOptions}
          onHelp={() => setHelp(true)}
          level={level}
          mapName={loaded ? mapTitle(loaded.map) : undefined}
          span={loaded ? `${clock(loaded.replay.startHour)} – ${clock(loaded.replay.hourAt(loaded.replay.frames.length - 1))}` : undefined}
          live={loaded ? !loaded.replay.complete && !SETUP : false}
          computing={!!loaded && LIVE && !SETUP && !loaded.replay.complete && playing && frame >= loaded.replay.length - 2}
          setup={SETUP}
          brain={LIVE ? undefined : { on: brainOn, available: hasBrain, toggle: () => setBrainOn((on) => !on), openTab: openBigView }}
          liveRun={LIVE && loaded ? `${tileName(loaded.replay.header.tileId ?? tileOf(loaded.map.id))} · ${policyLabel(loaded.run.policy)} · seed ${loaded.run.seed}` : undefined}
        />
        <section className="absolute inset-0 overflow-hidden">
          {loaded && <Scene key={loaded.run.id} map={loaded.map} replay={loaded.replay} playhead={playhead} options={options} bus={bus} hover={hover} onTick={onTick} level={level} onAuto={options.quality === "auto" ? onAuto : undefined} onContextLost={setGlLost} sensor={sensor} />}
          {loaded && options.truth && (
            <div className="absolute inset-0 z-[5]" style={{ background: "#0b0d10" }}>
              {/* The picture keeps clear of the top row, the console and the charts drawer; ?truthraw=1 fills the view. */}
              <div className="absolute right-0 top-0" style={{ left: TRUTH_RAW ? 0 : "var(--console-w)", bottom: TRUTH_RAW ? 0 : "var(--drawer)", paddingTop: TRUTH_RAW ? 0 : 128 }}>
                <TruthView replay={loaded.replay} map={loaded.map} hover={hover} options={{ roads: options.showRoads, sectors: options.showSectors, paths: options.showPaths, raw: TRUTH_RAW }} />
              </div>
            </div>
          )}
          {loaded && options.truthInset && !options.truth && (
            <div className={`glass hud-clear-both absolute bottom-[4.5rem] ${nearConsole} z-10 h-[220px] w-[220px] p-1`} aria-label="Truth view, small">
              <TruthView inset replay={loaded.replay} map={loaded.map} options={{ roads: false, sectors: options.showSectors, paths: options.showPaths, raw: false }} />
            </div>
          )}
          {glLost && (
            <div className="absolute inset-0 z-30 grid place-items-center bg-bg/85 p-4 text-center">
              <div className="glass max-w-sm p-5">
                <h2 className="text-head">Graphics context lost</h2>
                <p className="mt-1 text-body text-muted">The GPU driver reset the 3D view. It may come back by itself; if not, reload (try Display, Quality, Low).</p>
                <button className="btn-primary mt-4" onClick={() => window.location.reload()}>Reload</button>
              </div>
            </div>
          )}

          {loading && (
            <div className="absolute inset-0 z-20 flex flex-col items-center justify-center gap-4 bg-bg/90" role="status">
              <ThinkingOrb state="breathing" size={44} />
              <div className="text-body text-muted">{LIVE ? "Preparing the simulator and the terrain…" : "Loading episode and terrain…"}</div>
            </div>
          )}
          {error && (
            <div role="alert" className={`glass absolute inset-x-0 ${below} z-30 mx-auto w-fit max-w-xl px-4 py-3 text-body`}>
              <div className="font-semibold text-danger">Something went wrong</div>
              <div className="mt-0.5 text-muted">{error}</div>
            </div>
          )}

          {loaded && (
            <>
              {/* Top left, one row: the status strip, then the map tools. Under it, at the end, how the episode ended. */}
              <div className={`hud-clear-left pointer-events-none absolute left-edge ${below} z-10 flex max-w-[calc(100%-var(--console-w)-2*var(--edge)-var(--pip-w,0px))] flex-wrap items-start gap-2 *:pointer-events-auto`} style={brainOn && trace ? { maxWidth: "calc(100% - var(--console-w) - var(--brain-w) - 4 * var(--edge))" } : undefined}>
                <IncidentCard replay={loaded.replay} frame={frame} bus={bus} tile={mapTitle(loaded.map)} playhead={playhead} />
                {!options.truth && (
                  <div className="card flex h-[72px] flex-col justify-center px-2" data-static data-hud role="group" aria-label="Map tools"><div className="flex items-center">
                    <button className="icon-btn" data-tip="Overview" data-tip-pos="bottom" aria-label="Overview" onClick={() => (bus.preset = "overview")}>
                      <IconMap />
                    </button>
                    <button className="icon-btn" data-tip="Go to the fire" data-tip-pos="bottom" aria-label="Go to the fire" onClick={() => (bus.preset = "fire")}>
                      <IconFlame />
                    </button>
                    <button className="icon-btn" data-tip="Helibase" data-tip-pos="bottom" aria-label="Fly to the helibase" onClick={() => (bus.preset = "helibase")}>
                      <IconHeli />
                    </button>
                    <button className="icon-btn" data-tip="Reservoir (dip site)" data-tip-pos="bottom" aria-label="Fly to the reservoir" onClick={() => (bus.preset = "reservoir")}>
                      <IconDroplet />
                    </button>
                    <span className="mx-1 h-4 w-px bg-line" aria-hidden />
                    <button className="icon-btn" data-tip="North up" data-tip-pos="bottom" aria-label="North up" onClick={() => (bus.preset = "north")}>
                      <span ref={(el) => (bus.compass = el)} className="inline-flex">
                        <IconCompass size={18} />
                      </span>
                    </button>
                  </div></div>
                )}
              </div>

              {/* Episode ending banner (format v2 `ending`, D104), once the playhead reaches the end. */}
              {ended && (
                <div
                  role="status"
                  className={`glass hud-clear-left absolute left-edge top-[calc(var(--bar-h)+2*var(--edge)+72px)] z-10 max-w-[26rem] truncate px-3 py-1.5 text-body ${loaded.replay.ending.reason === "escaped" ? "text-danger" : loaded.replay.ending.reason === "fire_out" ? "text-success" : "text-warning"}`}
                >
                  <span className="font-semibold">{(ENDING[loaded.replay.ending.reason] ?? { title: loaded.replay.ending.reason }).title}</span>
                  <span className="text-muted"> · {ENDING[loaded.replay.ending.reason]?.line}</span>
                </div>
              )}

              {/* Top right, beside the console: the unit column. Followed unit, its sensor picture (aircraft), its telemetry.
                  V3 adds the unit detail and the drone point of view here. */}
              {followed && !brainOn && (
                <div className="glass absolute z-10 flex h-8 items-center gap-2 pl-2.5 pr-1 text-body" style={{ right: PIP.right, top: PIP.top - 40, width: PIP.width }}>
                  <IconTarget size={14} className="shrink-0 text-accent-ink" />
                  <span className="min-w-0 flex-1 truncate">
                    Following <span className="font-medium">{unitShortName(followed)}</span>
                  </span>
                  <ViewButtons bus={bus} onChange={() => redraw((k) => k + 1)} />
                  <button className="icon-btn h-6 w-6" aria-label="Stop following" onClick={() => (bus.follow = null)}>
                    <IconClose size={13} />
                  </button>
                </div>
              )}
              {followed && !brainOn && (
                <SensorPanel
                  mode={sensor}
                  setMode={setSensor}
                  clock={(() => {
                    const h = loaded.replay.hourAt(frame);
                    return `${String(Math.floor(h)).padStart(2, "0")}:${String(Math.floor((h % 1) * 60)).padStart(2, "0")} LOCAL`;
                  })()}
                />
              )}
              {followed && !brainOn && <RideCard top={PIP.top + (SELECTED.type === "crew" ? 0 : sensor === "off" ? 40 : PIP.height + 40)} replay={loaded.replay} position={frame} />}

              {options.showLabels && !options.truth && <LabelDeclutter />}

              {/* Bottom left: the map key (on request), what is under the cursor, and the view bar. */}
              <div className="hud-clear-left-bottom pointer-events-none absolute bottom-edge left-edge z-10 flex flex-col items-start gap-2 *:pointer-events-auto">
                {showLegend && !TRUTH_RAW && (options.truth ? <TruthLegend /> : <Legend unitTypes={unitTypes ? [...unitTypes] : undefined} />)}
                <div ref={hover} className="glass px-2.5 py-1 font-mono text-micro text-fg empty:hidden" />
                {FLAGS.perf && (
                  <div id="perf-overlay" className="pointer-events-none! max-w-[calc(100vw-var(--console-w)-2*var(--edge))] truncate bg-black/70 px-2 py-1 font-mono text-micro text-white">
                    measuring…
                  </div>
                )}
                <div className="glass flex items-center p-0.5" id="view-bar">
                  <div className="flex" role="group" aria-label="3D, 2D map or truth view">
                    {VIEWS.map((v) => (
                      <button key={v.id} aria-pressed={viewOf(options) === v.id} data-tip={v.hint} data-tip-pos="top-start" className="seg" onClick={() => setOptions((o) => setView(o, v.id))}>
                        {v.short}
                      </button>
                    ))}
                  </div>
                  <span className="mx-1 h-4 w-px bg-line" aria-hidden />
                  <div className="flex" role="group" aria-label="Colour layer">
                    {COLOURS.map((c) => (
                      <button key={c.id} aria-pressed={options.colour === c.id} data-tip={c.hint} data-tip-pos="top-start" className="seg" onClick={() => setOptions((o) => ({ ...o, colour: c.id }))}>
                        {c.label}
                      </button>
                    ))}
                  </div>
                  <span className="mx-1 h-4 w-px bg-line" aria-hidden />
                  <button className="seg" aria-pressed={showLegend} aria-controls="legend" onClick={() => setLegend(!showLegend)}>
                    Legend
                  </button>
                </div>
              </div>

              {/* Bottom right, beside the console: north arrow (turns with the camera; in the truth view north is up) and scale bar. */}
              <div className={`hud-clear-both pointer-events-none absolute bottom-edge ${nearConsole} z-10 flex items-end gap-2`}>
                <div className="glass flex h-[38px] w-[38px] items-center justify-center" aria-label="North arrow">
                  <svg ref={(el) => (bus.north = options.truth ? null : (el as unknown as HTMLElement | null))} width="28" height="28" viewBox="-15 -15 30 30" style={options.truth ? { transform: "none" } : undefined}>
                    <polygon points="0,-13 5,3 0,0 -5,3" fill="var(--accent)" />
                    <text y="12.5" textAnchor="middle" fontSize="8.5" fontWeight="700" fill="var(--fg)">N</text>
                  </svg>
                </div>
                {/* Scale bar at the orbit point (true-size scene, REALISM_BRIEF Part C) */}
                {/* The heights are drawn × this (Display menu): the scale bar measures ground distance, not height (V2). */}
                {SUN_OVERRIDE != null && !options.truth && (
                    <div className="glass flex h-[38px] flex-col justify-center px-2.5 leading-tight" aria-label="Light fixed for a screenshot">
                      <span className="text-micro text-muted">light as at</span>
                      <span className="font-mono text-micro text-fg">{String(SUN_OVERRIDE).padStart(2, "0")}:00</span>
                    </div>
                  )}
                {!options.truth && (
                  <div className="glass flex h-[38px] flex-col justify-center px-2.5 leading-tight" aria-label={`Relief exaggeration ${options.exaggeration}`} data-tip="Heights drawn × this (Display menu)" data-tip-pos="top">
                    <span className="text-micro text-muted">relief</span>
                    <span className="font-mono text-micro text-fg">×{options.exaggeration.toFixed(2).replace(/0$/, "")}</span>
                  </div>
                )}
                <div ref={(el) => (bus.scaleBar = el)} className={`glass flex h-[38px] flex-col items-start justify-center gap-0.5 px-2.5 ${options.truth ? "hidden" : ""}`} aria-label="Scale bar">
                  <span className="block h-1.5 border-x-2 border-b-2 border-fg" style={{ width: 60 }} />
                  <span className="font-mono text-micro text-fg">…</span>
                </div>
              </div>

              {brainOn && trace && (
                <BrainPanel trace={trace} replay={loaded.replay} frame={frame} playhead={playhead} onChange={syncPlayhead} onClose={() => setBrainOn(false)} windowM={loaded.map.size[0] * loaded.map.cell_m} onOpenTab={openBigView} followSlot={linkedSlot} switcher={<BrainSwitcher brains={brains} runId={loaded.run.id} onPick={setRunId} compact />} />
              )}
              {brainOn && !trace && (hasBrain ? !brainError ? (
                <div className="surface absolute right-edge z-20 flex items-center gap-3 rounded-[20px] px-4 py-3 text-body text-muted" style={{ top: "calc(var(--bar-h) + var(--edge))" }} role="status">
                  <ThinkingOrb state="working" size={18} /> Opening the network's brain trace…
                </div>
              ) : (
                <BrainEmpty brains={brains} error={`Could not read the brain trace: ${brainError}`} onPick={setRunId} onClose={() => setBrainOn(false)} />
              ) : (
                <BrainEmpty brains={brains} onPick={setRunId} onClose={() => setBrainOn(false)} />
              ))}
              <ChartsDrawer open={charts} replay={loaded.replay} map={loaded.map} frame={frame} playhead={playhead} onChange={syncPlayhead} followed={followed} />
              <Console
                tab={tab}
                size={size}
                onTab={(t) => {
                  setSize(panel && tab === t ? "rail" : panel ? size : lastOpen.current);
                  setTab(t);
                }}
                onSize={setSize}
                onToggle={() => setSize(panel ? "rail" : lastOpen.current)}
                charts={charts}
                onCharts={() => setCharts(!charts)}
                replay={loaded.replay}
                map={loaded.map}
                mapName={mapTitle(loaded.map)}
                run={loaded.run}
                frame={frame}
                bus={bus}
                followed={followed}
                options={options}
                setOptions={setOptions}
                live={IN_SITE ? undefined : { params, on: LIVE, setup: SETUP ? { pick } : undefined, windShift: LIVE && !SETUP ? (sp, dir) => liveSession.current?.windShift(sp, dir) ?? Promise.reject(new Error("no live run")) : undefined }}
              />
            </>
          )}
        </section>
      </main>

      {loaded && <Dock replay={loaded.replay} frame={frame} playing={playing} playhead={playhead} onChange={syncPlayhead} charts={charts} setCharts={setCharts} />}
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
  liveRun?: string; // live mode: tile, commander and seed of the run on this page
  computing?: boolean; // live: playback has caught up with the simulator, the next minutes are being computed
  setup?: boolean; // live setup: choosing the ignition and wind, nothing runs yet
  level: Quality; // the quality in use (shown on the Display button)
  brain?: { on: boolean; available: boolean; toggle: () => void; openTab: () => void }; // Brain mode button (D241) + big view (D242); replays only
}

function TopBar({ runs, runId, setRunId, options, setOptions, onHelp, mapName, span, live, liveRun, level, computing, setup, brain }: TopBarProps) {
  const run = runs.find((r) => r.id === runId);
  // Laid out like the website's header (site/client/src/components/Header.tsx, D144): see-through over the map, the mark
  // on the left, the actions on the right. Only its contents catch the mouse, so the map can still be dragged under it.
  return (
    <header id="top-bar" className="console-dark map-top-scrim pointer-events-none absolute inset-x-0 top-0 z-30 flex h-bar items-center gap-3 pr-4 *:pointer-events-auto">
      {IN_SITE ? (
        <a href="../" aria-label="Wildfire RL, project site">
          <Logo rail />
        </a>
      ) : (
        <Logo rail />
      )}
      {!IN_SITE && <span className="hidden whitespace-nowrap text-[13px] text-muted min-[1500px]:inline">COE550</span>}
      <div className="min-w-0">
        {LIVE ? <span className="block truncate text-body text-fg">{liveRun ?? "Starting the live run…"}</span> : <EpisodePicker runs={runs} value={runId} onChange={setRunId} />}
      </div>
      {span && (
        <span className="hidden items-center gap-2 whitespace-nowrap text-body text-muted min-[1100px]:inline-flex">
          <span className={`h-1.5 w-1.5 rounded-full ${live ? "live-dot bg-danger" : "bg-success"}`} />
          {setup ? "Live setup" : live ? "Live" : LIVE ? "Live run ended" : "Replay"} · <span className="font-mono">{span}</span>
          {computing && (
            <span className="ml-1 inline-flex items-center gap-1.5 text-accent-ink" role="status">
              <ThinkingOrb state="working" size={14} />
              computing the next minutes…
            </span>
          )}
        </span>
      )}
      {run && (
        <span className="hidden whitespace-nowrap text-[13px] text-muted min-[1800px]:inline">
          Seed <span className="font-mono text-fg">{run.seed}</span> · {hectares(Number(run.metrics.burned_ha))} burned by the end
        </span>
      )}
      {/* The full place name, when it says more than the picker's short one (Chouf → "Chouf — Barouk / Shouf …"). */}
      {mapName && run && mapName !== mapLabel(run.map) && <span className="hidden truncate text-[13px] text-faint min-[2100px]:inline">{mapName}</span>}
      <div className="ml-auto flex shrink-0 items-center gap-2">
        {LIVE && (
          <a className="btn h-8" href="?">
            Replays
          </a>
        )}
        {brain && (
          <button
            className={`btn h-8 ${brain.on ? "text-accent-ink" : ""}`}
            style={brain.on ? { background: "var(--tint-active)", borderColor: "var(--accent)" } : undefined}
            aria-pressed={brain.on}
            onClick={brain.toggle}
            aria-label="Side Brain (B)"
            data-tip={brain.available ? "Side Brain: a panel beside the replay that shows how the trained network decides each order (B)" : "Side Brain (B): this episode has no brain trace; open to see which do"}
            data-tip-pos="bottom"
          >
            <IconBrain size={15} />
            <span className="hidden sm:inline">Side Brain</span>
            {brain.available && !brain.on && <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)]" aria-hidden />}
          </button>
        )}
        {brain?.available && (
          <button className="btn h-8 px-2.5" onClick={brain.openTab} aria-label="Big view Brain, in a new tab (Shift + B)" data-tip="Big view Brain: the Brain mode dashboard on a whole browser tab, in step with this replay (Shift + B)" data-tip-pos="bottom">
            <IconWiden size={15} />
            <span className="hidden lg:inline">Big view Brain</span>
          </button>
        )}
        <DisplayMenu options={options} setOptions={setOptions} level={level} />
        <button className="btn h-8" onClick={onHelp} aria-label="Help">
          <IconHelp size={15} />
          <span className="hidden sm:inline">Help</span>
        </button>
        {IN_SITE && (
          <a href="../" className="btn-primary hidden h-8 md:inline-flex">
            Project site
            <IconArrowRight size={15} />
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

function DisplayMenu({ options, setOptions, level }: { options: SceneOptions; setOptions: React.Dispatch<React.SetStateAction<SceneOptions>>; level: Quality }) {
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
      <button className="btn h-8" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-label={`Display: theme, quality (${level}), relief`}>
        <IconLayers size={15} />
        <span className="hidden sm:inline">Display</span>
        <span className="hidden capitalize text-muted sm:inline">{level}</span>
      </button>
      {open && (
        <div className="glass absolute right-0 top-10 w-64 rounded-[16px] p-2">
          <div className="px-2 py-1">
            <div className="text-[13px]">Theme</div>
            <div className="mt-1.5 grid grid-cols-2 gap-1">
              {(["dark", "light"] as const).map((t) => (
                <button
                  key={t}
                  className={`px-1 py-1 text-[12.5px] capitalize transition-colors ${theme === t ? "font-medium text-accent-ink" : "text-muted hover:text-fg"}`}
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
          <div className="px-2 pb-1 pt-1 text-micro text-muted">Map layers: the Layers panel on the left.</div>
          <div className="my-1.5 h-px bg-line-soft" />
          <div className="px-2 py-1">
            <div className="text-[13px]">Quality</div>
            <div className="mt-1.5 grid grid-cols-4 gap-1">
              {(["auto", ...QUALITY_LEVELS] as const).map((qv) => (
                <button
                  key={qv}
                  className={`px-1 py-1 text-[12.5px] capitalize transition-colors ${options.quality === qv ? "font-medium text-accent-ink" : "text-muted hover:text-fg"}`}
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
              max={1.5}
              step={0.1}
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
    ["Console narrower / wider (rail · panel · large)", ["[", "]"]],
    ["Side Brain: how the trained commander decides, beside the replay (its episodes)", ["B"]],
    ["Brain mode: previous / next decision", ["<", ">"]],
    ["Big view Brain: the dashboard in a new tab (follows this replay)", ["Shift", "B"]],
    ["This help", ["H"]],
  ];
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4" onClick={onClose}>
      <div className="surface max-h-full w-full max-w-xl overflow-y-auto rounded-card" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Controls and shortcuts">
        <div className="flex items-center justify-between px-6 pt-6 pb-4">
          <h2 className="text-display tracking-[-0.03em]">Controls & shortcuts</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close">
            <IconClose />
          </button>
        </div>
        <div className="mx-6 divide-y divide-line-soft border-t border-line-soft">
          {rows.map(([what, keys]) => (
            <div key={what} className="flex items-center justify-between gap-4 py-2.5 text-[14px]">
              <span>{what}</span>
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
        <div className="px-6 pt-5 pb-3 text-[13px] leading-relaxed text-muted">
          The world has no edge: fly out to the helibase and the water the helicopters dip from. Units are shown only where the simulation put them: inside
          each minute they move along the path Python recorded (or straight between its 1-minute positions when the file has none). Aircraft height is
          drawn by the viewer; the simulation has none.
        </div>
        <div className="px-6 pb-6 text-[11.5px] leading-relaxed text-faint">
          Map data: © OpenStreetMap contributors (ODbL 1.0) · Copernicus DEM GLO-30 (© DLR e.V., © Airbus Defence and Space, provided under COPERNICUS by
          the EU and ESA) · ESA WorldCover 2021 (CC BY 4.0).
        </div>
      </div>
    </div>
  );
}
