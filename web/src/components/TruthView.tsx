// Truth view (VIEWER_PLAN V1): the episode drawn raw, with no smoothing and nothing added.
//
// A plain 2D canvas, north up, one square per simulator cell:
// - cells: the recorded state of every cell at the current frame, in flat fixed colours (lib/layers.ts TRUTH_RGB),
//   plus PUT_OUT for a BURNED cell that has an `extinguish` event;
// - units: a dot at the recorded x, y of the current frame (no interpolation, no snapping to a road), and for an
//   engine whose crew is on foot a smaller dot at the recorded crew position, joined by a line;
// - events of this minute on their exact cell: drop, spray, line cut, extinguish, spot fire, crew caught, escape.
// Layers (Layers panel): roads of the map file, the 8 × 8 sectors, every unit's recorded path so far, and the heat /
// arrival colour layers. It is the reference the 3D and 2D views are checked against (web/scripts/truth-check.mjs):
// `window.__truth` tells the check where each cell and each dot was drawn, and the check reads the pixels.
//
// It runs its own small loop: it redraws only when the replay moved to another frame, a layer changed or the box
// was resized. The 3D scene keeps running underneath (it owns the playhead).

import { useEffect, useRef } from "react";
import { SECTORS_PER_SIDE } from "../contract";
import type { MapFile } from "../lib/data";
import type { EpisodeEvent } from "../lib/episode";
import { cellOverlay, LAYERS, TRUTH_CLASSES, TRUTH_RGB, truthClass, type RGBA } from "../lib/layers";
import { unitShortName } from "../lib/labels";
import type { Replay } from "../lib/replay";

/** Dot colours per recorded unit type prefix (fixed, like the cell colours). */
const UNIT_RGB: Record<string, string> = { heli: "#ffe14a", engine: "#ff3ea5", crew: "#ff3ea5", handcrew: "#c77dff", drone: "#7df9ff" };
const EVENT_STYLE: Record<string, { color: string; label: string }> = {
  drop: { color: "#ffffff", label: "drop" },
  spray: { color: "#9be7ff", label: "spray" },
  firebreak: { color: "#fff27a", label: "line cut" },
  extinguish: { color: "#ffffff", label: "put out" },
  spot: { color: "#ff9bd2", label: "spot fire" },
  ignite: { color: "#ffb347", label: "ignition" },
  caught: { color: "#ff2d2d", label: "crew caught" },
  escape: { color: "#ff2d2d", label: "escape" },
};
const ROAD_RGB = ["", "#f2f2f2", "#cfcfcf", "#b89a6a", "#8f7a55"];
const MARGIN = 18; // CSS pixels around the window: units outside it (helibase, dip site) are drawn on this band
const KEEP_LEFT = 250; // CSS pixels kept free for the key, bottom left (full view, when the box is wide enough)
const KEEP_RIGHT = 70; // … and for the north arrow, bottom right

export interface TruthOptions {
  roads: boolean;
  sectors: boolean;
  paths: boolean;
  /** Cells only: no units, events, roads, grid or labels (the pixel check reads every cell). */
  raw: boolean;
}

interface Props {
  replay: Replay;
  map: MapFile;
  options: TruthOptions;
  hover?: React.RefObject<HTMLDivElement>;
  inset?: boolean; // a small picture over the 3D view instead of the full view
}

/** What the last redraw put on the canvas, for the truth check (backing-store pixels). */
export interface TruthProbe {
  frame: number;
  t: number;
  n: number;
  x0: number;
  y0: number;
  cellPx: number;
  classes: readonly string[];
  rgb: Record<string, [number, number, number]>;
  units: { id: string; x: number; y: number; px: number; py: number; inside: boolean; color: string }[];
}

const kindOf = (id: string) => id.replace(/_\d+$/, "");

export default function TruthView({ replay, map, options, hover, inset = false }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const opts = useRef(options);
  opts.current = options;

  useEffect(() => {
    const cv = canvas.current;
    if (!cv) return;
    const ctx = cv.getContext("2d", { willReadFrequently: true })!;
    const n = Math.round(Math.sqrt(replay.state.length));
    const cell = map.cell_m;
    // The cells are painted 1 pixel per cell into this small canvas, then scaled up without smoothing.
    const cells = document.createElement("canvas");
    cells.width = cells.height = n;
    const cellCtx = cells.getContext("2d")!;
    const image = cellCtx.createImageData(n, n);
    const rgba: RGBA = [0, 0, 0, 0];
    const classRgb = TRUTH_CLASSES.map((c) => TRUTH_RGB[c]);
    let raf = 0;
    let drawn = "";

    const draw = () => {
      raf = requestAnimationFrame(draw);
      const o = opts.current;
      const dpr = window.devicePixelRatio || 1;
      const w = Math.round(cv.clientWidth * dpr);
      const h = Math.round(cv.clientHeight * dpr);
      const key = `${replay.version}/${replay.frames.length}/${LAYERS.version}/${w}x${h}/${o.roads}${o.sectors}${o.paths}${o.raw}`;
      if (key === drawn || w === 0 || h === 0) return;
      drawn = key;
      if (cv.width !== w || cv.height !== h) {
        cv.width = w;
        cv.height = h;
      }
      const frameIndex = replay.frame;
      const frame = replay.frames[frameIndex];
      const margin = (o.raw || inset ? 0 : MARGIN) * dpr;
      // Whole pixels per cell, so every cell is an exact square of one colour (no blending at the edges).
      const cellPx = Math.max(1, Math.floor((Math.min(w, h) - 2 * margin) / n));
      const side = cellPx * n;
      // Centred between the HUD plates on the left and right when there is room, else centred in the box.
      const keep = !o.raw && !inset && w - (KEEP_LEFT + KEEP_RIGHT) * dpr >= side;
      const x0 = Math.floor(keep ? KEEP_LEFT * dpr + (w - (KEEP_LEFT + KEEP_RIGHT) * dpr - side) / 2 : (w - side) / 2);
      const y0 = Math.floor((h - side) / 2);
      const px = (x: number) => x0 + (x / cell) * cellPx;
      const py = (y: number) => y0 + (y / cell) * cellPx;

      // ---- cells
      for (let i = 0; i < n * n; i++) {
        let rgb: readonly number[] = classRgb[truthClass(replay, i)];
        if (LAYERS.colour !== "normal" && !o.raw) {
          const over = cellOverlay(replay, i, rgba);
          if (over[3] > 0) rgb = over;
        }
        image.data[4 * i] = rgb[0];
        image.data[4 * i + 1] = rgb[1];
        image.data[4 * i + 2] = rgb[2];
        image.data[4 * i + 3] = 255;
      }
      cellCtx.putImageData(image, 0, 0);
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.fillStyle = "#0b0d10";
      ctx.fillRect(0, 0, w, h);
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(cells, x0, y0, side, side);

      const probe: TruthProbe = { frame: frameIndex, t: frame.t, n, x0, y0, cellPx, classes: TRUTH_CLASSES, rgb: TRUTH_RGB, units: [] };
      (window as unknown as { __truth?: TruthProbe }).__truth = probe;
      if (o.raw) return;

      ctx.lineJoin = "round";
      // ---- roads of the map file (OpenStreetMap, D93)
      if (o.roads && map.roads) {
        for (const road of map.roads) {
          ctx.strokeStyle = ROAD_RGB[road.c] ?? "#cfcfcf";
          ctx.globalAlpha = 0.75;
          ctx.lineWidth = Math.max(1, (road.c <= 2 ? 1.4 : 1) * dpr);
          ctx.beginPath();
          for (let k = 0; k < road.p.length; k += 2) (k === 0 ? ctx.moveTo : ctx.lineTo).call(ctx, px(road.p[k]), py(road.p[k + 1]));
          ctx.stroke();
        }
        ctx.globalAlpha = 1;
      }
      // ---- the commander's 8 × 8 sectors, numbered as in the action (row * 8 + column)
      if (o.sectors) {
        const step = side / SECTORS_PER_SIDE;
        ctx.strokeStyle = "rgba(255,255,255,0.45)";
        ctx.fillStyle = "rgba(255,255,255,0.7)";
        ctx.lineWidth = dpr;
        ctx.font = `${Math.round(10 * dpr)}px "Inter Variable", system-ui, sans-serif`;
        ctx.textBaseline = "top";
        ctx.textAlign = "left";
        ctx.beginPath();
        for (let k = 0; k <= SECTORS_PER_SIDE; k++) {
          ctx.moveTo(x0 + k * step, y0);
          ctx.lineTo(x0 + k * step, y0 + side);
          ctx.moveTo(x0, y0 + k * step);
          ctx.lineTo(x0 + side, y0 + k * step);
        }
        ctx.stroke();
        if (!inset) for (let s = 0; s < SECTORS_PER_SIDE * SECTORS_PER_SIDE; s++) ctx.fillText(String(s), x0 + (s % SECTORS_PER_SIDE) * step + 3 * dpr, y0 + Math.floor(s / SECTORS_PER_SIDE) * step + 3 * dpr);
      }
      // ---- every unit's recorded path up to this frame (the per-minute `path`, or the positions without it)
      if (o.paths) {
        ctx.lineWidth = 1.2 * dpr;
        ctx.globalAlpha = 0.8;
        frame.units.forEach((unit, ui) => {
          ctx.strokeStyle = UNIT_RGB[kindOf(unit.id)] ?? "#ffffff";
          ctx.beginPath();
          const first = replay.frames[0].units[ui];
          ctx.moveTo(px(first.x), py(first.y));
          for (let f = 1; f <= frameIndex; f++) {
            const u = replay.frames[f].units[ui];
            if (u.path?.length) for (const p of u.path) ctx.lineTo(px(p[0]), py(p[1]));
            else ctx.lineTo(px(u.x), py(u.y));
          }
          ctx.stroke();
        });
        ctx.globalAlpha = 1;
      }
      // ---- events of this minute, on their cell
      for (const e of frame.events as EpisodeEvent[]) {
        const style = EVENT_STYLE[e.type];
        if (!style) continue;
        const cx = x0 + Math.floor(e.x / cell) * cellPx;
        const cy = y0 + Math.floor(e.y / cell) * cellPx;
        const grow = Math.max(2 * dpr, cellPx * 0.5);
        ctx.strokeStyle = style.color;
        ctx.lineWidth = 1.6 * dpr;
        ctx.beginPath();
        if (e.type === "extinguish" || e.type === "caught") {
          ctx.moveTo(cx - grow, cy - grow);
          ctx.lineTo(cx + cellPx + grow, cy + cellPx + grow);
          ctx.moveTo(cx + cellPx + grow, cy - grow);
          ctx.lineTo(cx - grow, cy + cellPx + grow);
        } else ctx.rect(cx - grow, cy - grow, cellPx + 2 * grow, cellPx + 2 * grow);
        ctx.stroke();
        if (!inset) {
          ctx.fillStyle = style.color;
          ctx.font = `${Math.round(10 * dpr)}px "Inter Variable", system-ui, sans-serif`;
          ctx.textBaseline = "bottom";
          ctx.textAlign = "left";
          ctx.fillText(style.label, cx + cellPx + grow + 2 * dpr, cy - grow);
        }
      }
      // ---- units: a dot at the recorded position of this frame
      const r = (inset ? 3 : 4.5) * dpr;
      const clampX = (v: number) => Math.min(w - r - 1, Math.max(r + 1, v));
      const clampY = (v: number) => Math.min(h - r - 1, Math.max(r + 1, v));
      ctx.font = `${Math.round(10.5 * dpr)}px "Inter Variable", system-ui, sans-serif`;
      ctx.textBaseline = "middle";
      ctx.textAlign = "left";
      const away = new Map<string, { x: number; y: number; names: string[] }>();
      for (const unit of frame.units) {
        const color = UNIT_RGB[kindOf(unit.id)] ?? "#ffffff";
        const ux = px(unit.x);
        const uy = py(unit.y);
        const inside = ux >= r && uy >= r && ux <= w - r && uy <= h - r;
        const dx = clampX(ux);
        const dy = clampY(uy);
        if (unit.crew?.on_foot) {
          // The crew on foot: where the simulator recorded it. The line is the hose / walk back to the truck.
          const kx = clampX(px(unit.crew.x));
          const ky = clampY(py(unit.crew.y));
          ctx.strokeStyle = color;
          ctx.lineWidth = dpr;
          ctx.beginPath();
          ctx.moveTo(dx, dy);
          ctx.lineTo(kx, ky);
          ctx.stroke();
          ctx.fillStyle = "#ffffff";
          ctx.beginPath();
          ctx.arc(kx, ky, r * 0.6, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.beginPath();
        ctx.arc(dx, dy, r, 0, Math.PI * 2);
        if (inside) {
          ctx.fillStyle = color;
          ctx.fill();
        } else {
          ctx.strokeStyle = color; // outside the drawn area: a ring on the edge, in its direction
          ctx.lineWidth = 1.5 * dpr;
          ctx.stroke();
        }
        if (!inset && inside) {
          ctx.fillStyle = "#ffffff";
          ctx.fillText(unitShortName(unit.id), dx + r + 3 * dpr, dy);
        } else if (!inset) {
          // Units parked at the same place outside the picture share one label.
          const spot = `${Math.round(dx / (160 * dpr))},${Math.round(dy / (160 * dpr))}`;
          const group = away.get(spot) ?? { x: dx, y: dy, names: [] };
          group.names.push(unitShortName(unit.id));
          away.set(spot, group);
        }
        probe.units.push({ id: unit.id, x: unit.x, y: unit.y, px: dx, py: dy, inside, color });
      }
      // Units outside the picture (helibase, dip site): a ring on the edge in their direction, and ONE line under
      // the picture that names them (separate labels ran into each other, V1.5 critique).
      const names = [...away.values()].flatMap((g) => g.names);
      if (names.length) {
        ctx.fillStyle = "#ffffff";
        ctx.textAlign = "left";
        ctx.textBaseline = "top";
        ctx.fillText(`Off the picture (rings on the edge): ${names.join(", ")}`, x0, y0 + side + 4 * dpr);
        ctx.textBaseline = "middle";
      }
    };
    draw();

    /** Hover: the recorded facts of the cell under the cursor. */
    const move = (e: PointerEvent) => {
      const probe = (window as unknown as { __truth?: TruthProbe }).__truth;
      if (!hover?.current || !probe) return;
      const box = cv.getBoundingClientRect();
      const dpr = cv.width / box.width;
      const c = Math.floor(((e.clientX - box.left) * dpr - probe.x0) / probe.cellPx);
      const row = Math.floor(((e.clientY - box.top) * dpr - probe.y0) / probe.cellPx);
      if (c < 0 || row < 0 || c >= n || row >= n) return void (hover.current.textContent = "");
      const i = row * n + c;
      const span = replay.wetSpan(i, probe.t);
      const wet = span ? ` · wet for ${probe.t - span.since} min${span.until !== null ? `, dry in ${span.until - probe.t} min` : ", end not recorded yet"}` : "";
      const lit = replay.igniteT[i] >= 0 && replay.igniteT[i] <= probe.t ? ` · ignited at T+${replay.igniteT[i]} min` : "";
      const here = replay.frames[probe.frame].units.filter((u) => Math.floor(u.x / cell) === c && Math.floor(u.y / cell) === row).map((u) => unitShortName(u.id));
      hover.current.textContent = `cell (${row}, ${c}) · ${TRUTH_CLASSES[truthClass(replay, i)].toLowerCase().replace("_", " ")}${lit}${wet}${here.length ? ` · ${here.join(", ")}` : ""}`;
    };
    const out = () => hover?.current && (hover.current.textContent = "");
    cv.addEventListener("pointermove", move);
    cv.addEventListener("pointerleave", out);
    return () => {
      cancelAnimationFrame(raf);
      cv.removeEventListener("pointermove", move);
      cv.removeEventListener("pointerleave", out);
    };
  }, [replay, map, hover, inset]);

  return <canvas ref={canvas} id={inset ? "truth-inset" : "truth-view"} className="block h-full w-full" aria-label="Truth view: the recorded cell states and unit positions, drawn raw" />;
}

/** The truth view's key: its fixed colours, in words. */
export function TruthLegend() {
  const swatch = (rgb: readonly number[]) => ({ background: `rgb(${rgb[0]},${rgb[1]},${rgb[2]})` });
  return (
    <div className="glass px-3 py-2 text-[11.5px] text-fg">
      <div className="eyebrow mb-1">Truth view · raw episode data</div>
      <div className="grid grid-cols-1 gap-y-0.5">
        {TRUTH_CLASSES.map((c) => (
          <span key={c} className="flex items-center gap-1.5 whitespace-nowrap">
            <span className="inline-block h-2.5 w-2.5" style={swatch(TRUTH_RGB[c])} />
            {c === "PUT_OUT" ? "put out by water" : c.toLowerCase().replace("nonfuel", "non-fuel")}
          </span>
        ))}
        {(
          [
            ["heli", "helicopter"],
            ["engine", "engine (truck)"],
            ["handcrew", "hand crew"],
            ["drone", "drone"],
          ] as const
        ).map(([k, label]) => (
          <span key={k} className="flex items-center gap-1.5 whitespace-nowrap">
            <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: UNIT_RGB[k] }} />
            {label}
          </span>
        ))}
        <span className="flex items-center gap-1.5 whitespace-nowrap">
          <span className="inline-block h-2 w-2 rounded-full" style={{ background: "#ffffff" }} />
          crew on foot
        </span>
      </div>
      <div className="mt-1 max-w-[13rem] text-[10.5px] text-muted">North is up. Dots are the recorded positions of this minute.</div>
    </div>
  );
}
