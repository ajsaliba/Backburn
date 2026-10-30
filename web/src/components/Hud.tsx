// 2D interface around the 3D scene: transport bar (timeline), incident card (clock, wind), side panel
// (situation numbers, damage chart, resource roster) and the map legend.
// Reads the replay at the throttled frame index passed down from App (≈10 updates/s); the timeline
// thumb itself moves every animation frame (it reads the playhead ref directly, no React render).

import { ENDING, humanize, modeLabel, policyLabel, reasonLabel, statusLabel, unitShortName } from "../lib/labels";
import { decisionAt, type Decision } from "../lib/decisions";
import { useEffect, useMemo, useRef, useState } from "react";
import uPlot from "uplot";
import { CELL_SIZE_M, DECISION_EVERY_MIN, type UnitTypeName } from "../contract";
import type { EpisodeEvent } from "../lib/episode";
import type { CameraBus } from "../lib/camera";
import { UNIT_COLORS } from "../lib/colors";
import type { RunEntry } from "../lib/data";
import type { Replay } from "../lib/replay";
import type { Playhead } from "./Director";
import { IconDrone, IconHeli, IconMoon, IconPause, IconPlay, IconRestart, IconStepBack, IconStepForward, IconSun, IconTarget, IconTruck } from "./icons";

const SPEEDS = [1, 2, 5, 10, 20, 40];
const isNight = (hour: number) => hour >= 18 || hour < 6;

export function clock(hour: number): string {
  const h = Math.floor(hour);
  const m = Math.floor((hour - h) * 60);
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

const elapsed = (t: number) => `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
const COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const cardinal = (deg: number) => COMPASS[Math.round((((deg % 360) + 360) % 360) / 45) % 8];

// ---------------------------------------------------------------- transport bar

interface TransportProps {
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  frame: number;
  playing: boolean;
  onChange: () => void; // ask App to re-read the playhead (play/pause/speed changed)
}

export function TransportBar({ replay, playhead, frame, playing, onChange }: TransportProps) {
  const p = playhead.current;
  const last = replay.length - 1;
  const hour = replay.hourAt(frame);
  const step = (d: number) => {
    p.position = Math.max(0, Math.min(last, Math.floor(p.position) + d));
    p.playing = false;
    onChange();
  };
  return (
    <div className="flex items-center gap-4 border-t border-line bg-surface px-4 py-2.5">
      <div className="flex items-center gap-1">
        <button className="icon-btn" onClick={() => step(-p.position)} data-tip="Restart" data-tip-pos="top" aria-label="Restart">
          <IconRestart />
        </button>
        <button className="icon-btn" onClick={() => step(-1)} data-tip="Back 1 min  ( , )" data-tip-pos="top" aria-label="Back one minute">
          <IconStepBack />
        </button>
        <button
          className="mx-1 inline-flex h-10 w-10 items-center justify-center rounded-full bg-ember text-black shadow-[0_0_0_4px_rgba(255,106,26,0.15)] transition hover:brightness-110"
          onClick={() => {
            if (p.position >= last) p.position = 0;
            p.playing = !p.playing;
            onChange();
          }}
          aria-label={playing ? "Pause" : "Play"}
        >
          {playing ? <IconPause size={18} /> : <IconPlay size={18} />}
        </button>
        <button className="icon-btn" onClick={() => step(1)} data-tip="Forward 1 min  ( . )" data-tip-pos="top" aria-label="Forward one minute">
          <IconStepForward />
        </button>
      </div>

      <div className="w-30 shrink-0 leading-tight">
        <div className="font-mono text-[15px] font-medium tabular-nums text-ink">
          T+{elapsed(replay.frames[frame].t)}
          <span className="text-faint"> / {elapsed(replay.frames[last].t)}</span>
        </div>
        <div className="flex items-center gap-1 text-[11px] text-muted">
          {isNight(hour) ? <IconMoon size={12} /> : <IconSun size={12} />} {clock(hour)} local
        </div>
      </div>

      <Timeline replay={replay} playhead={playhead} onChange={onChange} />

      <div className="flex shrink-0 items-center gap-2">
        <span className="eyebrow hidden sm:inline">Speed</span>
        <div className="flex rounded-lg border border-line bg-white/2 p-0.5" role="radiogroup" aria-label="Playback speed">
          {SPEEDS.map((s) => (
            <button
              key={s}
              role="radio"
              aria-checked={p.speed === s}
              className={`rounded-md px-2 py-1 font-mono text-[11.5px] tabular-nums transition-colors ${p.speed === s ? "bg-white/10 text-ink" : "text-muted hover:text-ink"}`}
              onClick={() => {
                p.speed = s;
                onChange();
              }}
            >
              {s}×
            </button>
          ))}
        </div>
        <span className="hidden text-[11px] text-faint xl:inline">sim-min / s</span>
      </div>
    </div>
  );
}

/** Scrubbable timeline: night shading, water drops (blue) and crews caught (red) as ticks. */
function Timeline({ replay, playhead, onChange }: { replay: Replay; playhead: React.MutableRefObject<Playhead>; onChange: () => void }) {
  const rail = useRef<HTMLDivElement>(null);
  const fill = useRef<HTMLDivElement>(null);
  const thumb = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<{ x: number; frame: number } | null>(null);
  const last = replay.length - 1;

  const marks = useMemo(() => {
    const nights: [number, number][] = [];
    let start = -1;
    replay.frames.forEach((_, i) => {
      const night = isNight(replay.hourAt(i));
      if (night && start < 0) start = i;
      if ((!night || i === last) && start >= 0) {
        nights.push([start / last, (i - start) / last]);
        start = -1;
      }
    });
    const ticks: { at: number; kind: "drop" | "caught" }[] = [];
    replay.frames.forEach((f, i) => {
      const ev = f.events as EpisodeEvent[];
      if (ev.some((e) => e.type === "caught")) ticks.push({ at: i / last, kind: "caught" });
      else if (ev.some((e) => e.type === "drop")) ticks.push({ at: i / last, kind: "drop" });
    });
    return { nights, ticks };
  }, [replay, last]);

  // Move the fill and thumb every animation frame, straight from the playhead.
  useEffect(() => {
    let id = 0;
    const loop = () => {
      const pct = `${(playhead.current.position / last) * 100}%`;
      if (fill.current) fill.current.style.width = pct;
      if (thumb.current) thumb.current.style.left = pct;
      id = requestAnimationFrame(loop);
    };
    loop();
    return () => cancelAnimationFrame(id);
  }, [playhead, last]);

  const at = (clientX: number) => {
    const r = rail.current!.getBoundingClientRect();
    return { x: clientX - r.left, f: Math.min(1, Math.max(0, (clientX - r.left) / r.width)) };
  };
  const seek = (clientX: number) => {
    playhead.current.position = at(clientX).f * last;
    onChange();
  };

  return (
    <div
      ref={rail}
      className="group relative flex h-9 min-w-0 flex-1 cursor-pointer touch-none items-center"
      role="slider"
      aria-label="Timeline"
      aria-valuemin={0}
      aria-valuemax={last}
      aria-valuenow={Math.round(playhead.current.position)}
      tabIndex={0}
      onPointerDown={(e) => {
        e.currentTarget.setPointerCapture(e.pointerId);
        seek(e.clientX);
      }}
      onPointerMove={(e) => {
        const { x, f } = at(e.clientX);
        setHover({ x, frame: Math.round(f * last) });
        if (e.buttons & 1) seek(e.clientX);
      }}
      onPointerLeave={() => setHover(null)}
    >
      <div className="absolute inset-x-0 h-1.5 overflow-hidden rounded-full bg-white/8">
        {marks.nights.map(([a, w], i) => (
          <div key={i} className="absolute inset-y-0 bg-indigo-400/25" style={{ left: `${a * 100}%`, width: `${w * 100}%` }} />
        ))}
        <div ref={fill} className="absolute inset-y-0 left-0 bg-linear-to-r from-ember/70 to-ember" />
      </div>
      {marks.ticks.map((t, i) => (
        <div
          key={i}
          className={`pointer-events-none absolute top-1 h-1.5 w-px ${t.kind === "caught" ? "bg-red-500" : "bg-sky-400/70"}`}
          style={{ left: `${t.at * 100}%` }}
        />
      ))}
      <div
        ref={thumb}
        className="pointer-events-none absolute h-3.5 w-3.5 -translate-x-1/2 rounded-full border-2 border-ember bg-white shadow-sm transition-transform group-hover:scale-110"
      />
      {hover && (
        <div className="pointer-events-none absolute -top-8 -translate-x-1/2 rounded-md bg-[#1b2027] px-2 py-0.5 font-mono text-[11px] text-ink shadow-float" style={{ left: hover.x }}>
          T+{elapsed(replay.frames[hover.frame].t)} · {clock(replay.hourAt(hover.frame))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- incident card (over the 3D view)

export function IncidentCard({ replay, frame, bus }: { replay: Replay; frame: number; bus?: CameraBus }) {
  const f = replay.frames[frame];
  const hour = replay.hourAt(frame);
  const night = isNight(hour);
  const scenario = (replay.config.scenario ?? {}) as { moisture?: string };
  return (
    <div className="glass flex items-center gap-4 px-4 py-3">
      <div>
        <div className="eyebrow flex items-center gap-1.5">
          {night ? <IconMoon size={12} /> : <IconSun size={12} />} {night ? "Night · aircraft grounded" : "Day"}
        </div>
        <div className="font-mono text-[26px] font-medium leading-none tabular-nums text-ink">{clock(hour)}</div>
        <div className="mt-1 text-[11px] text-muted">
          T+{elapsed(f.t)} since ignition{scenario.moisture ? ` · fuels ${humanize(scenario.moisture).toLowerCase()}` : ""}
        </div>
      </div>
      <div className="h-12 w-px bg-white/10" />
      <WindCompass speed={f.wind.speed} dir={f.wind.dir} bus={bus} />
    </div>
  );
}

function WindCompass({ speed, dir, bus }: { speed: number; dir: number; bus?: CameraBus }) {
  // `dir` is the meteorological FROM direction; the arrow points where the wind blows TO. The whole dial (with its N)
  // turns with the camera (CameraRig writes the transform), so the arrow matches what you see in the 3D scene.
  return (
    <div className="flex items-center gap-2.5">
      <svg ref={(el) => bus && (bus.windDial = el as unknown as HTMLElement | null)} width="46" height="46" viewBox="-23 -23 46 46" aria-label={`Wind from ${Math.round(dir)} degrees`}>
        <circle r="20" fill="rgba(255,255,255,0.03)" stroke="rgba(255,255,255,0.18)" />
        {[0, 90, 180, 270].map((a) => (
          <line key={a} y1="-20" y2="-16.5" stroke="rgba(255,255,255,0.35)" transform={`rotate(${a})`} />
        ))}
        <text y="-9" textAnchor="middle" fontSize="7" fontWeight="600" fill="rgba(255,255,255,0.55)">
          N
        </text>
        <g transform={`rotate(${dir + 180})`}>
          <line y1="11" y2="-10" stroke="#7fd3ff" strokeWidth="2.2" strokeLinecap="round" />
          <polygon points="0,-15 -4.5,-8 4.5,-8" fill="#7fd3ff" />
        </g>
      </svg>
      <div className="leading-tight">
        <div className="eyebrow">Wind</div>
        <div className="font-mono text-[15px] tabular-nums text-ink">
          {Math.round(speed * 3.6)} <span className="text-[11px] text-muted">km/h</span>
          <span className="ml-1.5 text-[11px] text-muted">{speed.toFixed(1)} m/s</span>
        </div>
        <div className="text-[11px] text-muted">
          from {cardinal(dir)} ({Math.round(dir)}°)
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- side panel

function Kpi({ label, value, unit, trend, tone }: { label: string; value: string; unit: string; trend?: string; tone?: "bad" | "info" }) {
  return (
    <div className="rounded-lg border border-line bg-raised px-3 py-2.5">
      <div className="eyebrow">{label}</div>
      <div className="mt-0.5 font-mono text-[20px] font-medium leading-tight tabular-nums text-ink">
        {value} <span className="text-[11px] font-normal text-muted">{unit}</span>
      </div>
      {trend && <div className={`mt-0.5 text-[11px] tabular-nums ${tone === "bad" ? "text-orange-300/90" : "text-sky-300/80"}`}>{trend}</div>}
    </div>
  );
}

function Chart({ replay, frame }: { replay: Replay; frame: number }) {
  const host = useRef<HTMLDivElement>(null);
  const plot = useRef<uPlot | null>(null);
  const cursorT = useRef(0);

  useEffect(() => {
    if (!host.current) return;
    const t = replay.frames.map((f) => f.t / 60);
    const burned = replay.frames.map((f) => f.metrics.burned_ha);
    const value = replay.frames.map((f) => f.metrics.value_lost);
    const marker: uPlot.Plugin = {
      hooks: {
        draw: (u) => {
          const x = u.valToPos(cursorT.current, "x", true);
          const ctx = u.ctx;
          ctx.save();
          ctx.strokeStyle = "rgba(255,255,255,0.55)";
          ctx.setLineDash([3, 3]);
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(x, u.bbox.top);
          ctx.lineTo(x, u.bbox.top + u.bbox.height);
          ctx.stroke();
          ctx.restore();
        },
      },
    };
    const grid = { stroke: "rgba(255,255,255,0.05)", width: 1 };
    const ticks = { stroke: "rgba(255,255,255,0.1)", width: 1, size: 4 };
    const font = "10px Inter, system-ui, sans-serif";
    plot.current = new uPlot(
      {
        width: host.current.clientWidth,
        height: 150,
        plugins: [marker],
        cursor: { show: false },
        legend: { show: false },
        scales: { x: { time: false } },
        axes: [
          { stroke: "#5c6470", grid, ticks, font, values: (_, v) => v.map((h) => `${h}h`) },
          { stroke: "#ff9b54", scale: "ha", grid, ticks, font, size: 38 },
          { stroke: "#c08cff", scale: "value", side: 1, grid: { show: false }, ticks, font, size: 44, values: (_, v) => v.map((x) => (x >= 1000 ? `${Math.round(x / 1000)}k` : `${x}`)) },
        ],
        series: [
          {},
          { label: "burned ha", stroke: "#ff9b54", width: 2, scale: "ha", fill: "rgba(255,155,84,0.08)" },
          { label: "value lost", stroke: "#c08cff", width: 1.6, scale: "value" },
        ],
      },
      [t, burned, value],
      host.current,
    );
    const ro = new ResizeObserver(() => host.current && plot.current?.setSize({ width: host.current.clientWidth, height: 150 }));
    ro.observe(host.current);
    return () => {
      ro.disconnect();
      plot.current?.destroy();
    };
  }, [replay]);

  useEffect(() => {
    cursorT.current = replay.frames[frame].t / 60;
    plot.current?.redraw(false);
  }, [frame, replay]);

  return <div ref={host} className="w-full" />;
}

const STATUS_STYLE: Record<string, string> = {
  traveling: "bg-sky-400/15 text-sky-300",
  working: "bg-ember/15 text-orange-300",
  refilling: "bg-cyan-400/15 text-cyan-300",
  idle: "bg-white/6 text-muted",
  waiting: "bg-white/6 text-muted",
  grounded: "bg-slate-500/20 text-slate-300",
  refueling: "bg-amber-400/15 text-amber-300",
  retreating: "bg-violet-400/15 text-violet-300",
  caught: "bg-red-500/25 text-red-300",
};
const TYPE_ICON: Record<UnitTypeName, (p: { size?: number }) => JSX.Element> = { heli: IconHeli, crew: IconTruck, drone: IconDrone };
const TYPE_NAME: Record<UnitTypeName, string> = { heli: "Helicopter", crew: "Engine crew", drone: "Drone" };

interface SidePanelProps {
  replay: Replay;
  frame: number;
  run: RunEntry;
  mapName: string;
  bus: CameraBus;
  followed: string | null;
}

export function SidePanel({ replay, frame, run, mapName, bus, followed }: SidePanelProps) {
  const f = replay.frames[frame];
  const m = f.metrics;
  const before = replay.frames[Math.max(0, frame - 10)].metrics;
  // Tank / bucket capacity per unit = the most water it ever carried in this episode.
  const capacity = useMemo(() => replay.frames[0].units.map((_, i) => Math.max(1, ...replay.frames.map((fr) => fr.units[i].water))), [replay]);
  const burning = replay.burningAt[frame];
  const spread = m.burned_ha - before.burned_ha;
  const ended = f.t >= replay.ending.t;
  const decision = decisionAt(replay, frame);

  return (
    <div className="flex flex-col gap-5 p-4">
      <section>
        <div className="flex items-baseline justify-between">
          <h2 className="eyebrow">Situation</h2>
          <span className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium ${burning ? "bg-ember/15 text-orange-300" : "bg-emerald-400/15 text-emerald-300"}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${burning ? "animate-pulse bg-ember" : "bg-emerald-400"}`} />
            {burning ? `Active · ${burning} burning cell${burning === 1 ? "" : "s"}` : "No active fire"}
          </span>
        </div>
        <div className="mt-2.5 grid grid-cols-2 gap-2">
          <Kpi label="Burned" value={m.burned_ha.toFixed(1)} unit="ha" trend={spread > 0.05 ? `+${spread.toFixed(1)} ha / 10 min` : "stable"} tone="bad" />
          <Kpi label="Value lost" value={Math.round(m.value_lost).toLocaleString()} unit="pts" trend={`+${Math.round(m.value_lost - before.value_lost).toLocaleString()} / 10 min`} tone="bad" />
          <Kpi label="Water used" value={((m.water_used_L ?? 0) / 1000).toFixed(1)} unit="m³" trend={`${Math.round((m.water_used_L ?? 0) - (before.water_used_L ?? 0)).toLocaleString()} L / 10 min`} tone="info" />
          <Kpi label="Flight time" value={Math.round(m.flight_min ?? 0).toString()} unit="min" tone="info" />
        </div>
      </section>

      <section>
        <div className="flex items-baseline justify-between">
          <h2 className="eyebrow">Damage over time</h2>
          <div className="flex gap-3 text-[11px] text-muted">
            <span className="flex items-center gap-1">
              <span className="h-0.5 w-3 rounded-sm bg-[#ff9b54]" /> burned ha
            </span>
            <span className="flex items-center gap-1">
              <span className="h-0.5 w-3 rounded-sm bg-[#c08cff]" /> value lost
            </span>
          </div>
        </div>
        <div className="mt-2 rounded-lg border border-line bg-raised p-2">
          <Chart replay={replay} frame={frame} />
        </div>
      </section>

      {ended && <EndingCard replay={replay} />}

      <section>
        <div className="flex items-baseline justify-between">
          <h2 className="eyebrow">Resources</h2>
          <span className="text-[11px] text-faint">click to follow</span>
        </div>
        <div className="mt-2 flex flex-col gap-1.5">
          {f.units.map((u, i) => {
            const Icon = TYPE_ICON[u.type];
            const active = followed === u.id;
            const fill = Math.min(1, u.water / capacity[i]);
            return (
              <button
                key={u.id}
                onClick={() => {
                  const target = bus.units.get(u.id) ?? null;
                  bus.follow = active ? null : target;
                  bus.goal = null;
                }}
                className={`group flex items-center gap-3 rounded-lg border px-3 py-2 text-left transition-colors ${active ? "border-ember/50 bg-ember/[0.07]" : "border-line bg-raised hover:border-white/15 hover:bg-white/4"}`}
              >
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md" style={{ background: `${UNIT_COLORS[u.type]}1f`, color: UNIT_COLORS[u.type] }}>
                  <Icon size={17} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center justify-between gap-2">
                    <span className="truncate text-[13px] font-medium text-ink">
                      {TYPE_NAME[u.type]} {u.id.split("_")[1]}
                    </span>
                    <span className={`rounded-sm px-1.5 py-px text-[10.5px] font-medium ${STATUS_STYLE[u.status] ?? STATUS_STYLE.idle}`}>{statusLabel(u.status)}</span>
                  </span>
                  <span className="mt-0.5 flex items-center justify-between gap-2 text-[11px] text-muted">
                    <span className="truncate font-mono">
                      {modeLabel(u.order[1])} · sector {u.order[0]}
                      {u.reason ? ` · ${reasonLabel(u.reason)}` : ""}
                    </span>
                    <span className="shrink-0 font-mono tabular-nums">
                      {u.fuel != null && `${Math.round(u.fuel)} min${u.type === "drone" ? " battery" : " fuel"}`}
                      {u.fuel != null && u.type !== "drone" && " · "}
                      {u.type !== "drone" && `${Math.round(u.water)} L`}
                    </span>
                  </span>
                  {u.type !== "drone" && (
                    <span className="mt-1 block h-1 overflow-hidden rounded-full bg-white/[0.07]">
                      <span className="block h-full rounded-full bg-sky-400/80 transition-[width] duration-300" style={{ width: `${fill * 100}%` }} />
                    </span>
                  )}
                </span>
                {active && <IconTarget size={14} className="shrink-0 text-ember" />}
              </button>
            );
          })}
        </div>
      </section>

      {decision && <DecisionLog decision={decision} />}

      <section className="rounded-lg border border-line bg-raised/60 p-3 text-[11.5px] leading-relaxed text-muted">
        <div className="mb-1 font-medium text-ink">{mapName}</div>
        <span className="text-ink">{policyLabel(run.policy)}</span> policy · seed <span className="font-mono text-ink">{run.seed}</span>. Physics runs on 30 m cells
        inside the {((Math.sqrt(replay.state.length) * CELL_SIZE_M) / 1000).toFixed(2)} km window; the land around it is generated for context only. Everything is drawn at true size; beyond ~1 km units also get a round
        map icon (H helicopter, E engine) so they stay visible.
        <div className="mt-1.5 font-mono text-[10.5px] text-faint">
          {[
            replay.header.tileId && `tile ${replay.header.tileId}`,
            replay.header.windowOriginRc && `window r${replay.header.windowOriginRc[0]} c${replay.header.windowOriginRc[1]}`,
            replay.header.configHash && `config ${replay.header.configHash}`,
            replay.header.simVersion && `sim ${replay.header.simVersion}`,
          ]
            .filter(Boolean)
            .join(" · ")}
        </div>
      </section>
    </div>
  );
}

/** "T+2:05" from sim-minutes. */
const clockT = (t: number) => `T+${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;

/** How the episode ended (format v2 `ending`; before 4g read from the frames, and it says so). */
function EndingCard({ replay }: { replay: Replay }) {
  const e = replay.ending;
  const words = ENDING[e.reason] ?? { title: humanize(e.reason), line: "" };
  const tone =
    e.reason === "fire_out" ? "border-emerald-400/40 bg-emerald-400/[0.07]" : e.reason === "escaped" ? "border-red-500/45 bg-red-500/[0.08]" : "border-amber-400/40 bg-amber-400/[0.07]";
  const cells = e.escape_cells?.length ?? 0;
  return (
    <section className={`rounded-lg border p-3 text-[12px] ${tone}`} role="status">
      <div className="flex items-baseline justify-between">
        <h2 className="text-[13px] font-semibold text-ink">{words.title}</h2>
        <span className="font-mono text-[11px] text-muted">{clockT(e.t)}</span>
      </div>
      <p className="mt-1 text-muted">{words.line}</p>
      <p className="mt-1 font-mono text-[11px] text-muted">
        {e.burned_ha != null && `${e.burned_ha.toFixed(1)} ha burned`}
        {cells > 0 && ` · ${cells} border cell${cells === 1 ? "" : "s"} burning`}
        {e.crews_caught ? ` · ${e.crews_caught} crew${e.crews_caught === 1 ? "" : "s"} caught` : ""}
      </p>
      {!e.recorded && <p className="mt-1 text-[10.5px] text-faint">Read from the frames: this file has no recorded ending (before Phase 4g).</p>}
    </section>
  );
}

/** The commander's latest decision: every unit's order, new or kept, and (format v2) ETA and reason. */
function DecisionLog({ decision }: { decision: Decision }) {
  const changed = decision.units.filter((u) => u.new_order).length;
  return (
    <section>
      <div className="flex items-baseline justify-between">
        <h2 className="eyebrow">Decision {decision.k}</h2>
        <span className="text-[11px] text-faint">
          {clockT(decision.t)} · {changed} new order{changed === 1 ? "" : "s"}
        </span>
      </div>
      <div className="mt-2 overflow-hidden rounded-lg border border-line">
        <table className="w-full text-left text-[11px]">
          <thead className="bg-raised text-faint">
            <tr>
              <th className="px-2 py-1 font-medium">Unit</th>
              <th className="px-2 py-1 font-medium">Order</th>
              {decision.recorded && <th className="px-2 py-1 font-medium">ETA</th>}
              {decision.recorded && <th className="px-2 py-1 font-medium">Why</th>}
            </tr>
          </thead>
          <tbody className="font-mono">
            {decision.units.map((u) => (
              <tr key={u.id} className={`border-t border-line ${u.new_order ? "text-ink" : "text-muted"}`}>
                <td className="px-2 py-1 font-sans">{unitShortName(u.id)}</td>
                <td className="px-2 py-1">
                  {u.masked ? "—" : `${modeLabel(u.order[1])} S${u.order[0]}`}
                  {u.new_order && <span className="ml-1 rounded-sm bg-ember/20 px-1 text-[9.5px] font-semibold text-orange-300">NEW</span>}
                </td>
                {decision.recorded && <td className="px-2 py-1 tabular-nums">{u.eta_min != null ? `${u.eta_min.toFixed(1)} min` : "—"}</td>}
                {decision.recorded && <td className="px-2 py-1 font-sans">{u.reason ? reasonLabel(u.reason) : "—"}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!decision.recorded && (
        <p className="mt-1 text-[10.5px] text-faint">
          Orders as recorded at each decision minute (every {DECISION_EVERY_MIN} min). This file has no reason, target or ETA: they come
          with Phase 4g.
        </p>
      )}
    </section>
  );
}

// ---------------------------------------------------------------- legend

export function Legend({ unitTypes }: { unitTypes?: UnitTypeName[] }) {
  const [open, setOpen] = useState(() => window.innerHeight > 820); // collapsed on short screens
  const groups: [string, [string, string, string?][]][] = [
    ["Fire", [["#ff6010", "Flaming"], ["#7a2a08", "Smouldering"], ["#221e1c", "Burned"], ["#4682d2", "Wetted"], ["#805834", "Firebreak"]]],
    ["Land", [["#3a6034", "Forest"], ["#76803e", "Maquis"], ["#c4b870", "Grass"], ["#b0a096", "Village"]]],
    ["Logistics", [["#56b0ff", "Water point", "ring"], ["#2c6690", "Dip site"], ["#8f8e88", "Helibase"], ["#8a7b66", "Staging"]]],
  ];
  return (
    <div className="glass w-56 overflow-hidden">
      <button className="flex w-full items-center justify-between px-3 py-2" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <span className="eyebrow">Legend</span>
        <span className={`text-muted transition-transform ${open ? "" : "-rotate-90"}`}>▾</span>
      </button>
      {open && (
        <div className="flex flex-col gap-2 px-3 pb-3">
          {groups.map(([title, items]) => (
            <div key={title}>
              <div className="mb-1 text-[10px] font-medium text-faint">{title}</div>
              <div className="grid grid-cols-2 gap-x-2 gap-y-1">
                {items.map(([c, l, kind]) => (
                  <span key={l} className="flex items-center gap-1.5 text-[11px] text-muted">
                    <span className={`inline-block h-2.5 w-2.5 shrink-0 ${kind === "ring" ? "rounded-full border-2" : "rounded-xs"}`} style={kind === "ring" ? { borderColor: c } : { background: c }} />
                    {l}
                  </span>
                ))}
              </div>
            </div>
          ))}
          <div>
            <div className="mb-1 text-[10px] font-medium text-faint">Units</div>
            <div className="flex gap-3 text-[11px] text-muted">
              {(unitTypes ?? (Object.keys(UNIT_COLORS) as UnitTypeName[])).map((t) => (
                <span key={t} className="flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-full" style={{ background: UNIT_COLORS[t] }} />
                  {{ heli: "Heli", crew: "Engine", drone: "Drone" }[t]}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
