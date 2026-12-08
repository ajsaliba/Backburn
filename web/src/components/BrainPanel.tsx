// Brain mode panel (D241): how the trained commander's neural network turns what it sees into orders, decision by
// decision, in step with the replay. Four views over one brain trace (lib/brain.ts, written by COMMANDER):
//   Decision  the forward pass at this decision, every unit's order with its confidence, and WHY: what the network
//             saw, where it looked (saliency), how likely each sector was, which inputs the order leaned on
//   Network   every layer's activations: the 14 input channels, the 3×3 conv, the sector conv, the dense layers
//   Critic    V(s), rewards, TD errors and GAE advantages over the episode: the numbers PPO learns from
//   Training  how this network was trained: teacher → behaviour cloning → PPO curriculum, with its curves
// Truth first: every number and picture is the network's own (computed in Python); this file only draws.

// Two layouts (D242): "dock" beside the 3D replay (the simulator tab) and "page", the big view in its own browser tab
// (BrainPage.tsx). Help for first-time viewers in both: an ⓘ on every box, "Explain all", a glossary, a guided tour.

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { isUnitNet, modelName, versionName, brainBus, channel, decisionAt, decode, evidenceWord, modeName, sectorName, type BrainIndexEntry, type BrainTrace, type DecisionThought, type UnitThought } from "../lib/brain";
import type { HelpKey } from "../lib/brainHelp";
import { UNIT_COLORS } from "../lib/colors";
import { mapLabel, modeLabel, unitShortName } from "../lib/labels";
import type { Replay } from "../lib/replay";
import { ExplainAll, Explainer, explainRemembered, Glossary, InfoButton, rememberExplain, Tour, tourSeen, useExplain } from "./BrainHelp";
import type { Playhead } from "./Director";
import { clock } from "./Hud";
import { IconArrowRight, IconBrain, IconClose, IconHelp, IconPause, IconPlay, IconStepBack, IconWiden } from "./icons";

type Tab = "decision" | "network" | "critic" | "training";
const TABS: { id: Tab; label: string; hint: string }[] = [
  { id: "decision", label: "Decision", hint: "This decision: the orders and why the network gave them" },
  { id: "network", label: "Network", hint: "Every layer's activations at this decision" },
  { id: "critic", label: "Critic", hint: "V(s), rewards and advantages over the episode: what PPO learns from" },
  { id: "training", label: "Training", hint: "How this network was trained" },
];

const UNIT_RGB: Record<string, string> = { heli: UNIT_COLORS.heli, engine: UNIT_COLORS.crew, handcrew: UNIT_COLORS.crew, drone: UNIT_COLORS.drone };
const pct = (p: number, nd = 0) => `${(100 * p).toFixed(nd)} %`;
const signed = (v: number, nd = 3) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(nd)}`;

// ---------------------------------------------------------------- palette (tokens → RGB for the canvases)

type RGB = [number, number, number];
interface Palette {
  ramp: RGB[];
  bg: RGB;
  terrain: RGB;
  burned: RGB;
  fire: RGB;
  water: RGB;
  accent: RGB;
  warning: RGB;
  grid: string;
}
function parseColour(v: string): RGB {
  const s = v.trim();
  if (s.startsWith("#")) {
    const h = s.length === 4 ? s.slice(1).replace(/./g, (c) => c + c) : s.slice(1, 7);
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)];
  }
  const m = s.match(/[\d.]+/g);
  return m ? [Number(m[0]), Number(m[1]), Number(m[2])] : [128, 128, 128];
}
function readPalette(): Palette {
  const css = getComputedStyle(document.documentElement);
  const get = (n: string) => parseColour(css.getPropertyValue(n));
  return {
    ramp: [0, 1, 2, 3, 4].map((i) => get(`--viz-${i}`)),
    bg: get("--viz-bg"),
    terrain: get("--viz-terrain"),
    burned: get("--viz-burned"),
    fire: parseColour(css.getPropertyValue("--ember")),
    water: get("--info"),
    accent: parseColour(css.getPropertyValue("--nomex")),
    warning: get("--warning"),
    grid: css.getPropertyValue("--viz-grid").trim() || "rgba(255,255,255,0.16)",
  };
}
function rampAt(pal: Palette, t: number): RGB {
  const x = Math.max(0, Math.min(1, t)) * (pal.ramp.length - 1);
  const i = Math.min(pal.ramp.length - 2, Math.floor(x));
  const f = x - i;
  const a = pal.ramp[i];
  const b = pal.ramp[i + 1];
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}
const mix = (a: RGB, b: RGB, t: number): RGB => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
const rgb = (c: RGB, a = 1) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`;

// ---------------------------------------------------------------- canvases

/** A canvas drawn by `draw` whenever `deps` change (device-pixel sharp). */
function Pic({ size, height, draw, deps, label, className = "" }: { size: number; height?: number; draw: (ctx: CanvasRenderingContext2D, w: number, h: number) => void; deps: unknown[]; label: string; className?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const h = height ?? size;
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    c.width = Math.round(size * dpr);
    c.height = Math.round(h * dpr);
    const ctx = c.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, size, h);
    draw(ctx, size, h);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [size, h, ...deps]);
  return <canvas ref={ref} role="img" aria-label={label} className={`block rounded-lg ${className}`} style={{ width: size, height: h }} />;
}

/** A side × side field → an offscreen canvas (one pixel per value), coloured by `colour(i)`. */
function field(side: number, colour: (i: number) => [number, number, number, number]): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = side;
  c.height = side;
  const ctx = c.getContext("2d")!;
  const img = ctx.createImageData(side, side);
  for (let i = 0; i < side * side; i++) {
    const [r, g, b, a] = colour(i);
    img.data[i * 4] = r;
    img.data[i * 4 + 1] = g;
    img.data[i * 4 + 2] = b;
    img.data[i * 4 + 3] = a;
  }
  ctx.putImageData(img, 0, 0);
  return c;
}

function sectorGrid(ctx: CanvasRenderingContext2D, w: number, pal: Palette, labels = true) {
  ctx.strokeStyle = pal.grid;
  ctx.lineWidth = 1;
  const s = w / 8;
  ctx.beginPath();
  for (let k = 1; k < 8; k++) {
    ctx.moveTo(k * s + 0.5, 0);
    ctx.lineTo(k * s + 0.5, w);
    ctx.moveTo(0, k * s + 0.5);
    ctx.lineTo(w, k * s + 0.5);
  }
  ctx.stroke();
  if (!labels) return;
  ctx.fillStyle = "rgba(255,255,255,0.55)";
  ctx.font = "600 9px Inter, system-ui, sans-serif";
  for (let k = 0; k < 8; k++) {
    ctx.fillText(String.fromCharCode(65 + k), k * s + 3, 10);
    ctx.fillText(String(k + 1), 3, k * s + s - 3);
  }
}

/** What the network saw: its 14 input channels as one map (terrain grey, value tint, threat, water, lines, fire). */
function drawSees(ctx: CanvasRenderingContext2D, w: number, trace: BrainTrace, d: DecisionThought, pal: Palette) {
  const side = trace.grid_side;
  const ch = (name: string) => channel(trace, d, trace.channels.indexOf(name));
  const [elev, nonfuel, value, threat, wet, line, burned, burning] = ["elevation", "nonfuel", "value", "threat", "wet", "firebreak", "burned", "burning"].map(ch);
  let lo = Infinity;
  let hi = -Infinity;
  for (const e of elev) (lo = Math.min(lo, e)), (hi = Math.max(hi, e));
  const span = hi - lo || 1;
  const img = field(side, (i) => {
    let c: RGB = mix(pal.bg, pal.terrain, 0.45 + 0.55 * ((elev[i] - lo) / span));
    if (nonfuel[i] > 0.5) c = mix(c, pal.bg, 0.55);
    c = mix(c, pal.ramp[2], 0.35 * Math.max(0, Math.min(1, value[i])));
    if (threat[i] > 0) c = mix(c, pal.warning, 0.55 * threat[i]);
    if (line[i] > 0) c = mix(c, pal.accent, Math.min(1, 0.4 + line[i]));
    if (wet[i] > 0) c = mix(c, pal.water, Math.min(1, 0.45 + 0.55 * wet[i]));
    if (burned[i] > 0) c = mix(c, pal.burned, Math.min(1, 0.3 + burned[i]));
    if (burning[i] > 0) c = mix(c, pal.fire, Math.min(1, 0.5 + burning[i]));
    return [c[0], c[1], c[2], 255];
  });
  ctx.imageSmoothingEnabled = false; // the network's own 96 × 96 pixels: shown as they are
  ctx.drawImage(img, 0, 0, w, w);
  sectorGrid(ctx, w, pal);
}

/** Unit markers over a map picture (positions in episode metres; `windowM` = the window's width). */
function drawUnits(ctx: CanvasRenderingContext2D, w: number, units: { id: string; x: number; y: number; type: string }[], selected: string | null, windowM: number, target?: number) {
  const k = w / windowM;
  for (const u of units) {
    const x = u.x * k;
    const y = u.y * k;
    const sel = u.id === selected;
    if (sel && target != null) {
      const tx = ((target % 8) + 0.5) * (w / 8);
      const ty = (Math.floor(target / 8) + 0.5) * (w / 8);
      ctx.strokeStyle = "rgba(255,255,255,0.9)";
      ctx.setLineDash([4, 3]);
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(tx, ty);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    ctx.fillStyle = UNIT_RGB[u.type] ?? "#fff";
    ctx.strokeStyle = sel ? "#fff" : "rgba(0,0,0,0.7)";
    ctx.lineWidth = sel ? 2 : 1;
    ctx.beginPath();
    ctx.arc(x, y, sel ? 5 : 3.2, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  }
}

/** Where the order looked: saliency (|∂ log π / ∂ input|) over a dimmed map, fire cells outlined. */
function drawSaliency(ctx: CanvasRenderingContext2D, w: number, trace: BrainTrace, d: DecisionThought, u: UnitThought, pal: Palette) {
  const side = trace.grid_side;
  const elev = channel(trace, d, trace.channels.indexOf("elevation"));
  const burning = channel(trace, d, trace.channels.indexOf("burning"));
  let lo = Infinity;
  let hi = -Infinity;
  for (const e of elev) (lo = Math.min(lo, e)), (hi = Math.max(hi, e));
  const base = field(side, (i) => {
    const c = mix(pal.bg, pal.terrain, 0.2 + 0.35 * ((elev[i] - lo) / (hi - lo || 1)));
    const f = burning[i] > 0 ? mix(c, pal.fire, 0.8) : c;
    return [f[0], f[1], f[2], 255];
  });
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(base, 0, 0, w, w);
  const sal = decode(u.saliency);
  const s2 = Math.round(Math.sqrt(sal.length));
  // Log scale relative to the median cell: saliency is peaked (one cell can be 50× the rest) yet spread over the whole
  // map; linear to the peak hides the spread, linear to a percentile hides the peak. log(1 + s/median) keeps both:
  // the strongest cells brightest, the background as dimmer structure.
  const sorted = Float32Array.from(sal).sort();
  const med = sorted[sorted.length >> 1] || 1e-6;
  const top = Math.log1p(sorted[sorted.length - 1] / med) || 1;
  const heat = field(s2, (i) => {
    const v = Math.log1p(sal[i] / med) / top;
    const c = rampAt(pal, v);
    return [c[0], c[1], c[2], Math.round(255 * Math.min(1, v * 1.15))];
  });
  ctx.imageSmoothingEnabled = true; // a gradient field: smooth
  ctx.drawImage(heat, 0, 0, w, w);
  sectorGrid(ctx, w, pal, false);
}

/** How likely each of the 64 sectors was (after the mask): heat + percentages, chosen / held / rule marked. */
function drawSectors(ctx: CanvasRenderingContext2D, w: number, u: UnitThought, pal: Palette) {
  const s = w / 8;
  const peak = Math.max(...u.sector_probs) || 1;
  ctx.fillStyle = rgb(pal.bg);
  ctx.fillRect(0, 0, w, w);
  for (let k = 0; k < 64; k++) {
    const x = (k % 8) * s;
    const y = Math.floor(k / 8) * s;
    const p = u.sector_probs[k];
    if (p <= 0) {
      ctx.strokeStyle = "rgba(255,255,255,0.08)";
      ctx.lineWidth = 1;
      ctx.beginPath(); // hatched: masked, the network may not choose it here
      for (let q = -s; q < s; q += 6) {
        ctx.moveTo(x + Math.max(0, q), y + Math.max(0, -q));
        ctx.lineTo(x + Math.min(s, q + s), y + Math.min(s, s - q));
      }
      ctx.stroke();
      continue;
    }
    ctx.fillStyle = rgb(rampAt(pal, 0.12 + 0.88 * Math.sqrt(p / peak)));
    ctx.fillRect(x + 1, y + 1, s - 2, s - 2);
    if (p >= 0.01) {
      ctx.fillStyle = Math.sqrt(p / peak) > 0.6 ? "rgba(20,14,8,0.92)" : "rgba(255,255,255,0.9)";
      ctx.font = `600 ${s > 34 ? 11 : 9}px Inter, system-ui, sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(p >= 0.995 ? "100" : (100 * p).toFixed(p < 0.1 ? 1 : 0), x + s / 2, y + s / 2);
    }
  }
  const box = (k: number, colour: string, width: number, dash: number[] = [], inset = 0) => {
    ctx.strokeStyle = colour;
    ctx.lineWidth = width;
    ctx.setLineDash(dash);
    ctx.strokeRect((k % 8) * s + inset, Math.floor(k / 8) * s + inset, s - 2 * inset, s - 2 * inset);
    ctx.setLineDash([]);
  };
  if (u.teacher[0] !== u.sector) box(u.teacher[0], "rgba(255,255,255,0.95)", 1.5, [3, 3], 3);
  if (u.held_sector != null && u.held_sector !== u.sector) box(u.held_sector, "rgba(255,255,255,0.6)", 1, [1, 2], 6);
  box(u.sector, rgb(pal.accent), 3, [], 1.5);
  ctx.textAlign = "start";
  ctx.textBaseline = "alphabetic";
}

/** Activation thumbnail: a field coloured by the ramp. */
function drawField(ctx: CanvasRenderingContext2D, w: number, data: Float32Array, pal: Palette, smooth = false, norm?: number) {
  const side = Math.round(Math.sqrt(data.length));
  let hi = norm ?? 0;
  if (norm == null) for (const v of data) hi = Math.max(hi, v);
  const img = field(side, (i) => {
    const c = rampAt(pal, hi > 0 ? data[i] / hi : 0);
    return [c[0], c[1], c[2], 255];
  });
  ctx.imageSmoothingEnabled = smooth;
  ctx.drawImage(img, 0, 0, w, w);
}

/** A layer of neurons as a grid of cells (bright = strongly active, dark = 0 after ReLU). */
function NeuronGrid({ data, cols, cell = 7, pal, label }: { data: Float32Array; cols: number; cell?: number; pal: Palette; label: string }) {
  const rows = Math.ceil(data.length / cols);
  let hi = 0;
  for (const v of data) hi = Math.max(hi, v);
  return (
    <Pic
      size={cols * cell}
      height={rows * cell}
      label={label}
      deps={[data, pal]}
      draw={(ctx) => {
        ctx.fillStyle = rgb(pal.bg);
        ctx.fillRect(0, 0, cols * cell, rows * cell);
        data.forEach((v, i) => {
          ctx.fillStyle = v > 0 ? rgb(rampAt(pal, 0.1 + 0.9 * (v / (hi || 1)))) : "rgba(255,255,255,0.04)";
          ctx.fillRect((i % cols) * cell + 0.5, Math.floor(i / cols) * cell + 0.5, cell - 1, cell - 1);
        });
      }}
    />
  );
}
const activeShare = (a: Float32Array) => a.reduce((n, v) => n + (v > 1e-6 ? 1 : 0), 0);

// ---------------------------------------------------------------- charts (SVG, tokens only)

interface Series {
  values: (number | null)[];
  colour: string; // a CSS colour (var(--…))
  label: string;
  bars?: boolean;
  dashed?: boolean;
}
function LineChart({ series, height = 120, marker, xLabel, onPick, width = 680, zero = true, format = (v: number) => v.toFixed(2) }: { series: Series[]; height?: number; marker?: number; xLabel?: string; onPick?: (i: number) => void; width?: number; zero?: boolean; format?: (v: number) => string }) {
  const n = Math.max(1, ...series.map((s) => s.values.length));
  const all = series.flatMap((s) => s.values.filter((v): v is number => v != null && Number.isFinite(v)));
  let lo = Math.min(...all, zero ? 0 : Infinity);
  let hi = Math.max(...all, zero ? 0 : -Infinity);
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) (lo = 0), (hi = 1);
  if (hi - lo < 1e-9) (hi += 0.5), (lo -= 0.5);
  const pad = { l: 44, r: 8, t: 8, b: xLabel ? 22 : 10 };
  const W = width - pad.l - pad.r;
  const H = height - pad.t - pad.b;
  const x = (i: number) => pad.l + (n === 1 ? W / 2 : (i / (n - 1)) * W);
  const y = (v: number) => pad.t + (1 - (v - lo) / (hi - lo)) * H;
  const bw = Math.max(1, (W / n) * 0.7);
  return (
    <svg
      width="100%"
      viewBox={`0 0 ${width} ${height}`}
      className="block select-none"
      role="img"
      aria-label={series.map((s) => s.label).join(", ")}
      onClick={(e) => {
        if (!onPick) return;
        const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
        const px = ((e.clientX - r.left) / r.width) * width;
        onPick(Math.max(0, Math.min(n - 1, Math.round(((px - pad.l) / W) * (n - 1)))));
      }}
      style={{ cursor: onPick ? "pointer" : undefined }}
    >
      {[lo, (lo + hi) / 2, hi].map((v, i) => (
        <g key={i}>
          <line x1={pad.l} x2={width - pad.r} y1={y(v)} y2={y(v)} stroke="var(--line-soft)" />
          <text x={pad.l - 6} y={y(v) + 3} textAnchor="end" fontSize="10" fill="var(--faint)" className="tabular-nums">
            {format(v)}
          </text>
        </g>
      ))}
      {zero && lo < 0 && hi > 0 && <line x1={pad.l} x2={width - pad.r} y1={y(0)} y2={y(0)} stroke="var(--line)" />}
      {series.map((s, si) =>
        s.bars ? (
          <g key={si}>
            {s.values.map((v, i) => (v == null ? null : <rect key={i} x={x(i) - bw / 2} width={bw} y={Math.min(y(v), y(0))} height={Math.max(0.5, Math.abs(y(v) - y(0)))} fill={s.colour} opacity={0.8} />))}
          </g>
        ) : (
          <polyline
            key={si}
            fill="none"
            stroke={s.colour}
            strokeWidth={1.8}
            strokeDasharray={s.dashed ? "4 3" : undefined}
            points={s.values.map((v, i) => (v == null ? "" : `${x(i)},${y(v)}`)).join(" ")}
          />
        ),
      )}
      {marker != null && <line x1={x(marker)} x2={x(marker)} y1={pad.t} y2={pad.t + H} stroke="var(--accent)" strokeWidth={1.5} />}
      {xLabel && (
        <text x={pad.l + W / 2} y={height - 5} textAnchor="middle" fontSize="10" fill="var(--faint)">
          {xLabel}
        </text>
      )}
    </svg>
  );
}
function Key({ items }: { items: { label: string; colour: string; dashed?: boolean; bar?: boolean }[] }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-micro text-muted">
      {items.map((it) => (
        <span key={it.label} className="inline-flex items-center gap-1.5">
          {it.bar ? <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: it.colour }} /> : <span className="inline-block w-4 border-t-2" style={{ borderColor: it.colour, borderStyle: it.dashed ? "dashed" : "solid" }} />}
          {it.label}
        </span>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- small pieces

/** True inside the big view (D243): every box is its own dashboard plate. */
const PageMode = createContext(false);

/** A box of the panel: title, one-line hint, optional ⓘ explanation (lib/brainHelp.ts) and a tour anchor. */
function Section({ title, hint, children, right, help, tour }: { title: string; hint?: string; children: React.ReactNode; right?: React.ReactNode; help?: HelpKey; tour?: string }) {
  const [open, toggle] = useExplain();
  const page = useContext(PageMode);
  return (
    <section className={page ? "glass p-4" : "rounded-2xl border border-line bg-panel/40 p-3"} data-tour={tour}>
      <div className="mb-2 flex items-center gap-2">
        <h3 className="text-title font-semibold text-fg">{title}</h3>
        {help && <InfoButton open={open} onToggle={toggle} title={title} />}
        {hint && <span className="min-w-0 flex-1 truncate text-micro text-faint">{hint}</span>}
        {right && <span className="ml-auto">{right}</span>}
      </div>
      {help && open && <Explainer k={help} />}
      {children}
    </section>
  );
}

/** A smaller labelled part inside a box, with its own ⓘ (the three pictures, the bars, the raw numbers). */
function Part({ label, help, children, className = "" }: { label: React.ReactNode; help: HelpKey; children: React.ReactNode; className?: string }) {
  const [open, toggle] = useExplain();
  return (
    <div className={`min-w-0 ${className}`}>
      <div className="mb-1.5 flex items-center gap-1.5">
        <span className="telemetry text-faint">{label}</span>
        <InfoButton open={open} onToggle={toggle} title={typeof label === "string" ? label : help} />
      </div>
      {open && <Explainer k={help} />}
      {children}
    </div>
  );
}

/** The width of an element in CSS px, kept up to date (pictures are sized from it: bigger in the big view). */
function useWidth<T extends HTMLElement>(): [React.RefObject<T>, number] {
  const ref = useRef<T>(null);
  const [w, setW] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(el.clientWidth));
    ro.observe(el);
    setW(el.clientWidth);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}
function Stat({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "good" | "bad" | "accent" }) {
  const colour = tone === "good" ? "text-success" : tone === "bad" ? "text-warning" : tone === "accent" ? "text-accent-ink" : "text-fg";
  return (
    <div className="min-w-0">
      <div className="telemetry text-faint">{label}</div>
      <div className={`font-mono text-figure tabular-nums ${colour}`}>{value}</div>
      {sub && <div className="text-micro text-muted">{sub}</div>}
    </div>
  );
}
function Bar({ value, max = 1, tone = "accent", muted }: { value: number; max?: number; tone?: "accent" | "info" | "fire"; muted?: boolean }) {
  const colour = tone === "info" ? "var(--info)" : tone === "fire" ? "var(--fire)" : "var(--accent)";
  return (
    <span className="relative block h-1.5 w-full overflow-hidden rounded-full bg-line-soft" style={{ background: "var(--line-soft)" }}>
      <span className="absolute inset-y-0 left-0 rounded-full" style={{ width: `${Math.max(0, Math.min(1, value / max)) * 100}%`, background: muted ? "var(--faint)" : colour, transition: "width var(--t-in) var(--ease-out)" }} />
    </span>
  );
}

/** One plain-language paragraph for a unit's order, from the trace's numbers only. */
function story(u: UnitThought, d: DecisionThought, trace: BrainTrace): string[] {
  const name = unitShortName(u.id);
  const mode = modeLabel(modeName(u, u.mode)).toLowerCase();
  const next = u.top.find(([s]) => s !== u.sector);
  const lines = [
    `${name} → sector ${sectorName(u.sector)}, ${mode}. The network gives this sector ${pct(u.p_sector)}${next ? ` (next best ${sectorName(next[0])}, ${pct(next[1])})` : ""} and this mode ${pct(u.p_mode)}; ${u.allowed_sectors} of 64 sectors were allowed.`,
  ];
  if (isUnitNet(trace)) {
    // Unit-centric actor: no keep bonus; one input of its sector scorer says "this is my current sector".
    if (d.k === 0 || u.held_sector == null) lines.push("This is its first order: before it, every unit stands down on sector A1.");
    else if (u.held_sector === u.sector) lines.push("It keeps the sector it already holds. This network has no keep bonus: one input of its sector scorer says \"this is my current sector\", and that sector still scored highest.");
    else lines.push(`It moves from ${sectorName(u.held_sector)}: the sector scorer rated ${sectorName(u.sector)} higher than the sector it holds (this network has no keep bonus).`);
  } else if (d.k === 0 || u.held_sector == null) lines.push("This is its first order: before it, every unit stands down on sector A1, where the keep bonus sits until a real order replaces it.");
  else if (u.held_sector === u.sector) lines.push(`It keeps the sector it already holds: the learned keep bonus adds ${signed(u.keep_bonus, 1)} to that sector's logit, because a unit loses its job (a crew its line) when its order changes.`);
  else lines.push(`It moves from ${sectorName(u.held_sector)}: the network's preference for ${sectorName(u.sector)} beat the keep bonus (${signed(u.keep_bonus, 1)}) on ${sectorName(u.held_sector)}.`);
  const top = Object.entries(u.evidence).slice(0, 3);
  lines.push(`The order leaned most on ${top.map(([k, v]) => `${evidenceWord(k).toLowerCase()} (${pct(v)})`).join(", ")}.`);
  const rule = trace.model.teacher;
  const sameSector = u.teacher[0] === u.sector;
  const sameMode = u.teacher[1] === u.mode;
  lines.push(
    sameSector && sameMode
      ? `The teacher rule (${rule}) would give the same order.`
      : `The teacher rule (${rule}) would order ${sectorName(u.teacher[0])} · ${modeLabel(modeName(u, u.teacher[1])).toLowerCase()}: the network ${sameSector ? "agrees on the sector but not the mode" : sameMode ? "agrees on the mode but not the sector" : "disagrees"}.`,
  );
  return lines;
}

/** Each decision of the trace against the orders the episode itself recorded (same tile, seed, hour and model). */
export function traceMatches(trace: BrainTrace, replay: Replay): { checked: number; wrong: number; first: number | null } {
  let checked = 0;
  let wrong = 0;
  let first: number | null = null;
  for (const d of trace.decisions) {
    const f = replay.frames.find((fr) => fr.t === d.t);
    if (!f?.decision) continue;
    for (const u of d.units) {
      const e = f.decision.units.find((x) => x.id === u.id);
      if (!e) continue;
      checked++;
      if (e.order[0] !== u.sector || e.order[1] !== modeName(u, u.mode)) {
        wrong++;
        first ??= d.k;
      }
    }
  }
  return { checked, wrong, first };
}

// ---------------------------------------------------------------- the panel

export interface BrainPanelProps {
  trace: BrainTrace;
  replay: Replay;
  frame: number;
  playhead: React.MutableRefObject<Playhead>;
  onChange: () => void;
  onClose: () => void;
  windowM: number;
  /** "dock": beside the 3D replay (default) · "page": the big view in its own browser tab (D242). */
  variant?: "dock" | "page";
  /** dock: open the big view in a new browser tab. */
  onOpenTab?: () => void;
  /** page: the unit explained changed (sent to the simulator tab, whose 3D overlay draws the same unit). */
  onSlot?: (slot: number | null) => void;
  /** dock: the unit the big view explains (it follows it, so the 3D overlay shows the same unit). */
  followSlot?: number | null;
  /** page: whether a simulator tab plays this episode (it then leads playback) and how to open one. */
  link?: { linked: boolean; openSimulator: () => void };
  /** The map + RL version picker (BrainSwitcher), shown under the header chips. */
  switcher?: React.ReactNode;
}

export default function BrainPanel({ trace, replay, frame, playhead, onChange, onClose, windowM, variant = "dock", onOpenTab, onSlot, followSlot, link, switcher }: BrainPanelProps) {
  const page = variant === "page";
  const [tab, setTab] = useState<Tab>("decision");
  const [slot, setSlot] = useState<number | null>(null);
  const [pauseEach, setPauseEach] = useState(false);
  useEffect(() => {
    if (followSlot != null) setSlot(followSlot);
  }, [followSlot]);
  // Help (D242): the tour opens by itself on the first visit; "Explain all" is off until chosen (then remembered).
  const [touring, setTouring] = useState(() => !tourSeen());
  const [glossary, setGlossary] = useState(false);
  const [explainAll, setExplainAll] = useState(() => explainRemembered(false));
  const pal = useMemo(readPalette, []);
  const match = useMemo(() => traceMatches(trace, replay), [trace, replay]);
  const frameOfT = useMemo(() => new Map(replay.frames.map((f, i) => [f.t, i])), [replay]);
  const fr = replay.frames[Math.min(frame, replay.frames.length - 1)];
  const k = decisionAt(trace, fr.t);
  const d = trace.decisions[k];
  const unit = d.units.find((u) => u.slot === slot) ?? d.units.find((u) => u.type === "heli") ?? d.units[0];
  const at = replay.frames[frameOfT.get(d.t) ?? frame];
  if (!page) brainBus.slot = unit?.slot ?? null;
  const unitSlot = unit?.slot ?? null;
  useEffect(() => onSlot?.(unitSlot), [onSlot, unitSlot]);

  const seek = (i: number) => {
    const target = trace.decisions[Math.max(0, Math.min(trace.decisions.length - 1, i))];
    const f = frameOfT.get(target.t);
    if (f == null) return;
    playhead.current.position = f;
    playhead.current.playing = false;
    onChange();
  };
  // "Stop at every decision": playback halts on each new decision, so it can be explained before going on.
  const lastK = useRef(k);
  useEffect(() => {
    if (k !== lastK.current && pauseEach && playhead.current.playing) {
      playhead.current.playing = false;
      playhead.current.position = frameOfT.get(d.t) ?? playhead.current.position;
      onChange();
    }
    lastK.current = k;
  }, [k, pauseEach, playhead, onChange, frameOfT, d.t]);
  // Keys: < and > step one decision (page: also the arrow keys and Space, as the simulator has them).
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      const el = document.activeElement;
      if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT")) return;
      if (touring) return; // the guide uses the arrow keys
      if (e.key === "<" || (page && e.key === "ArrowLeft")) seek(k - 1);
      else if (e.key === ">" || (page && e.key === "ArrowRight")) seek(k + 1);
      else if (page && e.key === " ") {
        e.preventDefault();
        playhead.current.playing = !playhead.current.playing;
        onChange();
      }
    };
    window.addEventListener("keydown", down);
    return () => window.removeEventListener("keydown", down);
  });

  // Dock: half the panel's width moves the 3D view left (BrainOverlay), so the map's centre stays visible beside it.
  const box = useRef<HTMLElement>(null);
  useEffect(() => {
    const el = box.current;
    if (!el || page) return;
    const measure = () => (brainBus.shift = Math.round((el.offsetWidth + 8) / 2));
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => {
      ro.disconnect();
      brainBus.shift = 0;
    };
  }, [page]);

  const toggleExplain = () => {
    rememberExplain(!explainAll);
    setExplainAll(!explainAll);
  };
  const openTab = useCallback((t: Tab) => setTab(t), []);
  const smoke = trace.training.smoke;
  const playing = playhead.current.playing;
  // help bar: guide, explain all, glossary (page: top right; dock: its own row under the chips)
  const helpBar = (
          <div className={`flex flex-wrap items-center gap-1.5 ${page ? "shrink-0 justify-end" : "mt-2.5"}`} data-tour="helpbar">
            <button className="btn h-8 px-2.5" onClick={() => setTouring(true)} data-tip="A short tour of Brain mode" data-tip-pos="bottom">
              <IconHelp size={14} /> Guide
            </button>
            <button className="btn h-8 px-2.5" aria-pressed={explainAll} onClick={toggleExplain} style={explainAll ? { borderColor: "var(--accent)", background: "var(--tint-active)" } : undefined} data-tip="Open the explanation of every box at once" data-tip-pos="bottom">
              <span className="brain-info" aria-hidden style={{ width: 15, height: 15, fontSize: 10 }}>
                i
              </span>
              Explain all
            </button>
            <button className="btn h-8 px-2.5" onClick={() => setGlossary(true)} data-tip="Every term in plain words" data-tip-pos="bottom">
              Glossary
            </button>
            {!page && onOpenTab && (
              <button className="btn-primary h-8 px-3" onClick={onOpenTab} data-tip="Big view Brain: the same explanations on a whole browser tab, in step with this replay (Shift + B)" data-tip-pos="bottom">
                <IconWiden size={14} /> Big view Brain
              </button>
            )}
            {page && link && !link.linked && (
              <button className="btn h-8 px-2.5" onClick={link.openSimulator} data-tip="Open the 3D simulator on this episode in another tab; both stay on the same decision" data-tip-pos="bottom">
                3D simulator <IconArrowRight size={14} />
              </button>
            )}
          </div>
  );
  const chips = (
    <div className="mt-2 flex flex-wrap items-center gap-1.5 text-micro">
      <span className="chip">{modelName(trace)} · {trace.training.run}</span>
      {isUnitNet(trace) && (
        <span className="chip" data-tip="Each unit picks its sector from what is around it (a crop centred on the unit); the same weights score every unit and sector" data-tip-pos="bottom">
          unit-centric network
        </span>
      )}
      <span className="chip">teacher: {trace.model.teacher}</span>
      {smoke && (
        <span className="chip text-warning" data-tip="A pipeline check with tiny sizes: it shows the machinery, not a trained commander" data-tip-pos="bottom">
          smoke-test model
        </span>
      )}
      {match.checked > 0 ? (
        <span className={`chip ${match.wrong ? "text-warning" : "text-success"}`} data-tip={match.wrong ? `First mismatch at decision ${match.first}` : "Every traced order equals the order the episode recorded"} data-tip-pos="bottom">
          {match.wrong ? `${match.wrong} of ${match.checked} orders differ from the episode` : `✓ ${match.checked} orders match the episode`}
        </span>
      ) : (
        <span className="chip text-faint">episode has no decision log to check</span>
      )}
      {link && (
        <span className={`chip ${link.linked ? "text-success" : ""}`} data-tip={link.linked ? "The simulator tab plays this episode; this view follows it, and its buttons move the simulator too" : "No simulator tab plays this episode: this view plays it by itself"} data-tip-pos="bottom">
          {link.linked ? "● linked to the simulator tab" : "○ playing here (no simulator tab)"}
        </span>
      )}
    </div>
  );
  const timeline = <TimelineBox trace={trace} k={k} d={d} playing={playing} page={page} pauseEach={pauseEach} setPauseEach={setPauseEach} seek={seek} toggle={() => ((playhead.current.playing = !playhead.current.playing), onChange())} />;
  const views = (
    <>
      {tab === "decision" && k === 0 && <Intro />}
      {tab === "decision" && unit && <DecisionView trace={trace} d={d} unit={unit} at={at} pal={pal} onUnit={setSlot} windowM={windowM} page={page} />}
      {tab === "network" && <NetworkView trace={trace} d={d} pal={pal} page={page} />}
      {tab === "critic" && <CriticView trace={trace} k={k} onPick={seek} page={page} />}
      {tab === "training" && <TrainingView trace={trace} d={d} page={page} />}
    </>
  );
  const overlays = (
    <>
      {glossary && <Glossary onClose={() => setGlossary(false)} />}
      {touring && <Tour root={box} onTab={openTab} onClose={() => setTouring(false)} />}
    </>
  );

  // ---- Big view Brain (D243): a dashboard on the project background, every part its own plate:
  //   header · key figures · timeline / views menu (left) · the open view's boxes (right, scrolling)
  if (page)
    return (
      <ExplainAll.Provider value={explainAll}>
        <PageMode.Provider value={true}>
          <aside ref={box} className="brain-page relative flex h-full flex-col gap-3 overflow-hidden p-4" aria-label="Big view Brain: how the commander's network decides">
            <header className="glass flex items-start gap-4 px-5 py-4">
              <span className="mt-0.5 grid h-12 w-12 shrink-0 place-items-center rounded-xl text-accent-ink" style={{ background: "var(--tint-active)" }}>
                <IconBrain size={26} />
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline gap-3">
                  <h1 className="text-display font-semibold text-fg">Big view Brain</h1>
                  <span className="telemetry text-accent-ink">Brain mode dashboard</span>
                </div>
                <p className="text-label text-muted">How the trained commander's neural network turns what it sees into orders, decision by decision.</p>
                {chips}
                {switcher}
              </div>
              {helpBar}
            </header>
            <KeyFigures trace={trace} k={k} d={d} unit={unit} at={at} />
            <div className="glass shrink-0 overflow-hidden">{timeline}</div>
            <div className="grid min-h-0 flex-1 grid-cols-[230px_minmax(0,1fr)] gap-3">
              <nav className="glass flex flex-col gap-1 self-start p-2" role="tablist" aria-label="Brain mode views" aria-orientation="vertical" data-tour="tabs">
                <div className="telemetry px-2 pb-1 pt-1.5 text-faint">Views</div>
                {TABS.map((t) => (
                  <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)} className={`brain-nav rounded-xl px-3 py-2 text-left ${tab === t.id ? "is-on" : ""}`}>
                    <span className="block text-body font-semibold">{t.label}</span>
                    <span className="block text-micro text-muted">{t.hint}</span>
                  </button>
                ))}
              </nav>
              <div className="scroll-thin min-h-0 overflow-y-auto pr-1">
                <div className="space-y-3 pb-4">{views}</div>
              </div>
            </div>
            {overlays}
          </aside>
        </PageMode.Provider>
      </ExplainAll.Provider>
    );

  // ---- Side Brain: the panel beside the 3D replay, framed and labelled so it is not taken for the simulator's own HUD
  return (
    <ExplainAll.Provider value={explainAll}>
      <aside
        ref={box}
        className="brain-side surface pointer-events-auto absolute right-edge z-20 flex flex-col overflow-hidden rounded-[20px]"
        style={{ top: "calc(var(--bar-h) + var(--edge))", bottom: "var(--edge)", width: "var(--brain-w)" }}
        aria-label="Side Brain: how the commander's network decides"
        data-hud
      >
        <div className="brain-side-band flex items-center gap-2 px-4 py-1.5">
          <IconBrain size={13} />
          <span className="telemetry">Side Brain</span>
          <span className="text-micro opacity-80">· explains the replay on the left · Brain mode</span>
          <button className="icon-btn ml-auto h-7 w-7" aria-label="Close Side Brain (B)" data-tip="Close Side Brain (B)" data-tip-pos="bottom" onClick={onClose}>
            <IconClose size={14} />
          </button>
        </div>
        <header className="flex items-start gap-3 border-b border-line px-4 pb-3 pt-3">
          <span className="mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-xl text-accent-ink" style={{ background: "var(--tint-active)" }}>
            <IconBrain size={20} />
          </span>
          <div className="min-w-0 flex-1">
            <h2 className="text-head font-semibold text-fg">Side Brain</h2>
            <p className="text-label text-muted">How the trained commander's neural network turns what it sees into orders, decision by decision.</p>
            {chips}
            {switcher}
            {helpBar}
          </div>
        </header>
        {timeline}
        {/* the active tab's one-line description sits beside the tabs (a hover tooltip overflowed the panel's edge) */}
        <nav className="flex items-center gap-1 border-b border-line px-3 py-1.5" role="tablist" aria-label="Brain mode views" data-tour="tabs">
          {TABS.map((t) => (
            <button key={t.id} role="tab" aria-selected={tab === t.id} className="seg" aria-pressed={tab === t.id} aria-describedby={tab === t.id ? "brain-tab-hint" : undefined} onClick={() => setTab(t.id)}>
              {t.label}
            </button>
          ))}
          <span id="brain-tab-hint" className="min-w-0 flex-1 truncate pl-3 text-right text-micro text-muted">
            {TABS.find((t) => t.id === tab)?.hint}
          </span>
        </nav>
        <div className="scroll-thin min-h-0 flex-1 overflow-y-auto p-3">
          <div className="space-y-3">{views}</div>
        </div>
        {overlays}
      </aside>
    </ExplainAll.Provider>
  );
}

/** Big view: the six figures of this decision at a glance, each a card with one big number. */
function KeyFigures({ trace, k, d, unit, at }: { trace: BrainTrace; k: number; d: DecisionThought; unit: UnitThought | undefined; at: Replay["frames"][number] }) {
  const agree = d.units.filter((u) => u.teacher[0] === u.sector && u.teacher[1] === u.mode).length;
  const better = d.advantage >= 0;
  const card = (label: string, value: React.ReactNode, sub: React.ReactNode, tone = "text-fg") => (
    <div className="card min-w-0 px-4 py-3" data-static>
      <div className="telemetry text-faint">{label}</div>
      <div className={`mt-1 truncate font-mono text-kpi tabular-nums ${tone}`}>{value}</div>
      <div className="mt-1 truncate text-micro text-muted">{sub}</div>
    </div>
  );
  return (
    <div className="grid shrink-0 grid-cols-6 gap-3" role="group" aria-label="This decision at a glance">
      {card("Decision", <>{k + 1}<span className="text-title text-muted"> / {trace.decisions.length}</span></>, `${clock(trace.scenario.start_hour + d.t / 60)} local · minute ${d.t}`)}
      {card("Burned so far", `${at.metrics.burned_ha.toFixed(1)} ha`, `value lost ${at.metrics.value_lost.toFixed(0)}`)}
      {card("Critic V(s)", d.value.toFixed(3), "how good it looks (0 = no more loss)")}
      {card("Advantage", signed(d.advantage, 3), better ? "went better than expected" : "went worse than expected", better ? "text-success" : "text-warning")}
      {card("Agrees with the rule", <>{agree}<span className="text-title text-muted"> / {d.units.length}</span></>, `units given the ${trace.model.teacher} rule's order`)}
      {card(
        unit ? unitShortName(unit.id) : "Unit",
        unit ? `${sectorName(unit.sector)} · ${modeLabel(modeName(unit, unit.mode))}` : "—",
        unit ? `the unit explained · confidence ${pct(unit.p_sector * unit.p_mode)}` : "",
        "text-accent-ink",
      )}
    </div>
  );
}

/** The decision stepper and the episode strip, with its own ⓘ. */
function TimelineBox({ trace, k, d, playing, page, pauseEach, setPauseEach, seek, toggle }: { trace: BrainTrace; k: number; d: DecisionThought; playing: boolean; page: boolean; pauseEach: boolean; setPauseEach: (v: boolean) => void; seek: (i: number) => void; toggle: () => void }) {
  const [open, flip] = useExplain();
  return (
    <div className={page ? "px-5 py-3" : "border-b border-line px-4 py-2.5"} data-tour="timeline">
      <div className="flex items-center gap-2">
        <button className="icon-btn" aria-label="Previous decision (<)" data-tip="Previous decision (<)" disabled={k === 0} onClick={() => seek(k - 1)}>
          <IconStepBack size={15} />
        </button>
        <button className="icon-btn" aria-label={playing ? "Pause" : "Play"} onClick={toggle}>
          {playing ? <IconPause size={15} /> : <IconPlay size={15} />}
        </button>
        <button className="icon-btn" aria-label="Next decision (>)" data-tip="Next decision (>)" disabled={k >= trace.decisions.length - 1} onClick={() => seek(k + 1)}>
          <IconStepBack size={15} style={{ transform: "scaleX(-1)" }} />
        </button>
        <div className="ml-1 min-w-0">
          <div className={`font-semibold text-fg tabular-nums ${page ? "text-head" : "text-title"}`}>
            Decision {k + 1} <span className="font-normal text-muted">of {trace.decisions.length}</span>
          </div>
          <div className="text-micro text-muted tabular-nums">
            {clock(trace.scenario.start_hour + d.t / 60)} local · minute {d.t} · next order in {DECISION_GAP(trace, k)} min
          </div>
        </div>
        <InfoButton open={open} onToggle={flip} title="the decision timeline" />
        <label className="ml-auto inline-flex cursor-pointer items-center gap-2 text-label text-muted" data-tip="Playback stops at every new decision" data-tip-pos="bottom">
          <input type="checkbox" className="accent-[var(--accent)]" checked={pauseEach} onChange={(e) => setPauseEach(e.target.checked)} />
          Stop at each decision
        </label>
      </div>
      <DecisionStrip trace={trace} k={k} onPick={seek} tall={page} />
      <div className="mt-1 flex justify-between text-micro text-faint">
        <span>start</span>
        <span>
          <span className="inline-block h-2 w-2 rounded-sm align-middle" style={{ background: "var(--success)" }} /> better than expected ·{" "}
          <span className="inline-block h-2 w-2 rounded-sm align-middle" style={{ background: "var(--warning)" }} /> worse · height = how surprising
        </span>
        <span>6 h</span>
      </div>
      {open && (
        <div className="mt-2">
          <Explainer k="timeline" />
        </div>
      )}
    </div>
  );
}

/** Shown on the first decision: what Brain mode is, in three lines, with its own ⓘ for more. */
function Intro() {
  const [open, toggle] = useExplain();
  const page = useContext(PageMode);
  return (
    <div className={`rounded-2xl border ${page ? "p-4" : "p-3"}`} style={{ borderColor: "color-mix(in srgb, var(--accent) 35%, var(--line))", background: "var(--tint-active)" }}>
      <div className="flex items-center gap-2">
        <span className="text-title font-semibold text-fg">New here? Read this first</span>
        <InfoButton open={open} onToggle={toggle} title="Brain mode" />
      </div>
      <p className="mt-1 text-body text-fg">
        Every 5 simulated minutes the network looks at the fire and gives every unit an order: a <b>sector</b> of the map (A1 north-west … H8 south-east) and a <b>mode</b> (what to do there). Step through the decisions above; for each one, the boxes below show the orders, how sure the network was, and why. Every box has an ⓘ that explains it.
      </p>
      {open && (
        <div className="mt-2">
          <Explainer k="overview" />
        </div>
      )}
    </div>
  );
}

const DECISION_GAP = (trace: BrainTrace, k: number) => (k + 1 < trace.decisions.length ? trace.decisions[k + 1].t - trace.decisions[k].t : 5);

function DecisionStrip({ trace, k, onPick, tall }: { trace: BrainTrace; k: number; onPick: (i: number) => void; tall?: boolean }) {
  const peak = Math.max(1e-9, ...trace.decisions.map((d) => Math.abs(d.advantage)));
  return (
    <div className={`mt-2 flex items-end gap-px ${tall ? "h-9" : "h-5"}`} role="group" aria-label="Decisions of the episode (height and colour: GAE advantage)">
      {trace.decisions.map((d) => (
        <button
          key={d.k}
          aria-label={`Decision ${d.k + 1}, advantage ${d.advantage.toFixed(3)}`}
          data-tip={`Decision ${d.k + 1}: ${d.advantage >= 0 ? "better" : "worse"} than expected (${d.advantage >= 0 ? "+" : "−"}${Math.abs(d.advantage).toFixed(3)})`}
          className="min-w-0 flex-1 rounded-[1px]"
          onClick={() => onPick(d.k)}
          style={{
            height: `${30 + 70 * (Math.abs(d.advantage) / peak)}%`,
            background: d.k === k ? "var(--accent)" : d.advantage >= 0 ? "var(--success)" : "var(--warning)",
            opacity: d.k === k ? 1 : 0.55,
          }}
        />
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- Decision view

function DecisionView({ trace, d, unit, at, pal, onUnit, windowM, page }: { trace: BrainTrace; d: DecisionThought; unit: UnitThought; at: Replay["frames"][number]; pal: Palette; onUnit: (slot: number) => void; windowM: number; page: boolean }) {
  // The three pictures share the box's width: about 230 px each beside the 3D view, up to 420 px in the big view.
  const [picsRef, picsW] = useWidth<HTMLDivElement>();
  const pic = Math.max(150, Math.min(page ? 420 : 260, Math.floor((picsW - 24) / 3)));
  const positions = at.units.map((u) => ({ id: u.id, x: u.x, y: u.y, type: d.units.find((t) => t.id === u.id)?.type ?? u.type }));
  const modes = unit.mode_probs.map((p, i) => ({ name: modeName(unit, i), p, allowed: unit.allowed_modes[i] }));
  const evidence = Object.entries(unit.evidence);
  const shown = evidence.slice(0, 8);
  const rest = evidence.slice(8).reduce((s, [, v]) => s + v, 0);
  const orders = (
      <Section title="Orders at this decision" hint="one row per unit · click a unit to see why" help="orders" tour="orders">
        <div className="grid grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1.2fr)_auto] items-center gap-x-3 gap-y-0.5 text-label">
          <span className="telemetry text-faint">Unit</span>
          <span className="telemetry text-faint">Order</span>
          <span className="telemetry text-faint">Confidence</span>
          <span className="telemetry text-faint">Rule</span>
          {d.units.map((u) => {
            const sel = u.slot === unit.slot;
            const conf = u.p_sector * u.p_mode;
            const agree = u.teacher[0] === u.sector && u.teacher[1] === u.mode;
            const kept = u.held_sector === u.sector;
            return (
              <button
                key={u.slot}
                onClick={() => onUnit(u.slot)}
                aria-pressed={sel}
                className={`col-span-4 grid grid-cols-subgrid items-center rounded-lg px-1.5 py-1 text-left transition-colors ${sel ? "bg-[var(--tint-active)]" : "hover:bg-[var(--tint-hover)]"}`}
              >
                <span className="flex min-w-0 items-center gap-2">
                  <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: UNIT_RGB[u.type] }} />
                  <span className={`truncate ${sel ? "font-semibold text-accent-ink" : "text-fg"}`}>{unitShortName(u.id)}</span>
                </span>
                <span className="truncate text-fg">
                  <span className="font-mono tabular-nums">{sectorName(u.sector)}</span> · {modeLabel(modeName(u, u.mode))}
                  <span className="ml-1 text-micro text-faint">{d.k === 0 || u.held_sector == null ? "first" : kept ? "kept" : "new"}</span>
                </span>
                <span className="flex items-center gap-2">
                  <Bar value={conf} />
                  <span className="w-10 shrink-0 text-right font-mono text-micro tabular-nums text-muted">{pct(conf)}</span>
                </span>
                <span className={`text-micro ${agree ? "text-success" : "text-faint"}`} title={`${trace.model.teacher}: ${sectorName(u.teacher[0])} · ${modeName(u, u.teacher[1])}`}>
                  {agree ? "same" : `${sectorName(u.teacher[0])}`}
                </span>
              </button>
            );
          })}
        </div>
      </Section>
  );
  const why = (
      <Section title={`Why ${unitShortName(unit.id)} got this order`} hint="the network's own numbers for this unit" help="why" tour="why">
        <div ref={picsRef} className="grid grid-cols-3 gap-3">
          <Part label="What it sees" help="sees">
          <figure>
            <Pic size={pic} label="What the network sees" deps={[d, trace, unit.id, at]} draw={(ctx, w) => (drawSees(ctx, w, trace, d, pal), drawUnits(ctx, w, positions, unit.id, windowM, unit.sector))} />
            <figcaption className="mt-1.5 text-micro text-muted">
              Its input, 96 × 96 cells of 60 m: fire, burned, water, lines, threat, value. Dashed: this order.
            </figcaption>
          </figure>
          </Part>
          <Part label="Where it looked" help="saliency">
          <figure>
            <Pic size={pic} label="Where the order looked (saliency)" deps={[d, trace, unit.id]} draw={(ctx, w) => drawSaliency(ctx, w, trace, d, unit, pal)} />
            <figcaption className="mt-1.5 text-micro text-muted">
              Saliency: the cells whose change would move this order most (log scale: brightest = strongest).
            </figcaption>
          </figure>
          </Part>
          <Part label="How likely each sector" help="sectors">
          <figure>
            <Pic size={pic} label="Probability of each sector" deps={[unit, pal]} draw={(ctx, w) => drawSectors(ctx, w, unit, pal)} />
            <figcaption className="mt-1.5 text-micro text-muted">
              % after the mask. <span className="text-accent-ink">Box</span>: chosen · dashed: the rule's · dotted: held now · hatched: not allowed.
            </figcaption>
          </figure>
          </Part>
        </div>

        <div className="mt-3 grid grid-cols-2 gap-4">
          <Part label="What the order leaned on" help="evidence">
            <div className="space-y-1">
              {shown.map(([k, v]) => (
                <div key={k} className="grid grid-cols-[8.5rem_1fr_3rem] items-center gap-2 text-label">
                  <span className="truncate text-fg">{evidenceWord(k)}</span>
                  <Bar value={v} max={shown[0][1]} tone={["burning", "burned", "spread_potential", "threat"].includes(k) ? "fire" : ["wet"].includes(k) ? "info" : "accent"} />
                  <span className="text-right font-mono text-micro tabular-nums text-muted">{pct(v)}</span>
                </div>
              ))}
              {rest > 0.0005 && <div className="text-micro text-faint">all other inputs together: {pct(rest)}</div>}
            </div>
            <p className="mt-1.5 text-micro text-faint">How much each input pushed this order (shares of |gradient × input|, sum 100 %).</p>
          </Part>
          <div className="min-w-0">
            <Part label="Mode: probability after the mask" help="modes">
            <div className="space-y-1">
              {modes.map((m, i) => (
                <div key={m.name} className="grid grid-cols-[6rem_1fr_3rem] items-center gap-2 text-label">
                  <span className={i === unit.mode ? "font-semibold text-accent-ink" : m.allowed ? "text-fg" : "text-faint line-through"}>{modeLabel(m.name)}</span>
                  <Bar value={m.p} muted={!m.allowed} />
                  <span className="text-right font-mono text-micro tabular-nums text-muted">{m.allowed ? pct(m.p) : "masked"}</span>
                </div>
              ))}
            </div>
            </Part>
            <Part label="Raw numbers" help="numbers" className="mt-3">
            <div className="grid grid-cols-3 gap-2">
              <Stat label="Sector entropy" value={unit.entropy.toFixed(2)} sub={`of ${Math.log(Math.max(2, unit.allowed_sectors)).toFixed(2)} max (no preference)`} />
              <Stat label="Raw logit" value={unit.raw_logit_chosen.toFixed(2)} sub="chosen sector, before bonus" />
              {isUnitNet(trace) ? (
                <Stat label="Holds now" value={unit.held_sector == null ? "–" : sectorName(unit.held_sector)} sub="no keep bonus in this network" />
              ) : (
                <Stat label="Keep bonus" value={signed(unit.keep_bonus, 2)} sub={unit.held_sector == null ? "no order yet" : `on ${sectorName(unit.held_sector)}`} />
              )}
            </div>
            </Part>
          </div>
        </div>

        <div className="mt-3 rounded-xl border border-line p-3" style={{ background: "var(--tint-hover)" }}>
          <Part label={<span className="text-accent-ink">In plain words</span>} help="story">
          {story(unit, d, trace).map((l, i) => (
            <p key={i} className="text-body text-fg">
              {l}
            </p>
          ))}
          </Part>
        </div>
      </Section>
  );
  // Big view: forward pass + orders on the left, the why on the right (one column when the tab is narrow).
  return page ? (
    <div className="grid gap-4 2xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <div className="min-w-0 space-y-4">
        <ForwardPass trace={trace} d={d} unit={unit} pal={pal} big />
        {orders}
      </div>
      <div className="min-w-0">{why}</div>
    </div>
  ) : (
    <>
      <ForwardPass trace={trace} d={d} unit={unit} pal={pal} />
      {orders}
      {why}
    </>
  );
}

/** The forward pass of this decision as a pipeline: each stage shows its own activations. Pulses on a new decision. */
function ForwardPass({ trace, d, unit, pal, big }: { trace: BrainTrace; d: DecisionThought; unit: UnitThought; pal: Palette; big?: boolean }) {
  const S = big ? 96 : 72; // picture size of each stage
  const L = Object.fromEntries(trace.model.layers.map((l) => [l.id, l]));
  const sector = decode(d.sector);
  const energy = new Float32Array(64);
  for (let c = 0; c < sector.length / 64; c++) for (let s = 0; s < 64; s++) energy[s] += sector[c * 64 + s];
  const gridFeat = decode(d.dense.grid_feat);
  const actor = decode(d.dense.actor);
  const critic = decode(d.dense.critic);
  const shape = (id: string) => L[id]?.shape.join(" × ") ?? "";
  const stage = (title: string, sub: string, body: React.ReactNode, tip: string) => (
    <div className="flex min-w-0 flex-col items-center gap-1 text-center" data-tip={tip} data-tip-pos="bottom">
      <div className="grid place-items-center" style={{ height: S + 4 }}>{body}</div>
      <div className="text-label font-semibold leading-tight text-fg">{title}</div>
      <div className="font-mono text-micro leading-tight text-faint">{sub}</div>
    </div>
  );
  const arrow = (i: number) => <span key={`a${d.k}-${i}`} className="brain-flow h-[2px] w-full self-start" style={{ marginTop: S / 2 - 2, animationDelay: `${i * 90}ms` }} aria-hidden />;
  return (
    <Section title="Forward pass" hint="what happens inside the network at this decision, left to right" help="forward" tour="forward" right={<span className="font-mono text-micro text-faint">{trace.model.layers.reduce((s, l) => s + l.params, 0).toLocaleString()} weights</span>}>
      <div className="grid grid-cols-[1fr_18px_1fr_18px_1fr_18px_1fr_18px_1fr_18px_1fr] items-start">
        {stage("Input map", shape("grid"), <Pic size={S} label="Input map" deps={[d, pal]} draw={(ctx, w) => drawSees(ctx, w, trace, d, pal)} />, L.grid?.what ?? "")}
        {arrow(0)}
        {stage(L.conv1?.name ?? "Conv 3×3", shape("conv1"), <Pic size={S} label="First convolution, mean activation" deps={[d, pal]} draw={(ctx, w) => drawField(ctx, w, decode(d.conv1.mean), pal, true)} />, L.conv1?.what ?? "")}
        {arrow(1)}
        {stage("Sector conv", shape("sector"), <Pic size={S} label="Sector convolution, activation per sector" deps={[d, pal]} draw={(ctx, w) => (drawField(ctx, w, energy, pal), sectorGrid(ctx, w, pal, false))} />, L.sector?.what ?? "")}
        {arrow(2)}
        {stage(isUnitNet(trace) ? "Per unit" : "Dense", `${shape("grid_feat")} + ${shape("vec_feat")}`, <NeuronGrid data={gridFeat} cols={16} cell={S / 16} pal={pal} label="Dense layer over the map" />, `${L.grid_feat?.what ?? ""}; plus ${L.vec_feat?.what ?? ""}`)}
        {arrow(3)}
        {stage(isUnitNet(trace) ? (L.actor?.name ?? "Actor") : "Actor", shape("actor"), <NeuronGrid data={actor} cols={16} cell={S / 16} pal={pal} label="Actor hidden layer" />, L.actor?.what ?? "")}
        {arrow(4)}
        {stage(
          "Orders",
          `${shape("logits")} logits → mask`,
          <div className="grid place-items-center rounded-lg border border-line text-center" style={{ background: "var(--tint-active)", width: S, height: S }}>
            <div>
              <div className="font-mono text-title font-semibold text-accent-ink">{sectorName(unit.sector)}</div>
              <div className="text-micro text-fg">{modeLabel(modeName(unit, unit.mode))}</div>
              <div className="font-mono text-micro text-muted">{pct(unit.p_sector * unit.p_mode)}</div>
            </div>
          </div>,
          L.logits?.what ?? "",
        )}
      </div>
      <div className="mt-3 flex items-center gap-3 border-t border-line pt-2.5">
        <span className="telemetry text-faint">Critic</span>
        <span className="text-micro text-muted">same input → its own CNN → </span>
        <NeuronGrid data={critic} cols={32} cell={big ? 5 : 3.5} pal={pal} label="Critic hidden layer" />
        <span className="text-micro text-muted">→</span>
        <span className="font-mono text-title tabular-nums text-fg" data-tip="Expected discounted reward from this state (env units; less negative = a better situation)">
          V(s) = {d.value.toFixed(3)}
        </span>
        <span className="ml-auto text-micro text-faint">{activeShare(actor)} of {actor.length} actor neurons active</span>
      </div>
    </Section>
  );
}

// ---------------------------------------------------------------- Network view

function NetworkView({ trace, d, pal, page }: { trace: BrainTrace; d: DecisionThought; pal: Palette; page: boolean }) {
  const [chRef, chW] = useWidth<HTMLDivElement>();
  const cols = 7; // the 14 channels in two rows
  const thumb = Math.max(70, Math.floor((chW - (cols - 1) * 8) / cols));
  const sector = decode(d.sector);
  const nCh = sector.length / 64;
  let sHi = 0;
  for (const v of sector) sHi = Math.max(sHi, v);
  const dense = [
    { id: "grid_feat", data: decode(d.dense.grid_feat), cols: 32 },
    { id: "vec_feat", data: decode(d.dense.vec_feat), cols: 16 },
    { id: "actor", data: decode(d.dense.actor), cols: 32 },
    { id: "critic", data: decode(d.dense.critic), cols: 32 },
  ];
  const L = Object.fromEntries(trace.model.layers.map((l) => [l.id, l]));
  const means = d.conv1.channel_means;
  const meanHi = Math.max(...means) || 1;
  return (
    <>
      <Section title="1 · Input: 14 channels" hint="the observation exactly as the network gets it (96 × 96 each, 2 × 2 pooled window)" help="channels">
        <div ref={chRef} className="grid grid-cols-7 gap-2">
          {trace.channels.map((name, c) => (
            <figure key={name} className="min-w-0">
              <Pic size={thumb} label={evidenceWord(name)} deps={[d, pal, c]} draw={(ctx, w) => drawField(ctx, w, channel(trace, d, c), pal)} />
              <figcaption className="mt-0.5 truncate text-micro text-muted" title={evidenceWord(name)}>
                {c} · {evidenceWord(name)}
              </figcaption>
            </figure>
          ))}
        </div>
      </Section>

      <Section title="2 · Convolution 3 × 3" hint={L.conv1?.what} help="conv">
        <div className="flex gap-3">
          <div className={`grid flex-1 gap-2 ${page ? "grid-cols-8" : "grid-cols-4"}`}>
            {d.conv1.maps.map((m, i) => (
              <figure key={i}>
                <Pic size={page ? 130 : 96} label={`Filter ${d.conv1.channels[i]}`} deps={[m, pal]} draw={(ctx, w) => drawField(ctx, w, decode(m), pal, true)} />
                <figcaption className="mt-0.5 font-mono text-micro text-muted">filter {d.conv1.channels[i]}</figcaption>
              </figure>
            ))}
          </div>
          <div className={`shrink-0 ${page ? "w-[320px]" : "w-[200px]"}`}>
            <div className="telemetry mb-1 text-faint">Mean activation of all {means.length} filters</div>
            <div className="flex h-[150px] items-end gap-px">
              {means.map((v, i) => (
                <span key={i} className="flex-1 rounded-t-[1px]" title={`filter ${i}: ${v.toFixed(3)}`} style={{ height: `${(v / meanHi) * 100}%`, background: d.conv1.channels.includes(i) ? "var(--accent)" : "var(--faint)" }} />
              ))}
            </div>
            <p className="mt-1 text-micro text-faint">The 8 strongest (yellow) are drawn. Each filter learned one local pattern; ReLU keeps only positive responses.</p>
          </div>
        </div>
      </Section>

      <Section title="3 · Sector convolution" hint={`${nCh} channels × 8 × 8: one cell per action sector`} help="sectorconv">
        <div className="grid gap-1" style={{ gridTemplateColumns: "repeat(16, minmax(0, 1fr))" }}>
          {Array.from({ length: nCh }, (_, c) => (
            <Pic key={c} size={page ? 64 : 38} label={`Sector channel ${c}`} deps={[d, pal, c]} draw={(ctx, w) => drawField(ctx, w, sector.subarray(c * 64, c * 64 + 64), pal, false, sHi)} className="rounded-sm" />
          ))}
        </div>
        <p className="mt-1.5 text-micro text-faint">Kernel = stride = one sector, so cell i of every channel describes exactly sector i, the ground an order to sector i points at. {L.order ? <> Next to these, the order map adds a 1 where each unit is ordered now ({L.order.shape.join(" × ")}).</> : <> Each unit&apos;s scorer reads these 64 cells together with where each sector is from the unit.</>}</p>
      </Section>

      <Section title="4 · Dense layers" hint="bright = strongly active, dark = 0 after ReLU" help="dense">
        <div className="grid grid-cols-2 gap-4">
          {dense.map((x) => (
            <figure key={x.id}>
              <NeuronGrid data={x.data} cols={x.cols} cell={page ? 14 : 9} pal={pal} label={L[x.id]?.name ?? x.id} />
              <figcaption className="mt-1 text-micro text-muted">
                <span className="font-medium text-fg">{L[x.id]?.name}</span> · {activeShare(x.data)} of {x.data.length} active · {L[x.id]?.what}
              </figcaption>
            </figure>
          ))}
        </div>
      </Section>

      <Section title="Architecture" hint={isUnitNet(trace) ? "the commander's network (src/agents/_unitnet.py, unit-centric actor + SectorCNN critic)" : "the commander's network (src/agents/network.py, SectorCNN + MaskablePPO heads)"} help="architecture">
        <table className="w-full text-left text-label">
          <thead className="telemetry text-faint">
            <tr>
              <th className="py-1 pr-2 font-normal">Layer</th>
              <th className="py-1 pr-2 font-normal">Output</th>
              <th className="py-1 pr-2 text-right font-normal">Weights</th>
              <th className="py-1 font-normal">What it does</th>
            </tr>
          </thead>
          <tbody>
            {trace.model.layers.map((l) => (
              <tr key={l.id} className="border-t border-line align-top">
                <td className="py-1.5 pr-2 font-medium text-fg">{l.name}</td>
                <td className="py-1.5 pr-2 font-mono text-micro text-muted">{l.shape.join(" × ")}</td>
                <td className="py-1.5 pr-2 text-right font-mono text-micro tabular-nums text-muted">{l.params.toLocaleString()}</td>
                <td className="py-1.5 text-micro text-muted">{l.what}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>
    </>
  );
}

// ---------------------------------------------------------------- Critic view

function CriticView({ trace, k, onPick, page }: { trace: BrainTrace; k: number; onPick: (i: number) => void; page: boolean }) {
  const ds = trace.decisions;
  const d = ds[k];
  const eps = Number(trace.training.settings.ppo?.clip_range ?? 0.2);
  const better = d.advantage >= 0;
  return (
    <>
      <Section title="The critic at this decision" hint="how PPO judges the orders it just gave" help="critic">
        <div className="grid grid-cols-5 gap-3">
          <Stat label="V(s)" value={d.value.toFixed(3)} sub="expected from here" />
          <Stat label="Reward r" value={signed(d.reward, 4)} sub="these 5 minutes" />
          <Stat label="TD error δ" value={signed(d.td, 4)} sub="r + γV(s′) − V(s)" tone={d.td >= 0 ? "good" : "bad"} />
          <Stat label="Advantage A" value={signed(d.advantage, 4)} sub={`GAE, λ = ${trace.model.gae_lambda}`} tone={better ? "good" : "bad"} />
          <Stat label="Return G" value={d.ret.toFixed(3)} sub="what really came" />
        </div>
        <div className="mt-3 rounded-xl border border-line p-3 text-body text-fg" style={{ background: "var(--tint-hover)" }}>
          <div className="telemetry mb-1 text-accent-ink">What PPO does with this</div>
          <p>
            The advantage says these orders went <span className={better ? "font-semibold text-success" : "font-semibold text-warning"}>{better ? "better" : "worse"}</span> than the critic expected ({signed(d.advantage, 4)}).
            In a PPO update the probability of each order is multiplied by a ratio ρ = π<sub>new</sub>/π<sub>old</sub>, and the loss is −min(ρA, clip(ρ, 1 − ε, 1 + ε)A) with ε = {eps}: so PPO
            {better ? " raises" : " lowers"} these orders' probability, by at most {Math.round(eps * 100)} % per update, to stay close to the policy that collected the data.
          </p>
          <p className="mt-1 text-micro text-muted">
            Rewards are in env value units (− value lost − crews caught − flight minutes … / V_norm); the learner saw them × {trace.model.reward_scale.toFixed(3)} (reward scale, D208). γ = {trace.model.gamma}.
          </p>
        </div>
      </Section>
      <Section title="Over the whole episode" hint="click a chart to jump to that decision" help="episode">
        <LineChart
          series={[
            { values: ds.map((x) => x.value), colour: "var(--accent)", label: "V(s), critic" },
            { values: ds.map((x) => x.ret), colour: "var(--info)", label: "Return G, what came", dashed: true },
          ]}
          marker={k}
          onPick={onPick}
          height={page ? 190 : 150}
          width={page ? 1100 : 680}
          format={(v) => v.toFixed(2)}
        />
        <Key items={[{ label: "V(s): what the critic expected", colour: "var(--accent)" }, { label: "G: the discounted rewards that really came", colour: "var(--info)", dashed: true }]} />
        <div className="mt-3">
          <LineChart series={[{ values: ds.map((x) => x.reward), colour: "var(--chart-2)", label: "reward", bars: true }]} marker={k} onPick={onPick} height={100} format={(v) => v.toFixed(3)} />
          <Key items={[{ label: "Reward per decision (0 = nothing lost in those 5 min)", colour: "var(--chart-2)", bar: true }]} />
        </div>
        <div className="mt-3">
          <LineChart
            series={[
              { values: ds.map((x) => x.advantage), colour: "var(--success)", label: "advantage", bars: true },
              { values: ds.map((x) => x.td), colour: "var(--fg)", label: "TD error" },
            ]}
            marker={k}
            onPick={onPick}
            height={110}
            xLabel="decision (every 5 sim-minutes)"
            format={(v) => v.toFixed(3)}
          />
          <Key items={[{ label: "GAE advantage A", colour: "var(--success)", bar: true }, { label: "TD error δ", colour: "var(--fg)" }]} />
        </div>
      </Section>
      <Section title="How the episode ended" help="ending">
        <div className="grid grid-cols-4 gap-3">
          <Stat label="Ending" value={trace.ending.escaped ? "escaped" : trace.ending.fire_out ? "fire out" : "6 h limit"} tone={trace.ending.escaped ? "bad" : trace.ending.fire_out ? "good" : undefined} />
          <Stat label="Burned" value={`${trace.ending.burned_ha.toFixed(1)} ha`} />
          <Stat label="Value lost" value={trace.ending.value_lost.toFixed(0)} />
          <Stat label="Return" value={trace.ending.return.toFixed(3)} />
        </div>
      </Section>
    </>
  );
}

// ---------------------------------------------------------------- Training view

function TrainingView({ trace, d, page }: { trace: BrainTrace; d: DecisionThought; page: boolean }) {
  const t = trace.training;
  const bcEpochs = t.bc?.epochs ?? [];
  const ups = t.updates;
  const num = (r: Record<string, number | string>, key: string) => (typeof r[key] === "number" ? (r[key] as number) : null);
  const stages = t.stages ?? [];
  const ppo = t.settings.ppo ?? {};
  const last = t.evals[t.evals.length - 1];
  const agreeNow = d.units.filter((u) => u.teacher[0] === u.sector && u.teacher[1] === u.mode).length;
  const planned = t.settings.curriculum?.map((s) => s.name) ?? stages.map((s) => s.name);
  const step = (n: number, title: string, body: React.ReactNode) => (
    <div className="relative min-w-0 rounded-xl border border-line p-3" style={{ background: "var(--tint-hover)" }}>
      <div className="mb-1 flex items-center gap-2">
        <span className="grid h-5 w-5 place-items-center rounded-full font-mono text-micro font-semibold" style={{ background: "var(--accent)", color: "var(--on-accent)" }}>
          {n}
        </span>
        <span className="text-label font-semibold text-fg">{title}</span>
      </div>
      <div className="text-micro text-muted">{body}</div>
    </div>
  );
  return (
    <>
      {t.smoke && (
        <div className="rounded-xl border p-3 text-body" style={{ borderColor: "var(--warning)", color: "var(--fg)" }}>
          <span className="font-semibold text-warning">Smoke-test model.</span> This network was trained for minutes with tiny settings to check the pipeline end to end. It
          shows exactly how the machinery works; its orders are not those of a trained commander.
        </div>
      )}
      <Section title="How this network was trained" hint={`run ${t.run}${t.commit ? ` · commit ${t.commit.slice(0, 7)}` : ""}`} help="training">
        <div className="grid grid-cols-4 gap-2">
          {step(1, "Teacher plays", <>The rule <span className="text-fg">{t.bc?.teacher ?? trace.model.teacher}</span> plays {t.bc?.samples?.toLocaleString() ?? "—"} decisions; every (observation, order) pair is kept.</>)}
          {step(
            2,
            "Behaviour cloning",
            <>
              Supervised: the network learns to copy the teacher ({bcEpochs.length} epochs). Per-order agreement at the end:{" "}
              <span className="text-fg">{bcEpochs.length ? pct(bcEpochs[bcEpochs.length - 1].agree_dim) : "—"}</span>. The critic also learns the teacher's returns.
            </>,
          )}
          {step(
            3,
            "PPO curriculum",
            <>
              Reinforcement learning on {planned.join(" → ") || "the stages"}: {stages.map((s) => `${s.name} ${s.decisions.toLocaleString()} decisions`).join(", ") || "—"}. A KL penalty keeps it near the cloned policy
              at first (β = {String(ppo.bc_kl_coef ?? "—")}).
            </>,
          )}
          {step(
            4,
            "Judged on validation",
            last ? (
              <>
                Last check at {last.decisions.toLocaleString()} decisions: return <span className="text-fg">{last.return_mean.toFixed(3)}</span> vs {Object.entries(last.baselines).map(([n, v]) => `${n} ${v.toFixed(3)}`).join(", ")} (higher is better).
              </>
            ) : (
              <>No validation evaluation in this run.</>
            ),
          )}
        </div>
        <p className="mt-2 text-micro text-faint">
          At this decision the network gives the same order as its teacher for {agreeNow} of {d.units.length} units. Results are reported next to the baselines, never alone (hard rule 2).
        </p>
      </Section>

      {bcEpochs.length > 0 && (
        <Section title="Behaviour cloning" hint="per epoch: lower loss = closer to the teacher" help="bc">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <LineChart
                width={330}
                height={130}
                zero={false}
                series={[
                  { values: bcEpochs.map((e) => e.actor_loss), colour: "var(--accent)", label: "actor loss" },
                  { values: bcEpochs.map((e) => e.held_out_actor_loss), colour: "var(--info)", label: "held-out loss", dashed: true },
                ]}
                xLabel="epoch"
              />
              <Key items={[{ label: "actor loss (train)", colour: "var(--accent)" }, { label: "held-out", colour: "var(--info)", dashed: true }]} />
            </div>
            <div>
              <LineChart width={330} height={130} zero={false} series={[{ values: bcEpochs.map((e) => e.agree_dim), colour: "var(--success)", label: "agreement per order" }, { values: bcEpochs.map((e) => e.agree), colour: "var(--chart-2)", label: "all 26 at once", dashed: true }]} xLabel="epoch" format={(v) => pct(v)} />
              <Key items={[{ label: "agreement per order", colour: "var(--success)" }, { label: "whole decision identical", colour: "var(--chart-2)", dashed: true }]} />
            </div>
          </div>
        </Section>
      )}

      {ups.length > 0 && (
        <Section title="PPO updates" hint={`${ups.length} updates · each = ${String(ppo.n_epochs ?? "?")} passes over a rollout`} help="updates">
          <div className={`grid gap-3 ${page ? "grid-cols-3" : "grid-cols-2"}`}>
            {[
              { key: "rollout_ep_rew_mean", label: "Episode reward (training)", colour: "var(--accent)" },
              { key: "train_explained_variance", label: "Critic explained variance", colour: "var(--info)" },
              { key: "train_entropy_loss", label: "Entropy loss (− entropy)", colour: "var(--chart-2)" },
              { key: "train_approx_kl", label: "Approx. KL old → new", colour: "var(--success)" },
              { key: "train_clip_fraction", label: "Clip fraction", colour: "var(--warning)" },
              { key: "train_value_loss", label: "Value loss", colour: "var(--fg)" },
            ].map((m) => {
              const vals = ups.map((u) => num(u, m.key));
              if (vals.every((v) => v == null)) return null;
              return (
                <div key={m.key}>
                  <div className="telemetry mb-0.5 text-faint">{m.label}</div>
                  <LineChart width={330} height={96} zero={false} series={[{ values: vals, colour: m.colour, label: m.label }]} format={(v) => (Math.abs(v) < 0.1 ? v.toFixed(3) : v.toFixed(2))} />
                </div>
              );
            })}
          </div>
          <p className="mt-1 text-micro text-faint">
            Explained variance near 1: the critic predicts returns well. KL and clip fraction: how far each update moved the policy (target KL {String(ppo.target_kl ?? "—")}, clip ε {String(ppo.clip_range ?? "—")}).
          </p>
        </Section>
      )}

      {t.evals.length > 0 && (
        <Section title="Validation, next to the baselines" hint="mean return on frozen validation scenarios (higher = less lost)" help="validation">
          <LineChart
            height={130}
            zero={false}
            series={[
              { values: t.evals.map((e) => e.return_mean), colour: "var(--accent)", label: "this model" },
              ...Object.keys(t.evals[0].baselines).map((name, i) => ({ values: t.evals.map((e) => e.baselines[name]), colour: i === 0 ? "var(--info)" : "var(--faint)", label: name, dashed: true })),
            ]}
            xLabel="evaluation (every rollout block)"
          />
          <Key items={[{ label: "this model", colour: "var(--accent)" }, ...Object.keys(t.evals[0].baselines).map((name, i) => ({ label: name, colour: i === 0 ? "var(--info)" : "var(--faint)", dashed: true }))]} />
        </Section>
      )}

      <Section title="Learning settings" hint="configs/training.yaml (as saved in the run folder)" help="settings">
        <div className="grid grid-cols-4 gap-x-4 gap-y-2 text-label">
          {[
            ["γ (discount)", trace.model.gamma],
            ["GAE λ", trace.model.gae_lambda],
            ["clip ε", ppo.clip_range],
            ["learning rate", ppo.learning_rate_after_bc ?? ppo.learning_rate],
            ["rollout / env", ppo.n_steps],
            ["minibatch", ppo.batch_size],
            ["epochs / update", ppo.n_epochs],
            ["entropy coef", ppo.ent_coef],
            ["value coef", ppo.vf_coef],
            ["KL to BC β", ppo.bc_kl_coef],
            ["target KL", ppo.target_kl],
            ["reward scale", trace.model.reward_scale.toFixed(3)],
          ].map(([k, v]) => (
            <div key={String(k)}>
              <div className="telemetry text-faint">{String(k)}</div>
              <div className="font-mono text-fg tabular-nums">{v == null ? "—" : String(v)}</div>
            </div>
          ))}
        </div>
      </Section>
    </>
  );
}

// ---------------------------------------------------------------- empty state

export function BrainEmpty({ brains, onPick, onClose, error }: { brains: BrainIndexEntry[]; onPick: (runId: string) => void; onClose: () => void; error?: string }) {
  return (
    <aside className="surface pointer-events-auto absolute right-edge z-20 flex w-[460px] flex-col gap-3 rounded-[20px] p-4" style={{ top: "calc(var(--bar-h) + var(--edge))" }} aria-label="Brain mode" data-hud>
      <div className="flex items-start gap-3">
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl text-accent-ink" style={{ background: "var(--tint-active)" }}>
          <IconBrain size={20} />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-head font-semibold text-fg">Brain mode</h2>
          <p className="text-label text-muted">{error ? error : "This episode was not played by the trained commander, so there is no network to look inside."}</p>
        </div>
        <button className="icon-btn" aria-label="Close Brain mode" onClick={onClose}>
          <IconClose size={16} />
        </button>
      </div>
      {brains.length > 0 ? (
        <div>
          <div className="telemetry mb-1.5 text-faint">Episodes with a brain trace (pick a map and a version)</div>
          <div className="space-y-1">
            {brains.map((b) => (
              <button key={b.run_id} className="btn w-full justify-between" onClick={() => onPick(b.run_id)}>
                <span className="truncate">{versionName(b.label)} · {b.map ? mapLabel(b.map) : b.run_id}</span>
                <span className="text-micro text-muted">
                  {b.decisions} decisions{b.smoke ? " · smoke model" : ""}
                </span>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-line p-3 text-label text-muted">
          <div className="mb-1 font-medium text-fg">Make one (two commands, same tile / seed / hour)</div>
          <code className="block whitespace-pre-wrap break-all font-mono text-micro text-fg">
            uv run python scripts/make_sample_episode.py --policy ppo:experiments/&lt;run&gt;/model --tile chouf_01 --seed 13 --start-hour 9{"\n"}uv run python scripts/train_commander.py --explain experiments/&lt;run&gt;/model --tile chouf_01 --seed 13 --hour 9
          </code>
        </div>
      )}
    </aside>
  );
}
