// The simulator's workspace around the 3D view (D132): how the screen is divided, like an incident-command or
// training-simulator console.
//
//   ┌ top bar: product · episode · place · simulated time · replay/live status · View · Help ──────────────┐
//   │ 3D / 2D view (map overlays: clock + wind, camera toolbar,      │ sidebar, three tabs:                 │
//   │ legend, cursor readout, scale, 2D/3D, unit cameras)            │  Command  situation, roster, orders  │
//   ├ dock: transport + timeline ─────────────────────────────────── │  Incident overview, weather, fire,   │
//   │ dock: damage · rate of spread · elevation profile · events/log │           about this episode         │
//   └────────────────────────────────────────────────────────────────┴  Layers   what the map shows ───────┘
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
    <aside className="flex w-full flex-col border-t border-line-soft bg-bg lg:w-[380px] lg:border-t-0 lg:border-l">
      <div role="tablist" aria-label="Panels" className="flex shrink-0 gap-1 border-b border-line-soft px-3 pt-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`-mb-px border-b-2 px-3 pb-2 pt-1 text-[13px] transition-colors ${tab === t.id ? "border-accent font-medium text-fg" : "border-transparent text-muted hover:text-fg"}`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto" role="tabpanel">
        {tab === "command" && <SidePanel replay={replay} frame={frame} run={run} mapName={mapName} bus={bus} followed={followed} />}
        {tab === "incident" && <IncidentPanel replay={replay} map={map} mapName={mapName} run={run} frame={frame} />}
        {tab === "layers" && <LayersPanel options={options} setOptions={setOptions} />}
      </div>
    </aside>
  );
}

/** Key–value rows, like an incident summary sheet. */
function Facts({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-[12.5px]">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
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
    <div className="flex flex-col gap-6 p-5">
      <section>
        <h2 className="section-title">Incident overview</h2>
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
        <h2 className="section-title">Weather &amp; fire behaviour</h2>
        <span className="text-[11px] text-faint">at {clock(replay.hourAt(frame))}, as the simulator used them</span>
        <Facts
          rows={[
            ["Wind", `${f.wind.speed.toFixed(1)} m/s · ${(f.wind.speed * 3.6).toFixed(0)} km/h`],
            ["From", `${compass(f.wind.dir)} (${Math.round(f.wind.dir)}°)`],
            ["Fuel moisture", scenario.moisture ? humanize(scenario.moisture) : "—"],
            ["Burning cells", burning.toLocaleString()],
            ["Rate of spread", `${spread.y[frame].toFixed(1)} ha/h`],
            ["Light", replay.hourAt(frame) >= 6 && replay.hourAt(frame) < 18 ? "Day · aircraft fly" : "Night · aircraft grounded"],
          ]}
        />
      </section>
      <AboutCard replay={replay} run={run} mapName={mapName} />
    </div>
  );
}

const LAYERS: { key: keyof SceneOptions; label: string; hint: string }[] = [
  { key: "showVegetation", label: "Trees & houses", hint: "true-size forest, maquis and villages" },
  { key: "showLabels", label: "Labels", hint: "units, places, perimeters, peaks" },
  { key: "showHistory", label: "Fire history", hint: "hourly perimeters, spread path, ignitions" },
  { key: "showPeaks", label: "Peaks", hint: "highest summits with elevation" },
  { key: "showWind", label: "Wind", hint: "streamlines of the recorded wind" },
  { key: "showSectors", label: "Sector grid", hint: "the commander's 8 × 8 sectors and orders" },
  { key: "bloom", label: "Fire glow", hint: "bloom on flames and lights (High quality)" },
];

function LayersPanel({ options, setOptions }: { options: SceneOptions; setOptions: React.Dispatch<React.SetStateAction<SceneOptions>> }) {
  return (
    <div className="flex flex-col gap-6 p-5">
      <section>
        <h2 className="section-title">View</h2>
        <div className="mt-3 flex rounded-lg border border-line-soft bg-panel p-0.5" role="radiogroup" aria-label="Map or 3D">
          {([false, true] as const).map((flat) => (
            <button
              key={String(flat)}
              role="radio"
              aria-checked={options.map2d === flat}
              className={`flex-1 rounded-md px-2 py-1.5 text-[12.5px] ${options.map2d === flat ? "bg-surface text-fg shadow-sm" : "text-muted hover:text-fg"}`}
              onClick={() => setOptions((o) => ({ ...o, map2d: flat }))}
            >
              {flat ? "2D topographic map" : "3D terrain"}
            </button>
          ))}
        </div>
      </section>
      <section>
        <h2 className="section-title">Layers</h2>
        <div className="mt-3 overflow-hidden rounded-xl border border-line-soft bg-surface">
          {LAYERS.map((l) => {
            const on = Boolean(options[l.key]);
            return (
              <button
                key={l.key}
                role="switch"
                aria-checked={on}
                onClick={() => setOptions((o) => ({ ...o, [l.key]: !o[l.key] }))}
                className="flex w-full items-center gap-3 border-b border-line-soft px-3 py-2 text-left last:border-b-0 hover:bg-panel"
              >
                <span className={`flex h-4 w-4 shrink-0 items-center justify-center rounded border ${on ? "border-fg bg-fg text-bg" : "border-line"}`}>
                  {on && <span className="text-[10px] leading-none">✓</span>}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-[13px] text-fg">{l.label}</span>
                  <span className="block truncate text-[11px] text-muted">{l.hint}</span>
                </span>
              </button>
            );
          })}
        </div>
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
    <div className="flex min-w-0 flex-col rounded-xl border border-line-soft bg-surface">
      <div className="flex items-baseline gap-2 px-3 pt-2">
        <h3 className="whitespace-nowrap text-[12px] font-medium text-fg">{title}</h3>
        {aside && <span className="min-w-0 flex-1 truncate text-right text-[10.5px] text-faint">{aside}</span>}
      </div>
      <div className="min-h-0 flex-1 p-1.5">{children}</div>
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
    <div className="shrink-0 border-t border-line-soft bg-bg">
      <TransportBar replay={replay} playhead={playhead} frame={frame} playing={playing} onChange={onChange} right={toggle} />
      {open && (
        <div className="grid grid-cols-1 gap-3 px-4 pb-3 sm:grid-cols-2 xl:grid-cols-4 sm:px-5">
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
                  <button key={k} className={`rounded px-1.5 ${log === k ? "bg-fg text-bg" : "hover:text-fg"}`} onClick={() => setLog(k)}>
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
