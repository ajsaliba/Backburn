// The simulator's workspace around the 3D view (D132, D144), in the same design as the project website.
//
//   ┌ see-through top bar over the map: mark · episode · status · View · Help ─┐ sidebar, three headings; the open
//   │ 3D / 2D view, edge to edge (map overlays: clock + wind, camera toolbar,  │ one expands, the others stay as
//   │ legend, cursor readout, scale, 2D/3D, unit cameras)                      │ large grey titles:
//   ├ dock: transport + timeline ──────────────────────────────────────────────│  Command  situation, roster, orders
//   │ dock: damage · rate of spread · elevation profile · events/log           │  Incident overview, weather, fire
//   └──────────────────────────────────────────────────────────────────────────┴  Layers   what the map shows
//
// The sidebar runs the full height (it is the commander's console); the dock sits under the view only, so the map and
// its timeline and charts read as one block. The dock's charts fold away (the transport bar stays) to give the view
// more room; below the `lg` breakpoint everything stacks and the charts start folded.

import { useState } from "react";
import type { CameraBus } from "../lib/camera";
import type { MapFile, RunEntry } from "../lib/data";
import { humanize, policyLabel, unitShortName } from "../lib/labels";
import type { Replay } from "../lib/replay";
import { AboutCard, Chart, clock, SidePanel, TransportBar } from "./Hud";
import { KeyEvents, ProfileChart, SpreadChart, useSpread, WaterLog } from "./Analysis";
import type { Playhead } from "./Director";
import type { SceneOptions } from "./Scene";
import { setView, viewOf, VIEWS, type ColourLayer } from "../lib/layers";

export type SidebarTab = "command" | "incident" | "layers";
const TABS: { id: SidebarTab; label: string }[] = [
  { id: "command", label: "Command" },
  { id: "incident", label: "Incident" },
  { id: "layers", label: "Layers" },
];

/** Compass name of a bearing in degrees. */
const compass = (deg: number) => ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round((((deg % 360) + 360) % 360) / 45) % 8];

// ---------------------------------------------------------------- sidebar

interface SidebarProps {
  tab: SidebarTab;
  setTab: (t: SidebarTab) => void;
  replay: Replay;
  map: MapFile;
  mapName: string;
  run: RunEntry;
  frame: number;
  bus: CameraBus;
  followed: string | null;
  options: SceneOptions;
  setOptions: React.Dispatch<React.SetStateAction<SceneOptions>>;
}

export function Sidebar({ tab, setTab, replay, map, mapName, run, frame, bus, followed, options, setOptions }: SidebarProps) {
  return (
    <aside className="flex w-full shrink-0 flex-col border-t border-line-soft bg-bg pt-3 lg:min-h-0 lg:w-[400px] lg:border-t-0 lg:border-l">
      {TABS.map((t, i) => {
        const open = tab === t.id;
        return (
          <section key={t.id} className={`flex flex-col px-6 ${open ? "lg:min-h-0 lg:flex-1" : "shrink-0"}`}>
            <h2 className={i > 0 ? "border-t border-line-soft" : ""}>
              <button
                aria-expanded={open}
                onClick={() => setTab(t.id)}
                className={`w-full text-left font-medium tracking-[-0.03em] transition-colors duration-300 ${open ? "pt-3 pb-1 text-[32px] leading-tight text-fg" : "py-2 text-[26px] leading-tight text-faint hover:text-fg"}`}
              >
                {t.label}
              </button>
            </h2>
            {open && (
              <div className="panel-in scroll-thin -mx-6 px-6 pb-4 lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
                {t.id === "command" && <SidePanel replay={replay} frame={frame} run={run} mapName={mapName} bus={bus} followed={followed} />}
                {t.id === "incident" && <IncidentPanel replay={replay} map={map} mapName={mapName} run={run} frame={frame} />}
                {t.id === "layers" && <LayersPanel options={options} setOptions={setOptions} replay={replay} frame={frame} />}
              </div>
            )}
          </section>
        );
      })}
    </aside>
  );
}

/** Key–value rows, like an incident summary sheet. */
function Facts({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className="mt-3 divide-y divide-line-soft border-t border-line-soft text-[13.5px]">
      {rows.map(([k, v]) => (
        <div key={k} className="flex items-baseline justify-between gap-4 py-2.5">
          <dt className="text-muted">{k}</dt>
          <dd className="text-right text-fg">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

function IncidentPanel({ replay, map, mapName, run, frame }: { replay: Replay; map: MapFile; mapName: string; run: RunEntry; frame: number }) {
  const f = replay.frames[frame];
  const last = replay.frames[replay.frames.length - 1];
  const spread = useSpread(replay);
  const scenario = (replay.config.scenario ?? {}) as { moisture?: string };
  const burning = replay.burningAt[frame];
  const ended = replay.complete && f.t >= replay.ending.t;
  const status = ended ? humanize(replay.ending.reason) : burning ? "Active" : f.metrics.burned_ha > 0 ? "No active fire" : "Not started";
  return (
    <div className="flex flex-col gap-7 pt-3">
      <section>
        <h3 className="section-title">Incident overview</h3>
        <Facts
          rows={[
            ["Incident", mapName],
            ["Map / tile", <span className="font-mono">{replay.header.tileId ?? map.id}</span>],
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
        <span className="text-[12px] text-faint">at {clock(replay.hourAt(frame))}, as the simulator used them</span>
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
      <AboutCard replay={replay} run={run} mapName={mapName} />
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
          <button key={l.key} role="switch" aria-checked={on} onClick={() => setOptions((o) => ({ ...o, [l.key]: !o[l.key] }))} className="group flex w-full items-center gap-3.5 py-2 text-left">
            <span className={`flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-full transition-colors ${on ? "bg-accent text-on-accent" : "border border-line group-hover:border-fg"}`}>
              {on && (
                <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                  <path d="M5 13l4.5 4.5L19 7.5" />
                </svg>
              )}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-[14.5px] text-fg">{l.label}</span>
              <span className="block truncate text-[12px] text-muted">{l.hint}</span>
            </span>
          </button>
        );
      })}
    </div>
  );
}

function LayersPanel({ options, setOptions, replay, frame }: { options: SceneOptions; setOptions: React.Dispatch<React.SetStateAction<SceneOptions>>; replay: Replay; frame: number }) {
  const flame = replay.frames[frame].metrics.flame_length_max_m;
  return (
    <div className="flex flex-col gap-7 pt-3">
      <section>
        <h3 className="section-title">View</h3>
        <div className="mt-2 flex flex-col gap-1.5 border-t border-line-soft pt-2.5" role="radiogroup" aria-label="3D, 2D map or truth view">
          {VIEWS.map((v) => (
            <button
              key={v.id}
              role="radio"
              aria-checked={viewOf(options) === v.id}
              className={`text-left text-[14px] transition-colors ${viewOf(options) === v.id ? "font-medium text-accent-ink" : "text-muted hover:text-fg"}`}
              onClick={() => setOptions((o) => setView(o, v.id))}
            >
              {v.label}
            </button>
          ))}
        </div>
        <p className="mt-2 text-[12px] leading-relaxed text-muted">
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
                className="flex w-full flex-col py-2 text-left disabled:cursor-not-allowed"
              >
                <span className={`text-[14.5px] ${on ? "font-medium text-accent-ink" : c.data ? "text-fg" : "text-faint"}`}>{c.label}</span>
                <span className={`text-[12px] ${c.data ? "text-muted" : "text-faint"}`}>{c.hint}</span>
              </button>
            );
          })}
        </div>
        {options.colour === "heat" && (
          <p className="mt-2 text-[12px] leading-relaxed text-muted">
            Longest flame now: <span className="font-mono text-fg">{flame != null ? `${flame.toFixed(1)} m` : "no data"}</span>. The episode records one flame length per minute (the hottest cell), not one per cell, so
            the colours show the burning stage, not a temperature.
          </p>
        )}
        {options.colour === "arrival" && <p className="mt-2 text-[12px] leading-relaxed text-muted">Yellow = reached early, purple = reached late (0 to 6 h). Only cells the fire has reached by now are coloured.</p>}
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

// ---------------------------------------------------------------- dock

interface DockProps {
  replay: Replay;
  map: MapFile;
  frame: number;
  playing: boolean;
  playhead: React.MutableRefObject<Playhead>;
  onChange: () => void;
  followed: string | null;
}

function Card({ title, aside, children }: { title: string; aside?: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col border-t border-line pt-2">
      <div className="flex items-baseline gap-2">
        <h3 className="whitespace-nowrap text-[14px] font-medium text-fg">{title}</h3>
        {aside && <span className="min-w-0 flex-1 truncate text-right text-[11.5px] text-faint">{aside}</span>}
      </div>
      <div className="min-h-0 flex-1 pt-1.5">{children}</div>
    </div>
  );
}

export function Dock({ replay, map, frame, playing, playhead, onChange, followed }: DockProps) {
  // Charts open on large screens; ?charts=0 starts folded (the direction check needs the full-height view).
  const [open, setOpen] = useState(() => new URLSearchParams(window.location.search).get("charts") !== "0" && (window.matchMedia?.("(min-width: 1024px)").matches ?? true));
  const [log, setLog] = useState<"events" | "water">("events");
  const toggle = (
    <button className="icon-btn shrink-0" aria-expanded={open} aria-label={open ? "Hide charts" : "Show charts"} data-tip={open ? "Hide charts" : "Show charts"} data-tip-pos="top" onClick={() => setOpen((o) => !o)}>
      <span className="text-[14px] leading-none">{open ? "▾" : "▴"}</span>
    </button>
  );
  return (
    <div className="shrink-0 bg-bg">
      <TransportBar replay={replay} playhead={playhead} frame={frame} playing={playing} onChange={onChange} right={toggle} />
      {open && (
        <div className="grid grid-cols-1 gap-x-8 gap-y-4 px-5 pb-4 sm:grid-cols-2 xl:grid-cols-4">
          <Card title="Damage over time" aside="burned ha · value lost">
            <Chart replay={replay} frame={frame} height={110} />
          </Card>
          <Card title="Rate of spread" aside="ha per hour">
            <SpreadChart replay={replay} frame={frame} />
          </Card>
          <Card title="Elevation profile" aside={followed ? `${unitShortName(followed)} · ground along its route` : "follow a unit to see its route"}>
            {followed ? (
              <ProfileChart replay={replay} map={map} frame={frame} followed={followed} />
            ) : (
              <div className="grid h-[110px] place-items-center text-[12px] text-muted">Click a unit or a roster card.</div>
            )}
          </Card>
          <Card
            title={log === "events" ? "Key events" : "Water log"}
            aside={
              <span className="inline-flex gap-1">
                {(["events", "water"] as const).map((k) => (
                  <button key={k} className={`px-1 ${log === k ? "font-medium text-accent-ink" : "hover:text-fg"}`} onClick={() => setLog(k)}>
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
