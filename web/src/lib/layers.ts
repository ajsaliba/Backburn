// Map layers and the truth view (VIEWER_PLAN V1): one place that decides what colour a cell gets.
//
// Everything here is read from the episode: the cell states (frame diffs), the minute each cell ignited and stopped
// burning (the same diffs), `extinguish` events (D135) and the WET spans (the diffs that set and clear WET). Nothing
// is simulated in the browser. What the episode does not record (per-cell fire intensity, the commander's threat
// map) is not drawn: the panel says "no data" and docs/audit/viewer/DATA_REQUESTS.md lists the field.
//
// `LAYERS` is a plain shared object, like `TOPO` in lib/mapMode.ts: the 3D terrain reads it when it repaints its
// per-cell overlay, the truth view when it redraws. `version` goes up on every change.

import { CELL_STATES } from "../contract";
import type { Replay } from "./replay";

/** A colour layer replaces the normal look of the cells; only one at a time. */
export type ColourLayer = "normal" | "heat" | "arrival";

export interface LayerState {
  colour: ColourLayer;
  wet: boolean;
  firebreaks: boolean;
  version: number;
}

export const LAYERS: LayerState = { colour: "normal", wet: true, firebreaks: true, version: 0 };

export function setLayers(next: Pick<LayerState, "colour" | "wet" | "firebreaks">) {
  if (next.colour === LAYERS.colour && next.wet === LAYERS.wet && next.firebreaks === LAYERS.firebreaks) return;
  Object.assign(LAYERS, next);
  LAYERS.version++;
}

const S = Object.fromEntries(CELL_STATES.map((s, i) => [s, i])) as Record<(typeof CELL_STATES)[number], number>;

// 🔴 viewer look (docs/knowledge/assumptions.md): a burned-out cell fades from the heat layer over this many minutes.
export const HEAT_COOL_MIN = 30;

export type RGBA = [number, number, number, number];
const set = (out: RGBA, r: number, g: number, b: number, a: number) => {
  out[0] = r;
  out[1] = g;
  out[2] = b;
  out[3] = a;
  return out;
};

/** Arrival ramp: early = yellow, late = dark purple (6 h span, the longest episode). */
function arrival(minute: number, out: RGBA) {
  const f = Math.min(1, Math.max(0, minute / 360));
  return set(out, Math.round(253 - 185 * f), Math.round(231 - 220 * f), Math.round(37 + 85 * Math.sin(f * Math.PI) + 50 * f), 235);
}

/**
 * The overlay colour of cell `i` at the replay's current frame, for the terrain (mixed over the ground with alpha).
 * Alpha 0 = the ground shows as it is. `out` is reused (no allocation per cell).
 */
export function cellOverlay(replay: Replay, i: number, out: RGBA): RGBA {
  const state = replay.state[i];
  const t = replay.frames[replay.frame].t;
  if (LAYERS.colour === "heat") {
    // Heat from the recorded times only: flaming, smouldering, then cooling ground. Not a temperature.
    if (state === S.BURNING) return t - replay.igniteT[i] < replay.flameMin[i] ? set(out, 255, 244, 190, 245) : set(out, 235, 70, 24, 240);
    const age = t - replay.leaveT[i];
    if (state === S.BURNED && !replay.putOut(i) && age < HEAT_COOL_MIN) {
      const f = 1 - age / HEAT_COOL_MIN;
      return set(out, Math.round(8 + 150 * f), Math.round(10 + 14 * f), Math.round(28 + 50 * f), 215);
    }
    return set(out, 8, 10, 28, 185); // cold ground
  }
  if (LAYERS.colour === "arrival") {
    const at = replay.igniteT[i];
    return at >= 0 && at <= t ? arrival(at, out) : set(out, 0, 0, 0, 0);
  }
  if (state === S.WET && LAYERS.wet) {
    // Stronger blue = more wet time left, when the file records the end of the span (a finished episode).
    const span = replay.wetSpan(i, t);
    const left = span && span.until !== null ? (span.until - t) / Math.max(1, span.until - span.since) : 1;
    return set(out, 60, 110, 170, Math.round(70 + 110 * Math.min(1, Math.max(0, left))));
  }
  if (state === S.FIREBREAK && LAYERS.firebreaks) return set(out, 122, 86, 54, 235); // scraped bare soil
  if (replay.putOut(i)) return set(out, 26, 44, 62, 225); // dark wet ground, no ash (VIEWER_GAPS_2026-11-10, gap 1)
  return set(out, 0, 0, 0, 0);
}

// ---------------------------------------------------------------- truth view

/** The truth view's classes: the six recorded states plus PUT_OUT (a BURNED cell with an `extinguish` event). */
export const TRUTH_CLASSES = [...CELL_STATES, "PUT_OUT"] as const;

/** Flat, fixed colours (the same in both themes), far apart so a screenshot can be read back cell by cell. */
export const TRUTH_RGB: Record<(typeof TRUTH_CLASSES)[number], [number, number, number]> = {
  UNBURNED: [58, 84, 52],
  BURNING: [255, 96, 16],
  BURNED: [24, 22, 22],
  WET: [48, 128, 232],
  FIREBREAK: [232, 200, 64],
  NONFUEL: [132, 132, 140],
  PUT_OUT: [20, 196, 200],
};

/** Index into TRUTH_CLASSES for cell `i` at the current frame. */
export const truthClass = (replay: Replay, i: number) => (replay.putOut(i) ? 6 : replay.state[i]);

/** " (wet 4 min, dry in 26 min)" for a WET cell: the time left only when the file records the end of the span. */
export function wetNote(replay: Replay, i: number): string {
  const t = replay.frames[replay.frame].t;
  const span = replay.wetSpan(i, t);
  if (!span) return "";
  return span.until !== null ? ` (wet ${t - span.since} min, dry in ${span.until - t} min)` : ` (wet ${t - span.since} min)`;
}

// ---------------------------------------------------------------- the three views

/** 3D terrain, 2D topographic map, or the truth view (the raw episode data; the other two are drawings of it). */
export type ViewId = "3d" | "2d" | "truth";
export const VIEWS: { id: ViewId; short: string; label: string; hint: string }[] = [
  { id: "3d", short: "3D", label: "3D terrain", hint: "3D terrain" },
  { id: "2d", short: "2D", label: "2D topographic map", hint: "2D topographic map" },
  { id: "truth", short: "Truth", label: "Truth view (raw data)", hint: "Raw cells and recorded positions" },
];
type ViewFlags = { truth: boolean; map2d: boolean };
export const viewOf = (o: ViewFlags): ViewId => (o.truth ? "truth" : o.map2d ? "2d" : "3d");
export const setView = <T extends ViewFlags>(o: T, v: ViewId): T => ({ ...o, truth: v === "truth", map2d: v === "2d" });
