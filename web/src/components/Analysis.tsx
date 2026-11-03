// Analysis pieces for the bottom dock (D131; placed by Shell.tsx since D132, viewer only), all read from the recorded episode:
// - Key events: ignition, the hour the fire grew fastest, spot fires, wind shifts, the first water drop, crews
//   caught, escape. Click one to jump the playhead there.
// - Rate of spread: burned area growth in ha per hour (burned area 10 minutes apart × 6).
// - Elevation profile: the ground under the followed unit along its recorded positions (one per sim-minute), against
//   the distance it covered; the dot is where it is now. For an aircraft this is the terrain it flies over.
// - Water log: the latest drops and hose streams up to the current minute (unit, litres, clock time).

import { useEffect, useMemo, useRef } from "react";
import uPlot from "uplot";
import type { MapFile } from "../lib/data";
import { unitShortName } from "../lib/labels";
import type { Replay } from "../lib/replay";
import { elevationAt, makeTerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";
import { useColorScheme } from "./Hud";

const LOG_ROWS = 6;

interface KeyEvent {
  frame: number;
  t: number;
  title: string;
  detail: string;
  tone: "fire" | "air" | "bad" | "info";
}

/** "14:20" from sim-minutes. */
const clockOf = (replay: Replay, t: number) => {
  const h = (replay.startHour + t / 60) % 24;
  return `${String(Math.floor(h)).padStart(2, "0")}:${String(Math.floor((h % 1) * 60 + 1e-6)).padStart(2, "0")}`;
};

function keyEvents(replay: Replay): KeyEvent[] {
  const out: KeyEvent[] = [];
  const frames = replay.frames;
  const firstBurn = frames.findIndex((f, i) => f.metrics.burned_ha > 0 || replay.burningAt[i] > 0);
  if (firstBurn >= 0) out.push({ frame: firstBurn, t: frames[firstBurn].t, title: "Ignition", detail: "fire starts", tone: "fire" });
  // Fastest growth: the 60-minute window with the largest burned-area increase.
  let best = -1;
  let bestRate = 0;
  for (let i = 60; i < frames.length; i++) {
    const rate = frames[i].metrics.burned_ha - frames[i - 60].metrics.burned_ha;
    if (rate > bestRate) [bestRate, best] = [rate, i];
  }
  if (best > 0 && bestRate > 1) out.push({ frame: best - 30, t: frames[best - 30].t, title: "Fastest growth", detail: `${bestRate.toFixed(1)} ha in one hour`, tone: "fire" });
  let firstDrop = true;
  frames.forEach((f, i) => {
    for (const e of f.events) {
      if (e.type === "spot") out.push({ frame: i, t: f.t, title: "Spot fire", detail: "ember ignition ahead of the front", tone: "fire" });
      else if (e.type === "wind_shift") out.push({ frame: i, t: f.t, title: "Wind shift", detail: `${f.wind.speed.toFixed(0)} m/s from ${Math.round(f.wind.dir)}°`, tone: "info" });
      else if (e.type === "caught") out.push({ frame: i, t: f.t, title: "Crew caught", detail: unitShortName(String(e.unit ?? "")), tone: "bad" });
      else if (e.type === "escape") out.push({ frame: i, t: f.t, title: "Fire escaped", detail: "reached the window border", tone: "bad" });
      else if (e.type === "drop" && firstDrop) {
        firstDrop = false;
        out.push({ frame: i, t: f.t, title: "First water drop", detail: unitShortName(String(e.unit ?? "")), tone: "air" });
      }
    }
  });
  if (replay.complete) {
    const end = Math.min(frames.length - 1, frames.findIndex((f) => f.t >= replay.ending.t));
    if (end >= 0) out.push({ frame: end, t: replay.ending.t, title: "End", detail: replay.ending.reason.replace(/_/g, " "), tone: replay.ending.reason === "fire_out" ? "info" : "bad" });
  }
  // Spot fires can be many: keep the first three.
  let spots = 0;
  return out.filter((e) => e.title !== "Spot fire" || ++spots <= 3).sort((a, b) => a.t - b.t);
}

/** A small uPlot line chart with a "now" marker, themed from the CSS tokens like the damage chart. */
export function MiniChart({ x, y, now, unit, xLabel, color }: { x: number[]; y: number[]; now: number; unit: string; xLabel: (v: number) => string; color: string }) {
  const host = useRef<HTMLDivElement>(null);
  const plot = useRef<uPlot | null>(null);
  const nowRef = useRef(now);
  const scheme = useColorScheme();
  useEffect(() => {
    if (!host.current) return;
    const css = getComputedStyle(document.documentElement);
    const token = (name: string) => css.getPropertyValue(name).trim();
    const [fg, faint, line, c] = ["--fg", "--faint", "--line-soft", color].map(token);
    const grid = { stroke: line, width: 1 };
    const ticks = { stroke: line, width: 1, size: 4 };
    const font = `10px ${token("--font-sans") || "system-ui, sans-serif"}`;
    const marker: uPlot.Plugin = {
      hooks: {
        draw: (u) => {
          const px = u.valToPos(nowRef.current, "x", true);
          const ctx = u.ctx;
          ctx.save();
          ctx.strokeStyle = fg;
          ctx.globalAlpha = 0.5;
          ctx.setLineDash([3, 3]);
          ctx.beginPath();
          ctx.moveTo(px, u.bbox.top);
          ctx.lineTo(px, u.bbox.top + u.bbox.height);
          ctx.stroke();
          ctx.restore();
        },
      },
    };
    plot.current = new uPlot(
      {
        width: host.current.clientWidth,
        height: 110,
        plugins: [marker],
        cursor: { show: false },
        legend: { show: false },
        scales: { x: { time: false } },
        axes: [
          { stroke: faint, grid, ticks, font, values: (_, v) => v.map(xLabel) },
          { stroke: faint, grid, ticks, font, size: 44, values: (_, v) => v.map((n) => `${n}${unit}`) },
        ],
        series: [{}, { stroke: c, width: 2, fill: `color-mix(in srgb, ${c} 12%, transparent)` }],
      },
      [x, y],
      host.current,
    );
    const ro = new ResizeObserver(() => host.current && plot.current?.setSize({ width: host.current.clientWidth, height: 110 }));
    ro.observe(host.current);
    return () => {
      ro.disconnect();
      plot.current?.destroy();
    };
  }, [x, y, unit, xLabel, color, scheme]);
  useEffect(() => {
    nowRef.current = now;
    plot.current?.redraw(false);
  }, [now]);
  return <div ref={host} className="w-full" />;
}

const hoursLabel = (h: number) => `${h}h`;
const kmLabel = (k: number) => `${k}km`;

const dot = { fire: "bg-accent", air: "bg-info", bad: "bg-danger", info: "bg-faint" } as const;

/** Key events read from the frames; click one to jump the playhead there. */
export function KeyEvents({ replay, frame, playhead, onSeek }: { replay: Replay; frame: number; playhead: React.MutableRefObject<Playhead>; onSeek: () => void }) {
  const events = useMemo(() => keyEvents(replay), [replay]);
  const t = replay.frames[frame].t;
  return (
    <div>
      {events.map((e, k) => (
        <button
          key={k}
          onClick={() => {
            playhead.current.position = Math.max(0, e.frame);
            onSeek();
          }}
          className={`flex w-full items-center gap-2.5 border-b border-line-soft px-2.5 py-1.5 text-left text-[12px] last:border-b-0 hover:bg-panel ${e.t <= t ? "text-fg" : "text-faint"}`}
        >
          <span className={`h-2 w-2 shrink-0 rounded-full ${dot[e.tone]}`} />
          <span className="font-medium">{e.title}</span>
          <span className="min-w-0 flex-1 truncate text-muted">{e.detail}</span>
          <span className="font-mono text-[11px] text-muted">{clockOf(replay, e.t)}</span>
        </button>
      ))}
      {!events.length && <div className="px-2.5 py-2 text-[12px] text-muted">No fire in this episode.</div>}
    </div>
  );
}

/** The latest water drops and hose streams up to the current minute. */
export function WaterLog({ replay, frame }: { replay: Replay; frame: number }) {
  const t = replay.frames[frame].t;
  const rows = useMemo(() => {
    const out: { t: number; unit: string; liters: number; kind: string }[] = [];
    for (const f of replay.frames) {
      if (f.t > t) break;
      for (const e of f.events) if ((e.type === "drop" || e.type === "spray") && e.liters) out.push({ t: f.t, unit: String(e.unit ?? ""), liters: e.liters, kind: e.type });
    }
    return out.slice(-LOG_ROWS).reverse();
  }, [replay, t]);
  return (
    <div>
      {rows.map((w, k) => (
        <div key={k} className="flex items-center gap-2.5 border-b border-line-soft px-2.5 py-1.5 text-[12px] last:border-b-0">
          <span className={`h-2 w-2 shrink-0 rounded-full ${w.kind === "drop" ? "bg-info" : "bg-accent"}`} />
          <span className="font-medium">{unitShortName(w.unit)}</span>
          <span className="flex-1 text-muted">
            {Math.round(w.liters).toLocaleString()} L {w.kind === "drop" ? "bucket drop" : "hose"}
          </span>
          <span className="font-mono text-[11px] text-muted">{clockOf(replay, w.t)}</span>
        </div>
      ))}
      {!rows.length && <div className="px-2.5 py-2 text-[12px] text-muted">No water released yet.</div>}
    </div>
  );
}

/** Burned-area growth (burned ha 10 minutes apart × 6), in ha/h; `now` = the current value. */
export function useSpread(replay: Replay) {
  return useMemo(() => {
    const x = replay.frames.map((f) => f.t / 60);
    const y = replay.frames.map((f, i) => Math.max(0, (f.metrics.burned_ha - replay.frames[Math.max(0, i - 10)].metrics.burned_ha) * 6));
    return { x, y };
  }, [replay]);
}

export function SpreadChart({ replay, frame }: { replay: Replay; frame: number }) {
  const spread = useSpread(replay);
  return <MiniChart x={spread.x} y={spread.y} now={replay.frames[frame].t / 60} unit="" xLabel={hoursLabel} color="--chart-1" />;
}

/** Ground elevation under the followed unit along its recorded positions (true elevation, no exaggeration). */
export function ProfileChart({ replay, map, frame, followed }: { replay: Replay; map: MapFile; frame: number; followed: string }) {
  const info = useMemo(() => makeTerrainInfo(map, 1), [map]);
  const profile = useMemo(() => {
    const idx = replay.frames[0].units.findIndex((u) => u.id === followed);
    if (idx < 0) return null;
    const dist: number[] = [];
    const elev: number[] = [];
    let d = 0;
    replay.frames.forEach((f, i) => {
      const u = f.units[idx];
      if (i > 0) {
        const p = replay.frames[i - 1].units[idx];
        d += Math.hypot(u.x - p.x, u.y - p.y);
      }
      dist.push(d / 1000);
      elev.push(Math.round(elevationAt(info, u.x, u.y)));
    });
    return { dist, elev };
  }, [followed, replay, info]);
  if (!profile) return null;
  return <MiniChart x={profile.dist} y={profile.elev} now={profile.dist[frame]} unit="m" xLabel={kmLabel} color="--chart-2" />;
}
