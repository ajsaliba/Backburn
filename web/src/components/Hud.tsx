// 2D interface around the 3D scene: transport bar (timeline), incident card (clock, wind), side panel
// (situation numbers, damage chart, resource roster) and the map legend.
// Reads the replay at the throttled frame index passed down from App (≈10 updates/s); the timeline
// thumb itself moves every animation frame (it reads the playhead ref directly, no React render).

import { carriesWater, ENDING, humanize, modeLabel, policyLabel, reasonLabel, statusLabel, unitFullName, unitShortName } from "../lib/labels";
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
import { IconCrew, IconDrone, IconHeli, IconMoon, IconPause, IconPlay, IconRestart, IconStepBack, IconStepForward, IconSun, IconTarget, IconTruck } from "./icons";

const SPEEDS = [0.25, 0.5, 1, 2, 5, 10, 20, 40]; // sim-minutes per real second (0.25× / 0.5× slow motion: Phase 5)
const speedLabel = (s: number) => (s === 0.25 ? "¼" : s === 0.5 ? "½" : String(s));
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

export function TransportBar({ replay, playhead, frame, playing, onChange, right }: TransportProps & { right?: React.ReactNode }) {
  const p = playhead.current;
  const last = replay.length - 1;
  const hour = replay.hourAt(frame);
  const step = (d: number) => {
    p.position = Math.max(0, Math.min(last, Math.floor(p.position) + d));
    p.playing = false;
    onChange();
  };
  return (
    <div className="surface flex h-dock shrink-0 items-center gap-x-3 rounded-none border-x-0 border-b-0 px-4" data-hud>
      <div className="flex items-center">
        <button className="icon-btn" onClick={() => step(-p.position)} data-tip="Restart" data-tip-pos="top" aria-label="Restart">
          <IconRestart />
        </button>
        <button className="icon-btn" onClick={() => step(-1)} data-tip="Back 1 min  ( , )" data-tip-pos="top" aria-label="Back one minute">
          <IconStepBack />
        </button>
        <button
          className="mx-1 inline-flex h-9 w-9 items-center justify-center bg-accent text-on-accent transition duration-150 hover:brightness-110 active:scale-[0.97] focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-accent/60"
          onClick={() => {
            if (p.position >= last) p.position = 0;
            p.playing = !p.playing;
            onChange();
          }}
          aria-label={playing ? "Pause" : "Play"}
        >
          {playing ? <IconPause size={16} /> : <IconPlay size={16} />}
        </button>
        <button className="icon-btn" onClick={() => step(1)} data-tip="Forward 1 min  ( . )" data-tip-pos="top" aria-label="Forward one minute">
          <IconStepForward />
        </button>
      </div>

      <div className="shrink-0 whitespace-nowrap leading-tight">
        <div className="text-head font-medium tracking-[-0.02em] tabular-nums text-fg">
          T+{elapsed(replay.frames[frame].t)}
          <span className="text-body tracking-normal text-faint"> / {elapsed(replay.frames[last].t)}</span>
        </div>
        <div className="flex items-center gap-1 text-micro text-muted">
          {isNight(hour) ? <IconMoon size={11} /> : <IconSun size={11} />} {clock(hour)} local
        </div>
      </div>

      <Timeline replay={replay} playhead={playhead} onChange={onChange} />

      <div className="flex shrink-0 items-center gap-1">
        <span className="hidden text-label text-muted min-[1400px]:inline">Speed</span>
        <div className="flex" role="radiogroup" aria-label="Playback speed">
          {SPEEDS.map((s) => (
            <button
              key={s}
              role="radio"
              aria-checked={p.speed === s}
              className="seg px-1.5 font-mono tabular-nums"
              onClick={() => {
                p.speed = s;
                onChange();
              }}
            >
              {speedLabel(s)}×
            </button>
          ))}
        </div>
        <span className="hidden whitespace-nowrap font-mono text-label text-muted min-[1100px]:inline" aria-label="Playback speed in words">1 s = {p.speed} sim-min</span>
      </div>
      {right}
    </div>
  );
}

type MarkKind = "danger" | "spot" | "putout" | "drop" | "line" | "spray";
const MARK_ORDER: MarkKind[] = ["danger", "spot", "putout", "drop"]; // lines and sprays are steady work, not moments: no marks
const MARK_TYPES: Record<MarkKind, string[]> = { danger: ["caught", "escape"], spot: ["spot"], putout: ["extinguish"], drop: ["drop"], line: ["firebreak"], spray: ["spray"] };
const MARK_STYLE: Record<MarkKind, string> = {
  danger: "top-0.5 h-3 bg-danger",
  spot: "top-1 h-2.5 bg-warning",
  putout: "top-1.5 h-2 bg-success",
  drop: "top-1.5 h-1.5 bg-info",
  line: "top-1.5 h-1.5 bg-olive",
  spray: "top-2 h-1 bg-info/50",
};
const MARK_WORDS: Record<string, [string, string]> = { caught: ["crew caught", "crews caught"], escape: ["fire escaped", "fire escaped"], spot: ["spot fire", "spot fires"], extinguish: ["cell put out", "cells put out"], drop: ["drop", "drops"], firebreak: ["line cell", "line cells"], spray: ["spray", "sprays"] };

/** What happened within ±2 minutes of a frame, in words (" · 2 drops · 1 cell put out"), for the timeline hover. */
function eventsNear(replay: Replay, frame: number): string {
  const n: Record<string, number> = {};
  for (let i = Math.max(0, frame - 2); i <= Math.min(replay.length - 1, frame + 2); i++) {
    for (const e of replay.frames[i].events as EpisodeEvent[]) if (MARK_WORDS[e.type]) n[e.type] = (n[e.type] ?? 0) + 1;
  }
  return Object.keys(MARK_WORDS).filter((k) => n[k]).map((k) => ` · ${n[k]} ${MARK_WORDS[k][n[k] > 1 ? 1 : 0]}`).join("");
}

/** Tick spacing in sim-minutes for a visible span: finer as the timeline zooms in (Phase 5). */
function tickStep(span: number): { minor: number; label: number } {
  if (span <= 20) return { minor: 1, label: 5 };
  if (span <= 60) return { minor: 5, label: 10 };
  if (span <= 150) return { minor: 10, label: 30 };
  return { minor: 30, label: 60 };
}

/** The smallest visible span in sim-minutes when zoomed in all the way. */
const MIN_SPAN = 10;

/** Scrubbable, zoomable timeline: night shading and the episode's events as typed marks (MARK_STYLE), a hover readout.
 * Phase 5: the mouse wheel zooms around the pointer (down to MIN_SPAN minutes); Shift + wheel, a sideways wheel or a
 * right / middle-button drag pans; a double click shows the whole episode again. Zoomed in, minute ticks and labels
 * appear (tickStep), so a single minute is easy to hit; the playhead keeps its fractional position (smooth scrubbing). */
function Timeline({ replay, playhead, onChange }: { replay: Replay; playhead: React.MutableRefObject<Playhead>; onChange: () => void }) {
  const rail = useRef<HTMLDivElement>(null);
  const fill = useRef<HTMLDivElement>(null);
  const thumb = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<{ x: number; frame: number } | null>(null);
  const last = replay.length - 1;
  const [view, setView] = useState<[number, number]>([0, last]); // visible frames [from, to]
  const viewRef = useRef(view);
  viewRef.current = view;
  const pan = useRef<{ x: number; a: number; b: number } | null>(null);
  useEffect(() => setView([0, last]), [last]);
  const [a, b] = view;
  const span = Math.max(b - a, 1e-6);
  const zoomed = a > 0 || b < last;

  const marks = useMemo(() => {
    const nights: [number, number][] = []; // [first frame, frames]
    let start = -1;
    replay.frames.forEach((_, i) => {
      const night = isNight(replay.hourAt(i));
      if (night && start < 0) start = i;
      if ((!night || i === last) && start >= 0) {
        nights.push([start, i - start]);
        start = -1;
      }
    });
    // One mark per minute, the most important thing that happened in it (V5, D196): crew caught or fire escaped (red),
    // spot fire (amber), fire put out by water (green), bucket drop (blue).
    const ticks: { at: number; kind: MarkKind }[] = [];
    replay.frames.forEach((f, i) => {
      const types = new Set((f.events as EpisodeEvent[]).map((e) => e.type as string));
      const kind = MARK_ORDER.find((k) => MARK_TYPES[k].some((t) => types.has(t)));
      if (kind) ticks.push({ at: i, kind });
    });
    return { nights, ticks };
  }, [replay, last]);

  // Move the fill and thumb every animation frame, straight from the playhead (inside the visible span).
  useEffect(() => {
    let id = 0;
    const loop = () => {
      const [va, vb] = viewRef.current;
      const f = (playhead.current.position - va) / Math.max(vb - va, 1e-6);
      const pct = `${Math.min(Math.max(f, 0), 1) * 100}%`;
      if (fill.current) fill.current.style.width = pct;
      if (thumb.current) {
        thumb.current.style.left = pct;
        thumb.current.style.opacity = f < 0 || f > 1 ? "0" : "1";
      }
      id = requestAnimationFrame(loop);
    };
    loop();
    return () => cancelAnimationFrame(id);
  }, [playhead]);

  const at = (clientX: number) => {
    const r = rail.current!.getBoundingClientRect();
    const f = Math.min(1, Math.max(0, (clientX - r.left) / r.width));
    return { x: clientX - r.left, f, frame: a + f * span };
  };
  const seek = (clientX: number) => {
    playhead.current.position = Math.min(last, Math.max(0, at(clientX).frame));
    onChange();
  };

  // Wheel: zoom about the pointer, or pan (Shift / sideways wheel). Non-passive so the page does not scroll.
  useEffect(() => {
    const el = rail.current;
    if (!el) return;
    const clampView = (na: number, nb: number): [number, number] => {
      const w = Math.min(Math.max(nb - na, Math.min(MIN_SPAN, last)), last);
      const lo = Math.min(Math.max(na, 0), last - w);
      return [lo, lo + w];
    };
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const [va, vb] = viewRef.current;
      const w = vb - va;
      const r = el.getBoundingClientRect();
      const f = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width));
      if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
        const d = ((e.shiftKey ? e.deltaY : e.deltaX) / r.width) * w;
        setView(clampView(va + d, vb + d));
        return;
      }
      const nw = w * Math.exp(e.deltaY * 0.0015);
      const pivot = va + f * w;
      setView(clampView(pivot - f * nw, pivot + (1 - f) * nw));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [last]);

  const dragPan = (clientX: number) => {
    const start = pan.current!;
    const r = rail.current!.getBoundingClientRect();
    const w = start.b - start.a;
    const d = -((clientX - start.x) / r.width) * w;
    const lo = Math.min(Math.max(start.a + d, 0), last - w);
    setView([lo, lo + w]);
  };

  const pos = (frame: number) => `${((frame - a) / span) * 100}%`;
  const inView = (frame: number) => frame >= a - 1 && frame <= b + 1;
  const step = tickStep(span);
  const minuteTicks: number[] = [];
  if (zoomed) for (let m = Math.ceil(a / step.minor) * step.minor; m <= b; m += step.minor) minuteTicks.push(m);

  return (
    <div
      ref={rail}
      className="group relative flex h-9 min-w-0 flex-1 cursor-pointer touch-none items-center overflow-hidden"
      role="slider"
      aria-label="Timeline (wheel: zoom, Shift + wheel or right-drag: pan, double click: whole episode)"
      aria-valuemin={0}
      aria-valuemax={last}
      aria-valuenow={Math.round(playhead.current.position)}
      tabIndex={0}
      onContextMenu={(e) => e.preventDefault()}
      onDoubleClick={() => setView([0, last])}
      onPointerDown={(e) => {
        e.currentTarget.setPointerCapture(e.pointerId);
        if (e.button === 1 || e.button === 2) {
          pan.current = { x: e.clientX, a, b };
          return;
        }
        seek(e.clientX);
      }}
      onPointerUp={() => (pan.current = null)}
      onPointerMove={(e) => {
        const p = at(e.clientX);
        setHover({ x: p.x, frame: Math.min(last, Math.max(0, Math.round(p.frame))) });
        if (pan.current) {
          dragPan(e.clientX);
          return;
        }
        if (e.buttons & 1) seek(e.clientX);
      }}
      onPointerLeave={() => setHover(null)}
    >
      <div className="absolute inset-x-0 h-0.5 overflow-hidden bg-line">
        {marks.nights.map(([n0, w], i) => (
          <div key={i} className="absolute inset-y-0 bg-info/20" style={{ left: pos(n0), width: `${(w / span) * 100}%` }} />
        ))}
        <div ref={fill} className="heat-fill absolute inset-y-0 left-0" />
      </div>
      {minuteTicks.map((m) => (
        <div key={`m${m}`} className="pointer-events-none absolute bottom-0" style={{ left: pos(m) }}>
          <div className={`w-px bg-line ${m % step.label === 0 ? "h-2" : "h-1"}`} />
          {m % step.label === 0 && (
            <span className="absolute -left-3 bottom-2 font-mono text-[9px] tabular-nums text-faint">{elapsed(replay.frames[m]?.t ?? m)}</span>
          )}
        </div>
      ))}
      {marks.ticks.filter((t) => inView(t.at)).map((t, i) => (
        <div key={i} className={`pointer-events-none absolute w-px ${MARK_STYLE[t.kind]}`} style={{ left: pos(t.at) }} />
      ))}
      <div
        ref={thumb}
        className="pointer-events-none absolute h-4 w-1 -translate-x-1/2 bg-accent transition-transform group-hover:scale-y-125"
      />
      {zoomed && (
        <span className="pointer-events-none absolute right-1 top-0 font-mono text-[9px] tabular-nums text-muted">
          T+{elapsed(replay.frames[Math.floor(a)].t)}–{elapsed(replay.frames[Math.ceil(b)].t)}
        </span>
      )}
      {hover && (
        <div className="pointer-events-none absolute -top-8 -translate-x-1/2 bg-fg px-2 py-0.5 font-mono text-[11px] text-bg" style={{ left: hover.x }}>
          T+{elapsed(replay.frames[hover.frame].t)} · {clock(replay.hourAt(hover.frame))}
          {eventsNear(replay, hover.frame)}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- incident card (over the 3D view)

/** The status strip, top left of the map (V5, D196): everything needed with every panel closed, map first: the clock
 * with the play state and speed, the wind (km/h first, arrow), burned area and value lost with their 10-minute trend,
 * and the units (how many of each type are out working). Flame length and the place name only on wide screens. */
export function IncidentCard({ replay, frame, bus, tile, playhead }: { replay: Replay; frame: number; bus?: CameraBus; tile?: string; playhead?: React.MutableRefObject<Playhead> }) {
  // V6 (forest redesign): the status strip is a row of cards, each one fact with a big tabular number; burned area and
  // value lost carry a trend chip (change over the last 10 sim-minutes) and a sparkline of the whole episode so far.
  const f = replay.frames[frame];
  const hour = replay.hourAt(frame);
  const night = isNight(hour);
  const scenario = (replay.config.scenario ?? {}) as { moisture?: string };
  const flame = f.metrics.flame_length_max_m; // recorded per frame since D172; older files have none
  const before = replay.frames[Math.max(0, frame - 10)].metrics;
  const spread = f.metrics.burned_ha - before.burned_ha;
  const lost = f.metrics.value_lost - before.value_lost;
  const p = playhead?.current;
  const series = useMemo(
    () => ({ burned: replay.frames.map((fr) => fr.metrics.burned_ha), lost: replay.frames.map((fr) => fr.metrics.value_lost) }),
    [replay],
  );
  return (
    <div className="flex max-w-full flex-wrap items-stretch gap-2" data-hud aria-label="Status">
      <div className="card flex h-[72px] items-center gap-3 px-4" data-hud>
        <span className="text-muted">{night ? <IconMoon size={16} /> : <IconSun size={16} />}</span>
        <span className="leading-tight">
          <span className="block text-kpi font-medium tracking-[-0.03em] tabular-nums text-fg">{clock(hour)}</span>
          <span className="mt-1 block text-micro text-muted">
            T+{elapsed(f.t)} · {p ? (p.playing ? <span className="text-accent-ink">▶ {p.speed}×</span> : "paused") : night ? "night" : "day"}
            {scenario.moisture ? ` · fuels ${humanize(scenario.moisture).toLowerCase()}` : ""}
          </span>
        </span>
      </div>
      <div className="card flex h-[72px] items-center px-3.5" data-hud>
        <WindCompass speed={f.wind.speed} dir={f.wind.dir} bus={bus} />
      </div>
      <KpiCard label="Burned" value={f.metrics.burned_ha.toFixed(1)} unit="ha" change={spread > 0.05 ? `+${spread.toFixed(1)} / 10 min` : "stable"} hot={spread > 0.05} series={series.burned} frame={frame} colour="var(--chart-1)" />
      <KpiCard label="Value lost" value={Math.round(f.metrics.value_lost).toLocaleString()} unit="pts" change={lost >= 1 ? `+${Math.round(lost)} / 10 min` : "stable"} hot={lost >= 1} series={series.lost} frame={frame} colour="var(--chart-2)" />
      <div className="card flex h-[72px] flex-col justify-center gap-1 px-4" data-hud>
        <span className="telemetry">Units out</span>
        <UnitSummary replay={replay} frame={frame} />
      </div>
      {flame != null && (
        <div className="card hidden h-[72px] flex-col justify-center px-4 min-[1600px]:flex" data-hud>
          <span className="telemetry">Longest flame</span>
          <span className="text-figure font-medium tabular-nums text-fg">
            {flame.toFixed(1)} <span className="text-micro font-normal text-muted">m</span>
          </span>
        </div>
      )}
      {tile && <span className="sr-only">{tile}</span>}
    </div>
  );
}

/** A status card: label, a big number with its unit, a trend chip and a sparkline of the episode so far (V6). */
function KpiCard({ label, value, unit, change, hot, series, frame, colour }: { label: string; value: string; unit: string; change: string; hot: boolean; series: number[]; frame: number; colour: string }) {
  return (
    <div className="card flex h-[72px] items-center gap-3 pl-4 pr-3" data-hud>
      <span className="leading-tight">
        <span className="telemetry flex items-center gap-2">
          {label}
          <span className="chip" data-tone={hot ? "fire" : undefined}>
            {change}
          </span>
        </span>
        <span className="mt-1 block text-kpi font-medium tracking-[-0.03em] tabular-nums text-fg">
          {value} <span className="text-label font-normal text-muted">{unit}</span>
        </span>
      </span>
      <Sparkline series={series} upto={frame} colour={colour} />
    </div>
  );
}

/** The episode so far as a small line + area, on the whole episode's time axis (so it grows as the replay plays). */
function Sparkline({ series, upto, colour, w = 76, h = 34 }: { series: number[]; upto: number; colour: string; w?: number; h?: number }) {
  const n = series.length;
  const max = Math.max(1e-6, ...series);
  const step = Math.max(1, Math.floor(n / 60)); // ≤ 60 points
  const pts: string[] = [];
  for (let i = 0; i <= Math.min(upto, n - 1); i += step) pts.push(`${((i / Math.max(1, n - 1)) * w).toFixed(1)},${(h - 2 - (series[i] / max) * (h - 4)).toFixed(1)}`);
  const last = Math.min(upto, n - 1);
  pts.push(`${((last / Math.max(1, n - 1)) * w).toFixed(1)},${(h - 2 - (series[last] / max) * (h - 4)).toFixed(1)}`);
  const lastX = pts[pts.length - 1].split(",")[0];
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden className="shrink-0 overflow-visible">
      <line x1="0" y1={h - 1} x2={w} y2={h - 1} stroke="var(--line-soft)" />
      <path d={`M0,${h - 2} L${pts.join(" L")} L${lastX},${h - 2} Z`} fill={colour} opacity="0.16" />
      <polyline className="spark-line" style={{ color: colour }} points={pts.join(" ")} fill="none" stroke={colour} strokeWidth="1.6" strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={lastX} cy={pts[pts.length - 1].split(",")[1]} r="2.4" fill={colour} />
    </svg>
  );
}

const UNIT_GROUPS: { type: string; name: string; Icon: (p: { size?: number }) => JSX.Element }[] = [
  { type: "heli", name: "Helicopters", Icon: IconHeli },
  { type: "crew", name: "Engines", Icon: IconTruck },
  { type: "handcrew", name: "Hand crews", Icon: IconCrew },
  { type: "drone", name: "Drones", Icon: IconDrone },
];

/** Hand crews share the type "crew" with engines in the file; their ids say which (handcrew_1). */
const kindOf = (u: { id: string; type: string }) => (u.type === "crew" && u.id.startsWith("handcrew") ? "handcrew" : u.type);

/** Units by type: how many are out (working, travelling or refilling) of how many; the tooltip lists the statuses. */
function UnitSummary({ replay, frame }: { replay: Replay; frame: number }) {
  const units = replay.frames[frame].units;
  const groups = UNIT_GROUPS.map((g) => {
    const mine = units.filter((u) => kindOf(u) === g.type);
    const by: Record<string, number> = {};
    for (const u of mine) by[u.status] = (by[u.status] ?? 0) + 1;
    const out = mine.filter((u) => u.status === "working" || u.status === "traveling" || u.status === "refilling").length;
    const tip = `${g.name}: ${Object.entries(by).map(([k, n]) => `${n} ${k}`).join(", ")}`;
    return { ...g, n: mine.length, out, tip, caught: (by.caught ?? 0) > 0 };
  }).filter((g) => g.n > 0);
  return (
    <span className="flex items-center gap-3" aria-label="Units">
      {groups.map((g) => (
        <span key={g.type} className={`flex items-center gap-1.5 ${g.caught ? "text-danger" : "text-muted"}`} data-tip={g.tip} data-tip-pos="bottom" aria-label={g.tip}>
          <g.Icon size={16} />
          <span className="text-body tabular-nums">
            <span className="text-title font-medium text-fg">{g.out}</span>/{g.n}
          </span>
        </span>
      ))}
    </span>
  );
}

function WindCompass({ speed, dir, bus }: { speed: number; dir: number; bus?: CameraBus }) {
  // `dir` is the meteorological FROM direction; the arrow points where the wind blows TO. The whole dial (with its N)
  // turns with the camera (CameraRig writes the transform), so the arrow matches what you see in the 3D scene.
  return (
    <span className="flex items-center gap-2">
      <svg ref={(el) => bus && (bus.windDial = el as unknown as HTMLElement | null)} width="32" height="32" viewBox="-23 -23 46 46" aria-label={`Wind from ${Math.round(dir)} degrees`}>
        <circle r="20" fill="var(--panel)" stroke="var(--line)" />
        {[0, 90, 180, 270].map((a) => (
          <line key={a} y1="-20" y2="-16.5" stroke="var(--faint)" transform={`rotate(${a})`} />
        ))}
        <text y="-8" textAnchor="middle" fontSize="9" fontWeight="600" fill="var(--muted)">
          N
        </text>
        <g transform={`rotate(${dir + 180})`}>
          <line y1="11" y2="-10" stroke="var(--info)" strokeWidth="2.6" strokeLinecap="round" />
          <polygon points="0,-15 -5,-7 5,-7" fill="var(--info)" />
        </g>
      </svg>
      <span className="leading-tight">
        <span className="telemetry block">Wind</span>
        <span className="block text-figure font-medium tabular-nums text-fg">
          {Math.round(speed * 3.6)} <span className="text-label font-normal text-muted">km/h</span>
        </span>
        <span className="block text-micro text-muted">
          from {cardinal(dir)} ({Math.round(dir)}°)
        </span>
      </span>
    </span>
  );
}

// ---------------------------------------------------------------- side panel

/** One situation figure: its label, the number with its unit, the 10-minute trend. */
function Kpi({ label, value, unit, trend, tone }: { label: string; value: string; unit: string; trend?: string; tone?: "bad" | "info" }) {
  return (
    <div className="flex flex-col border-t border-line-soft pt-2">
      <div className="text-label text-muted">{label}</div>
      <div className="text-figure font-medium tracking-[-0.03em] tabular-nums text-fg">
        {value} <span className="text-label font-normal tracking-normal text-muted">{unit}</span>
      </div>
      {trend && <div className={`font-mono text-micro tabular-nums ${tone === "bad" ? "text-accent-ink" : "text-info"}`}>{trend}</div>}
    </div>
  );
}

/** The console theme (D132: `data-theme` on <html>, dark unless "light"); charts re-read their colours when it changes. */
export function useColorScheme(): "light" | "dark" {
  const read = (): "light" | "dark" => (document.documentElement.dataset.theme === "light" ? "light" : "dark");
  const [scheme, setScheme] = useState(read);
  useEffect(() => {
    const watch = new MutationObserver(() => setScheme(read()));
    watch.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => watch.disconnect();
  }, []);
  return scheme;
}

export function Chart({ replay, frame, height = 150 }: { replay: Replay; frame: number; height?: number }) {
  const host = useRef<HTMLDivElement>(null);
  const plot = useRef<uPlot | null>(null);
  const cursorT = useRef(0);
  const scheme = useColorScheme();

  useEffect(() => {
    if (!host.current) return;
    // uPlot draws on a canvas, so it cannot use CSS classes: read the theme tokens from index.css.
    const css = getComputedStyle(document.documentElement);
    const token = (name: string) => css.getPropertyValue(name).trim();
    const [fg, faint, line, c1, c2] = ["--fg", "--faint", "--line-soft", "--chart-1", "--chart-2"].map(token);
    const t = replay.frames.map((f) => f.t / 60);
    const burned = replay.frames.map((f) => f.metrics.burned_ha);
    const value = replay.frames.map((f) => f.metrics.value_lost);
    const marker: uPlot.Plugin = {
      hooks: {
        draw: (u) => {
          const x = u.valToPos(cursorT.current, "x", true);
          const ctx = u.ctx;
          ctx.save();
          ctx.strokeStyle = fg;
          ctx.globalAlpha = 0.5;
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
    const grid = { stroke: line, width: 1 };
    const ticks = { stroke: line, width: 1, size: 4 };
    const font = `10px ${token("--font-sans") || "system-ui, sans-serif"}`;
    plot.current = new uPlot(
      {
        width: host.current.clientWidth,
        height,
        plugins: [marker],
        cursor: { show: false },
        legend: { show: false },
        scales: { x: { time: false } },
        axes: [
          { stroke: faint, grid, ticks, font, values: (_, v) => v.map((h) => `${h}h`) },
          { stroke: c1, scale: "ha", grid, ticks, font, size: 38 },
          { stroke: c2, scale: "value", side: 1, grid: { show: false }, ticks, font, size: 44, values: (_, v) => v.map((x) => (x >= 1000 ? `${Math.round(x / 1000)}k` : `${x}`)) },
        ],
        series: [
          {},
          { label: "burned ha", stroke: c1, width: 2, scale: "ha", fill: `color-mix(in srgb, ${c1} 12%, transparent)` },
          { label: "value lost", stroke: c2, width: 1.6, scale: "value" },
        ],
      },
      [t, burned, value],
      host.current,
    );
    const ro = new ResizeObserver(() => host.current && plot.current?.setSize({ width: host.current.clientWidth, height }));
    ro.observe(host.current);
    return () => {
      ro.disconnect();
      plot.current?.destroy();
    };
  }, [replay, scheme, height]);

  useEffect(() => {
    cursorT.current = replay.frames[frame].t / 60;
    plot.current?.redraw(false);
  }, [frame, replay]);

  return <div ref={host} className="w-full" />;
}

const STATUS_STYLE: Record<string, string> = {
  traveling: "text-info",
  working: "text-accent-ink",
  refilling: "text-info",
  idle: "text-muted",
  waiting: "text-muted",
  grounded: "text-muted",
  refueling: "text-warning",
  retreating: "text-chart-2",
  caught: "text-danger",
};
const TYPE_ICON: Record<UnitTypeName, (p: { size?: number }) => JSX.Element> = { heli: IconHeli, crew: IconTruck, drone: IconDrone };

interface SidePanelProps {
  replay: Replay;
  frame: number;
  run: RunEntry;
  mapName: string;
  bus: CameraBus;
  followed: string | null;
  /** V6b: the console's Large size: 4 KPIs in a row, the damage chart, and the resources as a table with more columns. */
  wide?: boolean;
}

/** The Large console's resource table: unit · status · order · reason · fuel · water (V6b). */
const ROSTER_COLS = "grid w-full grid-cols-[minmax(7.5rem,1.4fr)_4.75rem_minmax(0,1fr)_minmax(0,1.2fr)_3.75rem_4.75rem] gap-x-2.5 px-1";

export function SidePanel({ replay, frame, bus, followed, wide }: SidePanelProps) {
  const f = replay.frames[frame];
  const m = f.metrics;
  const before = replay.frames[Math.max(0, frame - 10)].metrics;
  // Tank / bucket capacity per unit = the most water it ever carried in this episode.
  const capacity = useMemo(() => replay.frames[0].units.map((_, i) => Math.max(1, ...replay.frames.map((fr) => fr.units[i].water))), [replay]);
  const burning = replay.burningAt[frame];
  const spread = m.burned_ha - before.burned_ha;
  const ended = replay.complete && f.t >= replay.ending.t; // a live episode has no ending yet
  const decision = decisionAt(replay, frame);

  return (
    <div className="flex flex-col gap-6 pt-1">
      <section>
        <div className="flex items-baseline justify-between">
          <h3 className="section-title">Situation</h3>
          <span className={`inline-flex items-center gap-1.5 text-[12px] font-medium ${burning ? "text-accent-ink" : "text-success"}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${burning ? "bg-fire" : "bg-success"}`} />
            {burning ? `Active · ${burning} burning cell${burning === 1 ? "" : "s"}` : "No active fire"}
          </span>
        </div>
        <div className={`mt-2 grid gap-x-4 gap-y-3 ${wide ? "grid-cols-4" : "grid-cols-2"}`}>
          <Kpi label="Burned" value={m.burned_ha.toFixed(1)} unit="ha" trend={spread > 0.05 ? `+${spread.toFixed(1)} ha / 10 min` : "stable"} tone="bad" />
          <Kpi label="Value lost" value={Math.round(m.value_lost).toLocaleString()} unit="pts" trend={`+${Math.round(m.value_lost - before.value_lost).toLocaleString()} / 10 min`} tone="bad" />
          <Kpi label="Water used" value={((m.water_used_L ?? 0) / 1000).toFixed(1)} unit="m³" trend={`${Math.round((m.water_used_L ?? 0) - (before.water_used_L ?? 0)).toLocaleString()} L / 10 min`} tone="info" />
          <Kpi label="Flight time" value={Math.round(m.flight_min ?? 0).toString()} unit="min" tone="info" />
        </div>
        {wide && (
          <div className="mt-4 border-t border-line-soft pt-2">
            <Chart replay={replay} frame={frame} height={130} />
          </div>
        )}
      </section>


      {ended && <EndingCard replay={replay} />}

      <section>
        <div className="flex items-baseline justify-between">
          <h3 className="section-title">Resources</h3>
          <span className="text-[12px] text-faint">click to follow</span>
        </div>
        {wide ? (
          <div className="mt-2 border-t border-line-soft text-body" aria-label="Resources">
            <div className={`${ROSTER_COLS} py-1.5 text-micro text-faint`} aria-hidden>
              <span>Unit</span>
              <span>Status</span>
              <span>Order</span>
              <span>Reason now</span>
              <span className="text-right">Fuel</span>
              <span className="text-right">Water</span>
            </div>
            <div className="flex flex-col divide-y divide-line-soft border-t border-line-soft">
              {f.units.map((u, i) => {
                const Icon = TYPE_ICON[u.type];
                const active = followed === u.id;
                const fill = Math.min(1, u.water / capacity[i]);
                return (
                  <button
                    key={u.id}
                    onClick={() => {
                      bus.follow = active ? null : (bus.units.get(u.id) ?? null);
                      bus.goal = null;
                    }}
                    aria-pressed={active}
                    className={`${ROSTER_COLS} items-center py-2 text-left transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-accent/60 ${active ? "bg-accent/[0.07]" : "hover:bg-panel"}`}
                  >
                    <span className="flex min-w-0 items-center gap-2">
                      <span className="unit-ink shrink-0" style={{ color: UNIT_COLORS[u.type] }}>
                        <Icon size={16} />
                      </span>
                      <span className="truncate font-medium text-fg">{unitFullName(u.id)}</span>
                      {active && <IconTarget size={13} className="shrink-0 text-accent-ink" />}
                    </span>
                    <span className={`truncate text-label font-medium ${STATUS_STYLE[u.status] ?? STATUS_STYLE.idle}`}>{statusLabel(u.status)}</span>
                    <span className="truncate text-label text-fg" title={`${modeLabel(u.order[1])} · sector ${u.order[0]}`}>
                      {modeLabel(u.order[1])} · S{u.order[0]}
                    </span>
                    <span className="truncate text-label text-muted" title={u.reason ? reasonLabel(u.reason) : undefined}>
                      {u.reason ? reasonLabel(u.reason) : "—"}
                    </span>
                    <span className="text-right font-mono text-label tabular-nums text-muted">{u.fuel != null ? `${Math.round(u.fuel)} min` : "—"}</span>
                    <span className="flex flex-col items-end gap-1">
                      <span className="font-mono text-label tabular-nums text-muted">{carriesWater(u.id) ? `${Math.round(u.water)} L` : "—"}</span>
                      {carriesWater(u.id) && (
                        <span className="block h-0.5 w-full overflow-hidden bg-line">
                          <span className="block h-full bg-info transition-[width] duration-300" style={{ width: `${fill * 100}%` }} />
                        </span>
                      )}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        ) : (
          <div className="mt-2 flex flex-col divide-y divide-line-soft border-t border-line-soft">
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
                  className={`group flex items-center gap-2.5 py-2 text-left transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-accent/60 ${active ? "bg-accent/[0.07]" : "hover:bg-panel"}`}
                >
                  <span className="unit-ink flex h-7 w-7 shrink-0 items-center justify-center" style={{ color: UNIT_COLORS[u.type] }}>
                    <Icon size={18} />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center justify-between gap-2">
                      <span className="truncate text-body font-medium text-fg">
                        {unitFullName(u.id)}
                      </span>
                      <span className={`text-[12px] font-medium ${STATUS_STYLE[u.status] ?? STATUS_STYLE.idle}`}>{statusLabel(u.status)}</span>
                    </span>
                    <span className="mt-0.5 flex items-center justify-between gap-2 text-[11px] text-muted">
                      <span className="truncate font-mono">
                        {modeLabel(u.order[1])} · sector {u.order[0]}
                        {u.reason ? ` · ${reasonLabel(u.reason)}` : ""}
                      </span>
                      <span className="shrink-0 font-mono tabular-nums">
                        {u.fuel != null && `${Math.round(u.fuel)} min${u.type === "drone" ? " battery" : " fuel"}`}
                        {u.fuel != null && carriesWater(u.id) && " · "}
                        {carriesWater(u.id) && `${Math.round(u.water)} L`}
                      </span>
                    </span>
                    {carriesWater(u.id) && (
                      <span className="mt-1.5 block h-0.5 overflow-hidden bg-line">
                        <span className="block h-full bg-info transition-[width] duration-300" style={{ width: `${fill * 100}%` }} />
                      </span>
                    )}
                  </span>
                  {active && <IconTarget size={14} className="shrink-0 text-accent-ink" />}
                </button>
              );
            })}
          </div>
        )}
      </section>

      {decision && <DecisionLog decision={decision} />}

    </div>
  );
}

/** What this episode is (map, policy, seed, window, ids): the Incident tab's last card (D132). */
export function AboutCard({ replay, run, mapName }: { replay: Replay; run: RunEntry; mapName: string }) {
  return (
    <section className="text-[13px] leading-relaxed text-muted">
        <h3 className="section-title mb-1.5">{mapName}</h3>
        <span className="text-fg">{policyLabel(run.policy)}</span> policy · seed <span className="font-mono text-fg">{run.seed}</span>. Physics runs on 30 m cells
        inside the {((Math.sqrt(replay.state.length) * CELL_SIZE_M) / 1000).toFixed(2)} km window; the land around it is generated for context only. Everything is drawn at true size; beyond ~1 km units also get a round
        map icon (H helicopter, E engine or hand crew) so they stay visible.
        <div className="mt-1.5 font-mono text-[10.5px] text-faint">
          {[
            replay.header.windowOriginRc && `window r${replay.header.windowOriginRc[0]} c${replay.header.windowOriginRc[1]}`,
            replay.header.configHash && `config ${replay.header.configHash}`,
            replay.header.simVersion && `sim ${replay.header.simVersion}`,
          ]
            .filter(Boolean)
            .join(" · ")}
        </div>
      </section>
  );
}

/** "T+2:05" from sim-minutes. */
const clockT = (t: number) => `T+${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;

/** How the episode ended (format v2 `ending`; before 4g read from the frames, and it says so). */
function EndingCard({ replay }: { replay: Replay }) {
  const e = replay.ending;
  const words = ENDING[e.reason] ?? { title: humanize(e.reason), line: "" };
  const tone =
    e.reason === "fire_out" ? "bg-success/10" : e.reason === "escaped" ? "bg-danger/10" : "bg-warning/10";
  const cells = e.escape_cells?.length ?? 0;
  return (
    <section className={`relative overflow-hidden p-4 text-[13px] ${tone}`} role="status">
      {e.reason === "escaped" && <span className="hazard absolute inset-x-0 top-0 h-1.5" aria-hidden="true" />}
      <div className="flex items-baseline justify-between">
        <h3 className="section-title">{words.title}</h3>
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
        <h3 className="section-title">Decision {decision.k}</h3>
        <span className="text-[12px] text-faint">
          {clockT(decision.t)} · {changed} new order{changed === 1 ? "" : "s"}
        </span>
      </div>
      <div className="mt-2 overflow-hidden border-t border-line-soft">
        <table className="w-full text-left text-[11.5px]">
          <thead className="text-muted">
            <tr>
              <th className="py-1.5 pr-2 font-medium">Unit</th>
              <th className="px-2 py-1 font-medium">Order</th>
              {decision.recorded && <th className="px-2 py-1 font-medium">ETA</th>}
              {decision.recorded && <th className="px-2 py-1 font-medium">Why</th>}
            </tr>
          </thead>
          <tbody className="font-mono">
            {decision.units.map((u) => (
              <tr key={u.id} className={`border-t border-line-soft ${u.new_order ? "text-fg" : "text-muted"}`}>
                <td className="py-1.5 pr-2 font-sans">{unitShortName(u.id)}</td>
                <td className="px-2 py-1">
                  {u.masked ? "—" : `${modeLabel(u.order[1])} S${u.order[0]}`}
                  {u.new_order && <span className="ml-1 text-[9.5px] font-semibold text-accent-ink">NEW</span>}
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
  const groups: [string, [string, string, string?][]][] = [
    ["Fire", [["#ff6010", "Flaming"], ["#7a2a08", "Smouldering"], ["#221e1c", "Burned"], ["#4682d2", "Wetted"], ["#805834", "Firebreak"]]],
    ["Land", [["#3a6034", "Forest"], ["#968e5c", "Maquis"], ["#d2ba8c", "Grass"], ["#b8ac9a", "Village"]]], // dry-summer palette (lib/colors.ts, D128)
    ["Logistics", [["#56b0ff", "Water point", "ring"], ["#2c6690", "Dip site"], ["#8f8e88", "Helibase"], ["#8a7b66", "Staging"]]],
  ];
  return (
    <div className="glass flex w-56 flex-col gap-2 px-3 py-2.5" id="legend">
      {groups.map(([title, items]) => (
        <div key={title}>
          <div className="mb-1 text-micro font-medium text-muted">{title}</div>
          <div className="grid grid-cols-2 gap-x-2 gap-y-1">
            {items.map(([c, l, kind]) => (
              <span key={l} className="flex items-center gap-1.5 text-micro text-fg">
                <span className={`inline-block h-2.5 w-2.5 shrink-0 ${kind === "ring" ? "rounded-full border-2" : ""}`} style={kind === "ring" ? { borderColor: c } : { background: c }} />
                {l}
              </span>
            ))}
          </div>
        </div>
      ))}
      <div>
        <div className="mb-1 text-micro font-medium text-muted">Units</div>
        <div className="flex gap-3 text-micro text-fg">
          {(unitTypes ?? (Object.keys(UNIT_COLORS) as UnitTypeName[])).map((t) => (
            <span key={t} className="flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full" style={{ background: UNIT_COLORS[t] }} />
              {{ heli: "Heli", crew: "Ground crew", drone: "Drone" }[t]}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
