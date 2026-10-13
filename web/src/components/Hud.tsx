// 2D interface around the 3D scene: timeline, clock, wind compass, metrics, chart, unit table.
// Reads the replay at the throttled frame index passed down from App (≈10 updates/s).

import { useEffect, useRef } from "react";
import uPlot from "uplot";
import { UNIT_COLORS } from "../lib/colors";
import type { Replay } from "../lib/replay";
import type { Playhead } from "./Director";

const SPEEDS = [1, 2, 5, 10, 20, 40];

export function clock(hour: number): string {
  const h = Math.floor(hour);
  const m = Math.floor((hour - h) * 60);
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

interface TimelineProps {
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  frame: number;
  playing: boolean;
  onChange: () => void; // ask App to re-read the playhead (play/pause/speed changed)
}

export function Timeline({ replay, playhead, frame, playing, onChange }: TimelineProps) {
  const p = playhead.current;
  const t = replay.frames[frame].t;
  const hour = replay.hourAt(frame);
  const night = hour >= 18 || hour < 6;
  return (
    <div className="flex items-center gap-3 border-t border-white/10 bg-panel/95 px-4 py-2">
      <button
        className="w-20 rounded bg-ember px-3 py-1 text-sm font-semibold text-black hover:brightness-110"
        onClick={() => {
          if (p.position >= replay.length - 1) p.position = 0;
          p.playing = !p.playing;
          onChange();
        }}
      >
        {playing ? "Pause" : "Play"}
      </button>
      <input
        type="range"
        min={0}
        max={replay.length - 1}
        step={1}
        value={frame}
        onChange={(e) => {
          p.position = Number(e.target.value);
        }}
        className="flex-1"
        aria-label="Timeline"
      />
      <span className="w-40 text-right font-mono text-sm tabular-nums">
        t+{Math.floor(t / 60)}h{String(t % 60).padStart(2, "0")} · {clock(hour)} {night ? "🌙" : "☀️"}
      </span>
      <select
        className="rounded bg-white/10 px-2 py-1 text-sm"
        value={p.speed}
        onChange={(e) => {
          p.speed = Number(e.target.value);
          onChange();
        }}
        aria-label="Playback speed"
      >
        {SPEEDS.map((s) => (
          <option key={s} value={s} className="bg-panel">
            {s} min/s
          </option>
        ))}
      </select>
    </div>
  );
}

function Stat({ label, value, unit }: { label: string; value: string; unit: string }) {
  return (
    <div className="rounded bg-white/5 px-3 py-2">
      <div className="text-[11px] uppercase tracking-wide text-white/50">{label}</div>
      <div className="font-mono text-lg tabular-nums">
        {value} <span className="text-xs text-white/50">{unit}</span>
      </div>
    </div>
  );
}

function WindCompass({ speed, dir }: { speed: number; dir: number }) {
  // `dir` is the meteorological FROM direction; the arrow points where the wind blows TO.
  return (
    <div className="flex items-center gap-3 rounded bg-white/5 px-3 py-2">
      <svg width="44" height="44" viewBox="-22 -22 44 44" aria-label="Wind direction">
        <circle r="20" fill="none" stroke="rgba(255,255,255,0.25)" />
        <text y="-12" textAnchor="middle" fontSize="8" fill="rgba(255,255,255,0.6)">N</text>
        <g transform={`rotate(${dir + 180})`}>
          <line y1="12" y2="-12" stroke="#7fd3ff" strokeWidth="2.5" />
          <polygon points="0,-16 -5,-8 5,-8" fill="#7fd3ff" />
        </g>
      </svg>
      <div>
        <div className="text-[11px] uppercase tracking-wide text-white/50">Wind</div>
        <div className="font-mono text-sm">
          {speed.toFixed(1)} m/s from {Math.round(dir)}°
        </div>
      </div>
    </div>
  );
}

function Chart({ replay, frame }: { replay: Replay; frame: number }) {
  const host = useRef<HTMLDivElement>(null);
  const plot = useRef<uPlot | null>(null);
  const cursorT = useRef(0);

  useEffect(() => {
    if (!host.current) return;
    const t = replay.frames.map((f) => f.t);
    const burned = replay.frames.map((f) => f.metrics.burned_ha);
    const value = replay.frames.map((f) => f.metrics.value_lost);
    const marker: uPlot.Plugin = {
      hooks: {
        draw: (u) => {
          const x = u.valToPos(cursorT.current, "x", true);
          const ctx = u.ctx;
          ctx.save();
          ctx.strokeStyle = "#ff6a1a";
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.moveTo(x, u.bbox.top);
          ctx.lineTo(x, u.bbox.top + u.bbox.height);
          ctx.stroke();
          ctx.restore();
        },
      },
    };
    plot.current = new uPlot(
      {
        width: host.current.clientWidth,
        height: 150,
        plugins: [marker],
        cursor: { show: false },
        scales: { x: { time: false } },
        axes: [
          { stroke: "#aaa", grid: { stroke: "rgba(255,255,255,0.06)" }, label: "minutes" },
          { stroke: "#ff9b54", scale: "ha", grid: { stroke: "rgba(255,255,255,0.06)" } },
          { stroke: "#d07cff", scale: "value", side: 1, grid: { show: false } },
        ],
        series: [
          {},
          { label: "burned ha", stroke: "#ff9b54", width: 2, scale: "ha" },
          { label: "value lost", stroke: "#d07cff", width: 2, scale: "value" },
        ],
      },
      [t, burned, value],
      host.current,
    );
    return () => plot.current?.destroy();
  }, [replay]);

  useEffect(() => {
    cursorT.current = replay.frames[frame].t;
    plot.current?.redraw(false);
  }, [frame, replay]);

  return <div ref={host} className="w-full" />;
}

export function MetricsPanel({ replay, frame, policy }: { replay: Replay; frame: number; policy: string }) {
  const f = replay.frames[frame];
  const m = f.metrics;
  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-2 gap-2">
        <Stat label="Burned" value={m.burned_ha.toFixed(1)} unit="ha" />
        <Stat label="Value lost" value={Math.round(m.value_lost).toLocaleString()} unit="pts" />
        <Stat label="Water used" value={Math.round(m.water_used_L ?? 0).toLocaleString()} unit="L" />
        <Stat label="Flight" value={Math.round(m.flight_min ?? 0).toString()} unit="min" />
      </div>
      <WindCompass speed={f.wind.speed} dir={f.wind.dir} />
      <div className="rounded bg-white/5 p-2">
        <div className="mb-1 text-[11px] uppercase tracking-wide text-white/50">Damage over time — policy “{policy}”</div>
        <Chart replay={replay} frame={frame} />
      </div>
      <div className="rounded bg-white/5 p-2">
        <div className="mb-1 text-[11px] uppercase tracking-wide text-white/50">Units (order = mode → sector)</div>
        <table className="w-full font-mono text-[11px]">
          <tbody>
            {f.units.map((u) => (
              <tr key={u.id} className="border-t border-white/5">
                <td className="py-0.5" style={{ color: UNIT_COLORS[u.type] }}>
                  {u.id}
                </td>
                <td>{u.status}</td>
                <td>
                  {u.order[1]}→{u.order[0]}
                </td>
                <td className="text-right">{u.type === "drone" ? "" : `${Math.round(u.water)} L`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function Legend() {
  const items: [string, string][] = [
    ["#ff6010", "burning"],
    ["#221e1c", "burned"],
    ["#4682d2", "wet (water drop)"],
    ["#805834", "firebreak"],
    ["#3a6034", "forest"],
    ["#76803e", "maquis"],
    ["#c4b870", "grass"],
    ["#b0a096", "village"],
  ];
  return (
    <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-white/70">
      {items.map(([c, l]) => (
        <span key={l} className="flex items-center gap-1">
          <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: c }} />
          {l}
        </span>
      ))}
    </div>
  );
}
