// The HUD around the map (V1.5, D179; before: D132, D144). The map fills the window; everything else sits on its edges
// in a fixed place, so the parts the next batches add already have their spot (docs/audit/viewer/v1.5/REPORT.md):
//
// V6 (forest redesign): the console moved to the LEFT. V6b: three sizes, never hidden: Rail (72 px, icons + labels) ↔
// Panel (360 px) ↔ Large detail (600 px: wider tables, charts, more unit columns); one 8 px grid, every surface a
// floating "glass-lite" card that shares its top edge with the status cards.
//   ┌ top bar: mark · episode / live run · status ─────────────────── Display (quality) · Help ┐
//   │ ┌───┐ ┌─────────┐ ┌status cards (clock, wind, burned, value lost, units)┐  unit column:   │
//   │ │Cmd│ │ panel   │  map tools                                               following ·    │
//   │ │Inc│ │ (360 or │                    M A P                                 sensor picture │
//   │ │Lay│ │  600)   │  legend                                                                 │
//   │ │Liv│ │         │  view bar: 3D 2D Truth · colour layer · Legend         north · scale    │
//   │ │Cha│ │         │ ┌charts drawer (opens over the map)──────────────────────────────────┐ │
//   │ │ › │ └─────────┘ └────────────────────────────────────────────────────────────────────┘ │
//   └ transport bar: play · time · timeline with event ticks · speed ──────────────────────────┘
//
// `Console` = the rail (always there) + one panel that slides in over the map; `Dock` = the transport bar (a real row
// under the map); `ChartsDrawer` = the charts, over the bottom of the map. Opening a panel never resizes the 3D canvas.

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import type { CameraBus } from "../lib/camera";
import type { MapFile, RunEntry } from "../lib/data";
import { humanize, policyLabel, tileArea, tileOf, unitShortName } from "../lib/labels";
import type { Replay } from "../lib/replay";
import { AboutCard, Chart, clock, SidePanel, TransportBar } from "./Hud";
import { KeyEvents, ProfileChart, SpreadChart, useSpread, WaterLog } from "./Analysis";
import type { Playhead } from "./Director";
import { IconChart, IconChevron, IconClose, IconFlame, IconLayers, IconLive, IconNarrow, IconTarget, IconWiden } from "./icons";
import LiveBar, { LiveSetup, WindShift } from "./LiveBar";
import type { SceneOptions } from "./Scene";
import { setView, viewOf, VIEWS, type ColourLayer } from "../lib/layers";
import type { ConsoleSize, ConsoleTab } from "../lib/consoleSize";

export type SidebarTab = ConsoleTab;
/** Live mode props of the console (D197): the setup's clicked point, and the wind shift of a running live episode. */
export interface LiveProps {
  params: URLSearchParams;
  on: boolean;
  setup?: { pick: { x: number; y: number } | null };
  windShift?: (speed: number, dir: number) => Promise<void>;
}
const TABS: { id: SidebarTab; label: string; hint: string; Icon: (p: { size?: number }) => JSX.Element }[] = [
  { id: "command", label: "Command", hint: "Situation, units, the commander's orders", Icon: IconTarget },
  { id: "incident", label: "Incident", hint: "The episode, weather and fire behaviour", Icon: IconFlame },
  { id: "layers", label: "Layers", hint: "What the map shows", Icon: IconLayers },
  { id: "live", label: "Live", hint: "Run the simulator and watch it", Icon: IconLive },
];

/** Compass name of a bearing in degrees. */
const compass = (deg: number) => ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round((((deg % 360) + 360) % 360) / 45) % 8];

/** `value`, but a change to false arrives `ms` later: a closing panel keeps its content while it fades out. */
function useLingering(value: boolean, ms: number): boolean {
  const [late, setLate] = useState(value);
  useEffect(() => {
    if (value) return setLate(true);
    const id = window.setTimeout(() => setLate(false), ms);
    return () => window.clearTimeout(id);
  }, [value, ms]);
  return value || late;
}

// ---------------------------------------------------------------- console (rail + panel)

interface ConsoleProps {
  tab: SidebarTab;
  /** V6b: Rail (icons + labels, never hidden) · Panel · Large detail. */
  size: ConsoleSize;
  /** A rail button was pressed: open that section, or fold back to the rail when it is the open one. */
  onTab: (t: SidebarTab) => void;
  onSize: (s: ConsoleSize) => void;
  /** The chevron at the bottom of the rail: open again at the last open size, or fold to the rail. */
  onToggle: () => void;
  replay: Replay;
  map: MapFile;
  mapName: string;
  run: RunEntry;
  frame: number;
  bus: CameraBus;
  followed: string | null;
  options: SceneOptions;
  setOptions: React.Dispatch<React.SetStateAction<SceneOptions>>;
  /** Live mode: the page's query (the start form writes it) and whether a live episode is on this page. Absent = no Live panel (site copy). */
  live?: LiveProps;
  /** The Charts item of the nav toggles the charts drawer. */
  charts: boolean;
  onCharts: () => void;
}

/** A length token of tokens.css in px / ms, read from the element (so the motion uses the same numbers as the layout). */
const token = (el: Element, name: string) => parseFloat(getComputedStyle(el).getPropertyValue(name)) || 0;

/**
 * Panel ↔ Large without a layout jump: the panel's width changes once, and a clip-path reveals (wider) or hides
 * (narrower) the difference, so nothing inside re-lays out frame by frame (composite only). Narrowing keeps the wide
 * layout until the clip has closed, then switches.
 */
function usePanelWidth(wide: boolean, open: boolean, ref: React.RefObject<HTMLDivElement>): boolean {
  const [drawnWide, setDrawnWide] = useState(wide);
  const running = useRef<Animation | null>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    running.current?.cancel();
    running.current = null;
    if (wide === drawnWide) return;
    if (!el || !open || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return setDrawnWide(wide);
    const d = token(el, "--panel-lg-w") - token(el, "--panel-w");
    const r = token(el, "--radius-card");
    const shut = `inset(0 ${d}px 0 0 round ${r}px)`;
    const full = `inset(0 0 0 0 round ${r}px)`;
    const easing = getComputedStyle(el).getPropertyValue("--ease-out").trim() || "ease-out";
    if (wide) {
      setDrawnWide(true);
      running.current = el.animate([{ clipPath: shut }, { clipPath: full }], { duration: token(el, "--t-in"), easing });
    } else {
      // --t-in both ways: the status cards beside the console move over --t-in too, so the edge and the cards stay together.
      const a = el.animate([{ clipPath: full }, { clipPath: shut }], { duration: token(el, "--t-in"), easing, fill: "forwards" });
      a.onfinish = () => {
        flushSync(() => setDrawnWide(false)); // the narrow layout is on screen before the clip is lifted
        a.cancel();
      };
      running.current = a;
    }
  }, [wide, open]); // eslint-disable-line react-hooks/exhaustive-deps
  return drawnWide;
}

/** One console section in its own scroller: it keeps its scroll position, fades in, and fades out when left. */
function Section({ id, leaving, scrolls, children }: { id: SidebarTab; leaving?: boolean; scrolls: React.MutableRefObject<Partial<Record<SidebarTab, number>>>; children: React.ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (ref.current) ref.current.scrollTop = scrolls.current[id] ?? 0;
  }, [id, scrolls]);
  return (
    <div
      ref={ref}
      data-leaving={leaving ? "" : undefined}
      aria-hidden={leaving || undefined}
      className="console-section scroll-thin absolute inset-0 overflow-y-auto px-4 pb-5"
      onScroll={leaving ? undefined : (e) => (scrolls.current[id] = e.currentTarget.scrollTop)}
    >
      {children}
    </div>
  );
}

export function Console({ tab, size, onTab, onSize, onToggle, replay, map, mapName, run, frame, bus, followed, options, setOptions, live, charts, onCharts }: ConsoleProps) {
  const tabs = TABS.filter((t) => t.id !== "live" || live);
  const open = size !== "rail";
  const wide = size === "large";
  const shown = useLingering(open, 160); // the content stays while the panel fades out
  const title = tabs.find((t) => t.id === tab)?.label ?? "";
  const panelRef = useRef<HTMLDivElement>(null);
  const drawnWide = usePanelWidth(wide, open, panelRef);

  // The active indicator: one pill for the whole rail, moved to the active item (measured, so labels may wrap).
  const items = useRef<Partial<Record<SidebarTab, HTMLButtonElement | null>>>({});
  const [ind, setInd] = useState<{ y: number; instant: boolean } | null>(null);
  useLayoutEffect(() => {
    const el = items.current[tab];
    if (el) setInd((prev) => ({ y: el.offsetTop, instant: prev == null }));
  }, [tab, tabs.length]);

  // Sections cross-fade: the one being left stays mounted for one fade, under the new one.
  const scrolls = useRef<Partial<Record<SidebarTab, number>>>({});
  const [leaving, setLeaving] = useState<SidebarTab | null>(null);
  const lastTab = useRef(tab);
  useEffect(() => {
    if (lastTab.current === tab) return;
    setLeaving(lastTab.current);
    lastTab.current = tab;
    const id = window.setTimeout(() => setLeaving(null), 200);
    return () => window.clearTimeout(id);
  }, [tab]);

  const body = (t: SidebarTab) => (
    <>
      {t === "command" && <SidePanel replay={replay} frame={frame} run={run} mapName={mapName} bus={bus} followed={followed} wide={drawnWide} />}
      {t === "incident" && <IncidentPanel replay={replay} map={map} mapName={mapName} run={run} frame={frame} wide={drawnWide} />}
      {t === "layers" && <LayersPanel options={options} setOptions={setOptions} replay={replay} frame={frame} wide={drawnWide} />}
      {t === "live" && live && <LivePanel live={live} replay={replay} map={map} />}
    </>
  );

  return (
    <aside className="pointer-events-none absolute bottom-edge left-edge top-[calc(var(--bar-h)+var(--edge))] z-20 flex gap-edge" aria-label="Console">
      {/* The rail (V6b): always there. One indicator glides to the active section; Charts is a toggle; the chevron at the
          bottom opens or folds the panel ([ and ] step through Rail · Panel · Large). */}
      <nav data-hud className="surface pointer-events-auto relative flex w-rail shrink-0 flex-col gap-1 rounded-card px-1.5 py-2" aria-label="Console sections">
        <span className="nav-ind" aria-hidden data-off={open && ind ? undefined : ""} data-instant={ind?.instant ? "" : undefined} style={{ transform: `translateY(${ind?.y ?? 8}px)` }} />
        {tabs.map(({ id, label, hint, Icon }) => {
          const on = open && tab === id;
          return (
            <button
              key={id}
              ref={(el) => (items.current[id] = el)}
              aria-pressed={on}
              aria-controls="console-panel"
              data-on={on ? "" : undefined}
              data-tip={hint}
              data-tip-pos="right"
              onClick={() => onTab(id)}
              className="nav-item"
            >
              <Icon size={18} />
              {label}
            </button>
          );
        })}
        <span className="mx-2.5 my-1 h-px shrink-0 bg-line-soft" aria-hidden />
        <button aria-pressed={charts} aria-controls="charts-drawer" data-pill={charts ? "" : undefined} data-tip="Charts: damage, spread, profile, events" data-tip-pos="right" onClick={onCharts} className="nav-item">
          <IconChart size={18} />
          Charts
        </button>
        <button
          className="nav-item mt-auto h-11 shrink-0"
          aria-label={open ? "Fold the console to the rail" : "Open the console panel"}
          aria-expanded={open}
          aria-controls="console-panel"
          data-tip={open ? "Fold to the rail  [" : "Open the panel  ]"}
          data-tip-pos="right"
          onClick={onToggle}
        >
          <IconChevron size={18} className={`transition-transform duration-200 ease-[var(--ease-out)] motion-reduce:transition-none ${open ? "rotate-90" : "-rotate-90"}`} />
        </button>
      </nav>
      <div
        ref={panelRef}
        data-hud
        data-open={open}
        data-from="left"
        id="console-panel"
        className="surface hud-slide pointer-events-auto flex flex-col overflow-hidden rounded-card"
        style={{ width: drawnWide ? "var(--panel-lg-w)" : "var(--panel-w)", maxWidth: "calc(100vw - var(--rail-w) - 3 * var(--edge))" }}
      >
        {shown && (
          <>
            <header className="flex h-12 shrink-0 items-center justify-between gap-1 pl-4 pr-2">
              <h2 className="truncate text-head font-medium tracking-[-0.02em]">{title}</h2>
              <span className="flex items-center">
                <button
                  className="icon-btn"
                  aria-label={wide ? "Narrower panel" : "Wider panel, more columns"}
                  data-tip={wide ? "Narrower  [" : "Wider: more columns  ]"}
                  data-tip-pos="bottom"
                  onClick={() => onSize(wide ? "panel" : "large")}
                >
                  {wide ? <IconNarrow size={17} /> : <IconWiden size={17} />}
                </button>
                <button className="icon-btn" aria-label="Fold the console to the rail" data-tip="Fold to the rail" data-tip-pos="bottom" onClick={() => onSize("rail")}>
                  <IconClose size={15} />
                </button>
              </span>
            </header>
            <div className="relative min-h-0 flex-1">
              {leaving && leaving !== tab && (
                <Section key={leaving} id={leaving} leaving scrolls={scrolls}>
                  {body(leaving)}
                </Section>
              )}
              <Section key={tab} id={tab} scrolls={scrolls}>
                {body(tab)}
              </Section>
            </div>
          </>
        )}
      </div>
    </aside>
  );
}

/** The Live panel: start a live episode (tile, commander, seed, start hour). V5 adds the map picker, the ignition click and the wind here. */
function LivePanel({ live, replay, map }: { live: LiveProps; replay: Replay; map: MapFile }) {
  if (live.setup) return <LiveSetup params={live.params} replay={replay} map={map} pick={live.setup.pick} />;
  return (
    <div className="flex flex-col gap-4 pt-1">
      {live.windShift && !replay.complete && <WindShift windShift={live.windShift} replay={replay} />}
      <p className="text-label leading-relaxed text-muted">
        {live.on
          ? replay.complete
            ? "This live run has ended. Start another one below."
            : "The simulator is running this episode now. A new start replaces it."
          : "Runs the simulator on this computer and draws each minute as it is computed. It needs the live server (uv run python -m src.server.live)."}
      </p>
      <LiveBar params={live.params} />
    </div>
  );
}

/** Key–value rows, like an incident summary sheet. */
function Facts({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className="mt-2 divide-y divide-line-soft border-t border-line-soft text-body">
      {rows.map(([k, v]) => (
        <div key={k} className="flex items-baseline justify-between gap-4 py-2">
          <dt className="text-muted">{k}</dt>
          <dd className="text-right text-fg">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

function IncidentPanel({ replay, map, mapName, run, frame, wide }: { replay: Replay; map: MapFile; mapName: string; run: RunEntry; frame: number; wide?: boolean }) {
  const f = replay.frames[frame];
  const last = replay.frames[replay.frames.length - 1];
  const spread = useSpread(replay);
  const scenario = (replay.config.scenario ?? {}) as { moisture?: string };
  const burning = replay.burningAt[frame];
  const ended = replay.complete && f.t >= replay.ending.t;
  const status = ended ? humanize(replay.ending.reason) : burning ? "Active" : f.metrics.burned_ha > 0 ? "No active fire" : "Not started";
  // Large detail (V6b): the two fact sheets side by side, then the damage and spread charts.
  return (
    <div className={wide ? "grid grid-cols-2 gap-x-8 gap-y-6 pt-1" : "flex flex-col gap-6 pt-1"}>
      <section>
        <h3 className="section-title">Incident overview</h3>
        <Facts
          rows={[
            ["Incident", mapName],
            ["Governorate", tileArea(replay.header.tileId ?? tileOf(map.id)) || "Not in the tile catalogue"],
            ["Commander", `${policyLabel(run.policy)} · seed ${run.seed}`],
            ["Start", `${clock(replay.startHour)} local`],
            ["Recorded", `${Math.round(last.t / 60)} h ${last.t % 60} min`],
            ["Status", status],
            ["Burned", `${f.metrics.burned_ha.toFixed(1)} ha`],
            ["Value lost", `${Math.round(f.metrics.value_lost).toLocaleString()} pts`],
          ]}
        />
      </section>
      <section>
        <h3 className="section-title">Weather &amp; fire behaviour</h3>
        <span className="text-label text-muted">at {clock(replay.hourAt(frame))}, as the simulator used them</span>
        <Facts
          rows={[
            ["Wind", `${f.wind.speed.toFixed(1)} m/s · ${(f.wind.speed * 3.6).toFixed(0)} km/h`],
            ["From", `${compass(f.wind.dir)} (${Math.round(f.wind.dir)}°)`],
            ["Fuel moisture", scenario.moisture ? humanize(scenario.moisture) : "—"],
            ["Burning cells", burning.toLocaleString()],
            ["Flame length", f.metrics.flame_length_max_m != null ? `${f.metrics.flame_length_max_m.toFixed(1)} m at the hottest cell` : "no data in this file"],
            ["Rate of spread", `${spread.y[frame].toFixed(1)} ha/h`],
            ["Light", replay.hourAt(frame) >= 6 && replay.hourAt(frame) < 18 ? "Day · aircraft fly" : "Night · aircraft grounded"],
          ]}
        />
      </section>
      {wide && (
        <section className="col-span-2 grid grid-cols-2 gap-x-8">
          <div className="min-w-0">
            <h3 className="section-title">Damage over time</h3>
            <span className="text-label text-muted">burned ha · value lost, recorded each minute</span>
            <div className="mt-2 border-t border-line-soft pt-2">
              <Chart replay={replay} frame={frame} height={150} />
            </div>
          </div>
          <div className="min-w-0">
            <h3 className="section-title">Rate of spread</h3>
            <span className="text-label text-muted">ha per hour</span>
            <div className="mt-2 border-t border-line-soft pt-2">
              <SpreadChart replay={replay} frame={frame} />
            </div>
          </div>
        </section>
      )}
      <div className={wide ? "col-span-2" : ""}>
        <AboutCard replay={replay} run={run} mapName={mapName} />
      </div>
    </div>
  );
}

type Toggle = { key: keyof SceneOptions; label: string; hint: string };

/** What the simulator recorded, drawn on the map (VIEWER_PLAN V1). */
const DATA_LAYERS: Toggle[] = [
  { key: "showWet", label: "Wet cells", hint: "stronger blue = more wet time left (recorded)" },
  { key: "showFirebreaks", label: "Firebreaks", hint: "line cut by the crews, cell by cell" },
  { key: "showRoads", label: "Roads", hint: "OpenStreetMap roads the engines drive on" },
  { key: "showSectors", label: "Sectors", hint: "the commander's 8 × 8 sectors and orders" },
  { key: "showPaths", label: "Unit paths", hint: "every unit's recorded path so far" },
  { key: "showHistory", label: "Fire history", hint: "hourly perimeters, spread path, ignitions" },
  { key: "showWind", label: "Wind", hint: "streamlines of the recorded wind" },
  { key: "truthInset", label: "Truth inset", hint: "a small raw view beside the 3D / 2D view" },
];

/** How the scene is dressed: nothing here changes the data. */
const LOOK_LAYERS: Toggle[] = [
  { key: "showVegetation", label: "Trees & houses", hint: "true-size forest, maquis and villages" },
  { key: "showLabels", label: "Labels", hint: "units, places, perimeters, peaks" },
  { key: "showPeaks", label: "Peaks", hint: "highest summits with elevation" },
  { key: "bloom", label: "Fire glow", hint: "bloom on flames and lights (High quality)" },
];

/** The colour layers: one at a time. `data: false` = the episode does not record it, so it cannot be chosen. */
const COLOUR_LAYERS: { id: ColourLayer | "threat"; label: string; hint: string; data: boolean }[] = [
  { id: "normal", label: "Normal", hint: "the terrain with the fire on it", data: true },
  { id: "heat", label: "Heat / IR", hint: "flaming, smouldering, cooling ground: from the recorded times", data: true },
  { id: "arrival", label: "Fire arrival", hint: "the minute the fire reached each cell (recorded)", data: true },
  { id: "threat", label: "Threat map", hint: "no data: the commander's threat map is not in the episode", data: false },
];

function Switches({ rows, options, setOptions }: { rows: Toggle[]; options: SceneOptions; setOptions: React.Dispatch<React.SetStateAction<SceneOptions>> }) {
  return (
    <div className="mt-2 divide-y divide-line-soft border-t border-line-soft">
      {rows.map((l) => {
        const on = Boolean(options[l.key]);
        return (
          <button key={l.key} role="switch" aria-checked={on} onClick={() => setOptions((o) => ({ ...o, [l.key]: !o[l.key] }))} className="group flex w-full items-center gap-3 py-1.5 text-left">
            <span className={`flex h-[18px] w-[18px] shrink-0 items-center justify-center transition-colors ${on ? "bg-accent text-on-accent" : "border border-line group-hover:border-fg"}`}>
              {on && (
                <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                  <path d="M5 13l4.5 4.5L19 7.5" />
                </svg>
              )}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-body text-fg">{l.label}</span>
              <span className="block truncate text-label text-muted">{l.hint}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}

function LayersPanel({ options, setOptions, replay, frame, wide }: { options: SceneOptions; setOptions: React.Dispatch<React.SetStateAction<SceneOptions>>; replay: Replay; frame: number; wide?: boolean }) {
  const flame = replay.frames[frame].metrics.flame_length_max_m;
  // Large detail (V6b): two columns (view + colour layer | recorded data + scenery).
  return (
    <div className={wide ? "grid grid-cols-2 gap-x-8 gap-y-6 pt-1" : "flex flex-col gap-6 pt-1"}>
      <section>
        <h3 className="section-title">View</h3>
        <div className="mt-2 flex flex-col gap-1.5 border-t border-line-soft pt-2.5" role="radiogroup" aria-label="3D, 2D map or truth view">
          {VIEWS.map((v) => (
            <button
              key={v.id}
              role="radio"
              aria-checked={viewOf(options) === v.id}
              className={`text-left text-body transition-colors ${viewOf(options) === v.id ? "font-medium text-accent-ink" : "text-muted hover:text-fg"}`}
              onClick={() => setOptions((o) => setView(o, v.id))}
            >
              {v.label}
            </button>
          ))}
        </div>
        <p className="mt-2 text-label leading-relaxed text-muted">
          The truth view draws the episode file as it is: one square per cell, a dot per recorded unit position, no smoothing. The 3D and 2D views are checked against it.
        </p>
      </section>
      <section>
        <h3 className="section-title">Colour layer</h3>
        <div className="mt-2 divide-y divide-line-soft border-t border-line-soft" role="radiogroup" aria-label="Colour layer">
          {COLOUR_LAYERS.map((c) => {
            const on = c.data && options.colour === c.id;
            return (
              <button
                key={c.id}
                role="radio"
                aria-checked={on}
                aria-disabled={!c.data}
                disabled={!c.data}
                onClick={() => c.id !== "threat" && setOptions((o) => ({ ...o, colour: c.id as ColourLayer }))}
                className="flex w-full flex-col py-1.5 text-left disabled:cursor-not-allowed"
              >
                <span className={`text-body ${on ? "font-medium text-accent-ink" : c.data ? "text-fg" : "text-faint"}`}>{c.label}</span>
                <span className={`text-label ${c.data ? "text-muted" : "text-faint"}`}>{c.hint}</span>
              </button>
            );
          })}
        </div>
        {options.colour === "heat" && (
          <p className="mt-2 text-label leading-relaxed text-muted">
            Longest flame now: <span className="font-mono text-fg">{flame != null ? `${flame.toFixed(1)} m` : "no data"}</span>. The episode records one flame length per minute (the hottest cell), not one per cell, so
            the colours show the burning stage, not a temperature.
          </p>
        )}
        {options.colour === "arrival" && <p className="mt-2 text-label leading-relaxed text-muted">Yellow = reached early, purple = reached late (0 to 6 h). Only cells the fire has reached by now are coloured.</p>}
      </section>
      <section>
        <h3 className="section-title">Recorded data</h3>
        <Switches rows={DATA_LAYERS} options={options} setOptions={setOptions} />
      </section>
      <section>
        <h3 className="section-title">Scenery</h3>
        <Switches rows={LOOK_LAYERS} options={options} setOptions={setOptions} />
      </section>
    </div>
  );
}

// ---------------------------------------------------------------- dock (transport bar) and charts drawer

interface DockProps {
  replay: Replay;
  frame: number;
  playing: boolean;
  playhead: React.MutableRefObject<Playhead>;
  onChange: () => void;
  charts: boolean;
  setCharts: (open: boolean) => void;
}

/** The transport bar: a real row under the map (play, time, timeline, speed) with the button that opens the charts. */
export function Dock({ replay, frame, playing, playhead, onChange, charts, setCharts }: DockProps) {
  const toggle = (
    <button className="btn h-8 shrink-0 px-2.5" aria-expanded={charts} aria-controls="charts-drawer" onClick={() => setCharts(!charts)}>
      Charts
      <IconChevron size={14} className={`transition-transform duration-150 ${charts ? "" : "rotate-180"}`} />
    </button>
  );
  return <TransportBar replay={replay} playhead={playhead} frame={frame} playing={playing} onChange={onChange} right={toggle} />;
}

function Card({ title, aside, className = "", children }: { title: string; aside?: React.ReactNode; className?: string; children: React.ReactNode }) {
  return (
    <div className={`min-w-0 flex-col ${className || "flex"}`}>
      <div className="flex items-baseline gap-2">
        <h3 className="whitespace-nowrap text-body font-medium text-fg">{title}</h3>
        {aside && <span className="min-w-0 flex-1 truncate text-right text-micro text-muted">{aside}</span>}
      </div>
      <div className="min-h-0 flex-1 pt-1">{children}</div>
    </div>
  );
}

interface DrawerProps {
  open: boolean;
  replay: Replay;
  map: MapFile;
  frame: number;
  playhead: React.MutableRefObject<Playhead>;
  onChange: () => void;
  followed: string | null;
}

/** Charts and logs over the bottom of the map: damage, rate of spread, the followed unit's elevation profile, events / water. */
export function ChartsDrawer({ open, replay, map, frame, playhead, onChange, followed }: DrawerProps) {
  const [log, setLog] = useState<"events" | "water">("events");
  const shown = useLingering(open, 160);
  return (
    <div
      id="charts-drawer"
      data-hud
      data-open={open}
      data-from="bottom"
      className="surface hud-slide @container absolute bottom-edge right-edge z-10 h-drawer overflow-hidden rounded-card"
      style={{ left: "calc(var(--console-w) + var(--edge))" }}
    >
      {shown && (
        <div className="grid h-full grid-cols-3 gap-x-6 px-4 py-3 @5xl:grid-cols-4">
          <Card title="Damage over time" aside="burned ha · value lost">
            <Chart replay={replay} frame={frame} height={110} />
          </Card>
          <Card title="Rate of spread" aside="ha per hour">
            <SpreadChart replay={replay} frame={frame} />
          </Card>
          <Card className="hidden @5xl:flex" title="Elevation profile" aside={followed ? `${unitShortName(followed)} · ground along its route` : undefined}>
            {followed ? (
              <ProfileChart replay={replay} map={map} frame={frame} followed={followed} />
            ) : (
              <div className="grid h-[110px] place-items-center text-label text-muted">Follow a unit to see the ground along its route.</div>
            )}
          </Card>
          <Card
            title={log === "events" ? "Key events" : "Water log"}
            aside={
              <span className="inline-flex" role="group" aria-label="Events or water log">
                {(["events", "water"] as const).map((k) => (
                  <button key={k} aria-pressed={log === k} className="seg h-5 px-1.5 text-micro" onClick={() => setLog(k)}>
                    {k === "events" ? "Events" : "Water"}
                  </button>
                ))}
              </span>
            }
          >
            <div className="scroll-thin h-[110px] overflow-y-auto">
              {log === "events" ? <KeyEvents replay={replay} frame={frame} playhead={playhead} onSeek={onChange} /> : <WaterLog replay={replay} frame={frame} />}
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
