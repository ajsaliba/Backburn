// The fire's history drawn on the map, the way an incident map shows it (D128, viewer only):
// - Perimeter isochrones: where the fire edge was every hour since ignition (dashed, yellow → orange as it gets
//   later), each with its clock time at the head of the fire. Traced by marching squares on the minute each cell
//   ignited (Replay.igniteT, from the recorded frames): the line at level L separates cells lit by minute L from the
//   rest. Nothing is simulated or guessed here; between cell centres the time is interpolated linearly.
// - Spread path: one orange arrow per hour, from where the fire edge stood an hour earlier to the head of the fire at
//   that hour (the burned cell farthest from the ignition, a spot fire included: then the arrow shows the jump). V6b: each arrow starts on the PREVIOUS isochrone (its
//   point nearest the new head; the ignition for the first hour), never on the previous head. The head can jump to
//   another lobe of the fire (Chouf nearest, hour 5 → 6: 3.9 km from the east lobe to the south-west one); a line
//   from head to head then crossed burned ground the fire never ran over. Now every arrow is an advance the recorded
//   isochrones show (web/scripts/spread-check.mjs compares the heads with the simulator's own cells).
// - Ignitions: a glowing marker where the fire started, and where a new fire appeared later away from any burning
//   cell (a spot fire or a second fire, D121).
// - Peaks: the highest summits of the window with their elevation (from the DEM; the map files carry no names).
// Each part appears when the playhead reaches its time.

import { Html } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { LineGeometry } from "three/examples/jsm/lines/LineGeometry.js";
import { LineMaterial } from "three/examples/jsm/lines/LineMaterial.js";
import { Line2 } from "three/examples/jsm/lines/Line2.js";
import { LineSegments2 } from "three/examples/jsm/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/examples/jsm/lines/LineSegmentsGeometry.js";
import type { Replay } from "../lib/replay";
import { SCENE_HISTORY } from "../lib/probe";
import { SYMBOL_LAYER } from "../lib/selection";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

const STEP_MIN = 60; // one isochrone per hour of fire
const LIFT_M = 4; // above the ground, so the relief does not hide the lines
const EARLY = new THREE.Color("#f5d36b");
const LATE = new THREE.Color("#e8743a");
const SPREAD = "#e8743a";
const NEW_IGNITION_GAP_M = 150; // a later ignition this far from any cell lit before it is a new fire / spot fire
const MAX_IGNITIONS = 8;
const PEAK_RADIUS = 12; // cells: a peak is the highest point within 360 m …
const PEAK_RISE_M = 80; // … and stands this much above the lowest point there
const MAX_PEAKS = 5;
// Unburned islands inside the fire also have an edge at every hour; only lines at least this long are drawn
// (🔴 visual), and at least this share of the hour's longest line.
const MIN_LINE_M = 250;
const MIN_LINE_SHARE = 0.15;

interface Level {
  minute: number;
  lines: Line2[];
  head: [number, number]; // episode metres
  pts: number[][]; // all of the hour's isochrone lines (spot fires too), episode metres (x0, y0, x1, y1, …)
}

/** Clock time "HH:MM" of a minute since the episode start. */
function clock(replay: Replay, minute: number): string {
  const h = (replay.startHour + minute / 60) % 24;
  const hh = Math.floor(h);
  const mm = Math.round((h - hh) * 60) % 60;
  return `${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}`;
}

/** Segments (x0, y0, x1, y1 in episode metres) of the contour `field = level` (inside = field ≤ level). */
function marchingSquares(field: Float32Array, n: number, cell: number, level: number): number[] {
  const out: number[] = [];
  // Edges of a square: 0 top (a–b), 1 right (b–c), 2 bottom (d–c), 3 left (a–d); corners a b / d c.
  const TABLE: number[][] = [[], [3, 2], [2, 1], [3, 1], [0, 1], [0, 1, 3, 2], [0, 2], [0, 3], [0, 3], [0, 2], [0, 3, 2, 1], [0, 1], [3, 1], [1, 2], [3, 2], []];
  const cap = level + STEP_MIN; // never-lit cells count as "a little later", so the line sits near the lit cell
  const v = (i: number) => Math.min(field[i], cap);
  for (let r = 0; r < n - 1; r++) {
    for (let c = 0; c < n - 1; c++) {
      const ia = r * n + c;
      const ib = ia + 1;
      const id = ia + n;
      const ic = id + 1;
      const k = (v(ia) <= level ? 8 : 0) | (v(ib) <= level ? 4 : 0) | (v(ic) <= level ? 2 : 0) | (v(id) <= level ? 1 : 0);
      const edges = TABLE[k];
      if (!edges.length) continue;
      const x0 = (c + 0.5) * cell;
      const y0 = (r + 0.5) * cell;
      const t = (p: number, q: number) => (v(p) === v(q) ? 0.5 : (level - v(p)) / (v(q) - v(p)));
      const point = (e: number): [number, number] => {
        if (e === 0) return [x0 + t(ia, ib) * cell, y0];
        if (e === 1) return [x0 + cell, y0 + t(ib, ic) * cell];
        if (e === 2) return [x0 + t(id, ic) * cell, y0 + cell];
        return [x0, y0 + t(ia, id) * cell];
      };
      for (let s = 0; s < edges.length; s += 2) out.push(...point(edges[s]), ...point(edges[s + 1]));
    }
  }
  return out;
}

/**
 * Join contour segments into polylines (segments that share an end point; marching squares computes a shared edge
 * point identically from both squares, so the ends match exactly). Returns flat x, y arrays.
 */
function joinSegments(segs: number[]): number[][] {
  const key = (x: number, y: number) => `${Math.round(x * 100)},${Math.round(y * 100)}`;
  const count = segs.length / 4;
  const at = new Map<string, number[]>();
  for (let s = 0; s < count; s++) {
    for (const e of [0, 1]) {
      const k = key(segs[4 * s + 2 * e], segs[4 * s + 2 * e + 1]);
      const list = at.get(k);
      if (list) list.push(s);
      else at.set(k, [s]);
    }
  }
  const used = new Uint8Array(count);
  const lines: number[][] = [];
  for (let s0 = 0; s0 < count; s0++) {
    if (used[s0]) continue;
    used[s0] = 1;
    const line = [segs[4 * s0], segs[4 * s0 + 1], segs[4 * s0 + 2], segs[4 * s0 + 3]];
    // Grow from the tail, then reverse and grow from the other end.
    for (let pass = 0; pass < 2; pass++) {
      for (;;) {
        const x = line[line.length - 2];
        const y = line[line.length - 1];
        const next = (at.get(key(x, y)) ?? []).find((s) => !used[s]);
        if (next === undefined) break;
        used[next] = 1;
        const far = key(segs[4 * next], segs[4 * next + 1]) === key(x, y) ? 1 : 0; // the end that is not (x, y)
        line.push(segs[4 * next + 2 * far], segs[4 * next + 2 * far + 1]);
      }
      const rev: number[] = [];
      for (let i = line.length - 2; i >= 0; i -= 2) rev.push(line[i], line[i + 1]);
      line.splice(0, line.length, ...rev);
    }
    lines.push(line);
  }
  return lines;
}

/** The point of the lines `pts` (episode metres) nearest to `p`: where that isochrone stood closest to it. */
function nearestOn(pts: number[][], p: [number, number]): [number, number] {
  let best: [number, number] = p;
  let d = Infinity;
  for (const l of pts) {
    for (let i = 0; i < l.length; i += 2) {
      const e = Math.hypot(l[i] - p[0], l[i + 1] - p[1]);
      if (e < d) [d, best] = [e, [l[i], l[i + 1]]];
    }
  }
  return best;
}

const lengthOf = (l: number[]) => {
  let d = 0;
  for (let i = 2; i < l.length; i += 2) d += Math.hypot(l[i] - l[i - 2], l[i + 1] - l[i - 1]);
  return d;
};

/** Glow texture for the ignition markers (white, tinted by the material). */
const GLOW = (() => {
  const cv = document.createElement("canvas");
  cv.width = cv.height = 64;
  const ctx = cv.getContext("2d")!;
  const g = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
  g.addColorStop(0, "rgba(255,255,255,1)");
  g.addColorStop(0.25, "rgba(255,255,255,0.8)");
  g.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 64, 64);
  return new THREE.CanvasTexture(cv);
})();

export function FireHistory({ replay, info, playhead }: { replay: Replay; info: TerrainInfo; playhead: React.MutableRefObject<Playhead> }) {
  const { size } = useThree();
  const world = (x: number, y: number, lift = LIFT_M) => new THREE.Vector3(toWorldX(info, x), groundY(info, x, y) + lift * info.exaggeration, toWorldZ(info, y));

  const built = useMemo(() => {
    const { n, cell } = info;
    const field = new Float32Array(n * n);
    let start = Infinity;
    let last = -Infinity;
    let first = -1;
    for (let i = 0; i < n * n; i++) {
      const t = replay.igniteT[i];
      field[i] = t >= 0 ? t : Infinity;
      if (t >= 0 && t < start) [start, first] = [t, i];
      if (t > last) last = t;
    }
    if (first < 0) return null;
    const centre = (i: number): [number, number] => [((i % n) + 0.5) * cell, (Math.floor(i / n) + 0.5) * cell];
    const origin = centre(first);

    // Ignitions: the first cell, then any later cell lit far from every cell lit before it.
    const lit: number[] = [];
    for (let i = 0; i < n * n; i++) if (field[i] < Infinity) lit.push(i);
    lit.sort((a, b) => field[a] - field[b]);
    const ignitions: { at: [number, number]; minute: number; first: boolean }[] = [{ at: origin, minute: start, first: true }];
    const earlier: [number, number][] = [];
    for (const i of lit) {
      const p = centre(i);
      if (i !== first && ignitions.length < MAX_IGNITIONS && !earlier.some((q) => Math.hypot(q[0] - p[0], q[1] - p[1]) < NEW_IGNITION_GAP_M)) {
        ignitions.push({ at: p, minute: field[i], first: false });
      }
      earlier.push(p);
    }

    // Isochrones every STEP_MIN after the start, while the fire still grows.
    const levels: Level[] = [];
    const count = Math.floor((last - start) / STEP_MIN);
    for (let k = 1; k <= count; k++) {
      const minute = start + k * STEP_MIN;
      const all = joinSegments(marchingSquares(field, n, cell, minute));
      const longest = Math.max(0, ...all.map(lengthOf));
      const kept = all.filter((l) => lengthOf(l) >= Math.max(MIN_LINE_M, MIN_LINE_SHARE * longest));
      if (!kept.length) continue;
      // The head (V6b): the centre of the burned cell farthest from the ignition among the cells lit by this minute, read
      // straight from the recorded cells. A spot fire counts (the arrow then shows the jump), and so does a cell on the
      // window's edge, where an isochrone cannot be traced (an escaped fire): the same rule as the simulator-side
      // reference of web/scripts/spread-check.mjs.
      let head: [number, number] = origin;
      let best = -1;
      for (const i of lit) {
        if (field[i] > minute) break; // `lit` is sorted by minute
        const p = centre(i);
        const d = Math.hypot(p[0] - origin[0], p[1] - origin[1]);
        if (d > best) [best, head] = [d, p];
      }
      const color = EARLY.clone().lerp(LATE, count > 1 ? (k - 1) / (count - 1) : 1);
      const lines = kept.map((l) => {
        const pos: number[] = [];
        for (let i = 0; i < l.length; i += 2) {
          const v = world(l[i], l[i + 1]);
          pos.push(v.x, v.y, v.z);
        }
        const geo = new LineGeometry();
        geo.setPositions(pos);
        const line = new Line2(geo, new LineMaterial({ color: color.getHex(), linewidth: 2, dashed: true, dashSize: 30, gapSize: 18, transparent: true, opacity: 0.95, depthWrite: false }));
        line.computeLineDistances();
        line.renderOrder = 3;
        line.layers.set(SYMBOL_LAYER);
        line.visible = false;
        return line;
      });
      levels.push({ minute, lines, head, pts: all });
    }

    // Spread path: one segment per hour, from the previous isochrone (its point nearest the new head) to the new head.
    const froms: [number, number][] = levels.map((l, k) => (k === 0 ? origin : nearestOn(levels[k - 1].pts, l.head)));
    // An hour whose head did not move at least a cell further from the ignition is a stall: no arrow is drawn for it.
    const reach = (p: [number, number]) => Math.hypot(p[0] - origin[0], p[1] - origin[1]);
    const stalled = levels.map((l, k) => reach(l.head) - (k === 0 ? 0 : reach(levels[k - 1].head)) < cell);
    levels.forEach((l, k) => {
      if (stalled[k]) froms[k] = l.head; // a zero-length segment: nothing drawn
    });
    const pairs: number[] = [];
    levels.forEach((l, k) => {
      const a = world(froms[k][0], froms[k][1], LIFT_M + 1);
      const b = world(l.head[0], l.head[1], LIFT_M + 1);
      pairs.push(a.x, a.y, a.z, b.x, b.y, b.z);
    });
    let spread: LineSegments2 | null = null;
    if (levels.length) {
      const geo = new LineSegmentsGeometry();
      geo.setPositions(pairs);
      spread = new LineSegments2(geo, new LineMaterial({ color: new THREE.Color(SPREAD).getHex(), linewidth: 3.5, depthWrite: false }));
      spread.renderOrder = 4;
      spread.layers.set(SYMBOL_LAYER);
    }
    const arrow = new THREE.ShapeGeometry(new THREE.Shape([new THREE.Vector2(0, 1), new THREE.Vector2(-0.55, -0.6), new THREE.Vector2(0.55, -0.6)]));
    arrow.rotateX(-Math.PI / 2); // lie flat, tip towards −Z
    const arrowMat = new THREE.MeshBasicMaterial({ color: SPREAD, depthWrite: false, side: THREE.DoubleSide });
    const arrows = levels.map((l, k) => {
      const a = froms[k];
      const b = l.head;
      const m = new THREE.Mesh(arrow, arrowMat);
      m.position.copy(world((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, LIFT_M + 2));
      m.rotation.y = Math.atan2(-(b[0] - a[0]), -(b[1] - a[1])); // tip (−Z) along a → b
      m.scale.setScalar(Math.min(24, Math.max(10, Math.hypot(b[0] - a[0], b[1] - a[1]) * 0.12)));
      m.renderOrder = 5;
      m.layers.set(SYMBOL_LAYER);
      m.visible = false;
      return m;
    });
    const drawn = levels.map((l, k) => ({ x: l.head[0], y: l.head[1], minute: l.minute, fromX: froms[k][0], fromY: froms[k][1], stalled: stalled[k] }));
    return { levels, spread, arrows, arrow, arrowMat, ignitions, drawn, stalled };
  }, [replay, info]);

  useEffect(() => {
    SCENE_HISTORY.path = built?.drawn ?? []; // for the spread-path check (V6b), via window.__viewer.spreadPath()
  }, [built]);

  useEffect(() => {
    if (!built) return;
    for (const l of built.levels) for (const line of l.lines) line.material.resolution.set(size.width, size.height);
    built.spread?.material.resolution.set(size.width, size.height);
  }, [built, size]);
  useEffect(
    () => () => {
      if (!built) return;
      for (const l of built.levels) {
        for (const line of l.lines) {
          line.geometry.dispose();
          line.material.dispose();
        }
      }
      built.spread?.geometry.dispose();
      built.spread?.material.dispose();
      built.arrow.dispose();
      built.arrowMat.dispose();
    },
    [built],
  );

  const levelLabels = useRef<(HTMLDivElement | null)[]>([]);
  const ignitionLabels = useRef<(HTMLDivElement | null)[]>([]);
  const glows = useRef<(THREE.Sprite | null)[]>([]);
  useFrame(({ clock: c }) => {
    if (!built) return;
    const i = Math.min(replay.frames.length - 1, Math.floor(playhead.current.position));
    const now = replay.frames[i].t + (playhead.current.position - i);
    let shown = 0;
    built.levels.forEach((l, k) => {
      const on = l.minute <= now;
      for (const line of l.lines) line.visible = on;
      built.arrows[k].visible = on && !built.stalled[k];
      const el = levelLabels.current[k];
      if (el) el.style.display = on ? "" : "none";
      if (on) shown++;
    });
    if (built.spread) {
      built.spread.visible = shown > 0;
      built.spread.geometry.instanceCount = shown;
    }
    built.ignitions.forEach((g, k) => {
      const on = g.minute <= now;
      const el = ignitionLabels.current[k];
      if (el) el.style.display = on ? "" : "none";
      const s = glows.current[k];
      if (s) {
        s.visible = on;
        s.scale.setScalar((g.first ? 28 : 18) * (1 + 0.12 * Math.sin(c.elapsedTime * 3 + k)));
      }
    });
  });

  if (!built) return null;
  return (
    <group>
      {built.levels.map((l, k) => (
        <group key={l.minute}>
          {l.lines.map((line, j) => (
            <primitive key={j} object={line} />
          ))}
          <primitive object={built.arrows[k]} />
          <group position={world(l.head[0], l.head[1], 14)}>
            <Html center zIndexRange={[8, 0]} style={{ pointerEvents: "none" }}>
              <div ref={(d) => (levelLabels.current[k] = d)} style={{ display: "none" }}>
                <div className="place-label">
                  {clock(replay, l.minute)}
                  <span className="place-label-sub">perimeter · T+{Math.round((l.minute - built.ignitions[0].minute) / 60)} h</span>
                </div>
              </div>
            </Html>
          </group>
        </group>
      ))}
      {built.spread && <primitive object={built.spread} />}
      {built.ignitions.map((g, k) => (
        <group key={k} position={world(g.at[0], g.at[1], 6)}>
          <sprite ref={(s) => { glows.current[k] = s; s?.layers.set(SYMBOL_LAYER); }} renderOrder={6} visible={false}>
            <spriteMaterial map={GLOW} color={g.first ? "#ff5a1f" : "#ff9a3c"} transparent depthWrite={false} blending={THREE.AdditiveBlending} />
          </sprite>
          <group position={[0, 30, 0]}>
            <Html center zIndexRange={[8, 0]} style={{ pointerEvents: "none" }}>
              <div ref={(d) => (ignitionLabels.current[k] = d)} style={{ display: "none" }}>
                <div className="place-label">
                  {g.first ? "Ignition" : "New ignition"}
                  <span className="place-label-sub">{clock(replay, g.minute)}{g.first ? "" : " · spot or new fire"}</span>
                </div>
              </div>
            </Html>
          </group>
        </group>
      ))}
    </group>
  );
}

/** The highest summits of the window, labelled with their elevation. */
export function Peaks({ info }: { info: TerrainInfo }) {
  const peaks = useMemo(() => {
    const { n, heights } = info;
    const found: { r: number; c: number; h: number }[] = [];
    for (let r = PEAK_RADIUS; r < n - PEAK_RADIUS; r += 2) {
      for (let c = PEAK_RADIUS; c < n - PEAK_RADIUS; c += 2) {
        const h = heights[r * n + c];
        let top = true;
        let low = h;
        for (let dr = -PEAK_RADIUS; dr <= PEAK_RADIUS && top; dr += 2) {
          for (let dc = -PEAK_RADIUS; dc <= PEAK_RADIUS; dc += 2) {
            const v = heights[(r + dr) * n + c + dc];
            if (v > h) {
              top = false;
              break;
            }
            low = Math.min(low, v);
          }
        }
        if (top && h - low >= PEAK_RISE_M) found.push({ r, c, h });
      }
    }
    found.sort((a, b) => b.h - a.h);
    const kept: typeof found = [];
    for (const p of found) if (kept.length < MAX_PEAKS && !kept.some((q) => Math.hypot(q.r - p.r, q.c - p.c) < PEAK_RADIUS * 2)) kept.push(p);
    return kept.map((p) => {
      const x = (p.c + 0.5) * info.cell;
      const y = (p.r + 0.5) * info.cell;
      return { pos: new THREE.Vector3(toWorldX(info, x), groundY(info, x, y) + 25, toWorldZ(info, y)), h: p.h };
    });
  }, [info]);
  return (
    <group>
      {peaks.map((p, k) => (
        <group key={k} position={p.pos}>
          <Html center zIndexRange={[7, 0]} style={{ pointerEvents: "none" }}>
            <div className="place-label">▲ {Math.round(p.h).toLocaleString("en-US")} m</div>
          </Html>
        </group>
      ))}
    </group>
  );
}
