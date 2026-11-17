// Fire lines (V3): the strip a crew cuts on the LINE order, drawn on the ground and growing cell by cell.
//
// The simulator records one `firebreak` event per cell, in the minute the cell is finished (src/units/crew.py and
// engine.py), with the unit that cut it; the cell is FIREBREAK in that frame (the overlay and the truth view show it
// there). This layer only adds the physical line: a scraped strip of mineral soil inside a wider cleared band, through
// the cell along the line, joined to its neighbouring cut cells (whichever crew cut them).
//
// When it grows (viewer timing, inside the record): from the first minute the cutting crew stands at the cell (since its
// previous cut) to the recorded minute, the strip extends across the cell, so at the recorded frame the cell is
// complete. If the crew was never recorded at the cell before, it grows during that one minute. Nothing is drawn before
// the crew starts on it, nothing is drawn where no cell was cut.
//
// One mesh per layer, built once per episode; a per-vertex "reveal" playhead position and one uniform (uNow) per frame
// decide what is shown, so playing, scrubbing and rewinding cost nothing. Hidden in the 2D map (the overlay shows it).
// Sizes 🔴 viewer assumptions (docs/knowledge/assumptions.md): scraped 1.2 m, cleared 3 m (hand line: 0.6–1.2 m
// scraped to mineral soil, a few metres of fuel cleared beside it).

import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import type { EpisodeEvent } from "../lib/episode";
import type { Replay } from "../lib/replay";
import { meshGroundY } from "../lib/roads";
import { mulberry32, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

const SCRAPED_M = 1.2;
const CLEARED_M = 3.0;
const STEP_M = 2.5; // resampling along the line (terrain mesh vertices are 10 m apart)
const NEAR_M = 25; // the crew counts as "at the cell" within this distance of its centre (half a cell diagonal + a bit)
const LINK_M = 45; // two cuts of the same crew this close are neighbours on one line (a diagonal step is 42 m)
const HALF_CELL_M = 15;

interface Cut {
  x: number;
  y: number;
  unit: string;
  frame: number; // the frame that records it (the cell is complete there)
  start: number; // the playhead position where the crew starts cutting it
}

/** Every recorded cut with the moment its crew started on it. */
function collectCuts(replay: Replay): Cut[] {
  const frames = replay.frames;
  const ids = frames[0].units.map((u) => u.id);
  const cuts: Cut[] = [];
  const last = new Map<string, number>(); // the crew's previous cut frame
  for (let fi = 1; fi < frames.length; fi++) {
    for (const e of frames[fi].events as EpisodeEvent[]) {
      if (e.type !== "firebreak" || !e.unit) continue;
      const ui = ids.indexOf(e.unit);
      let k = fi - 1;
      if (ui >= 0) {
        const near = (f: number) => {
          const u = frames[f].units[ui];
          const wx = u.crew ? u.crew.x : u.x;
          const wy = u.crew ? u.crew.y : u.y;
          return Math.hypot(wx - e.x, wy - e.y) < NEAR_M;
        };
        const floor = Math.max(0, last.get(e.unit) ?? 0);
        if (near(fi - 1)) while (k - 1 >= floor && near(k - 1)) k--;
      }
      cuts.push({ x: e.x, y: e.y, unit: e.unit, frame: fi, start: k });
      last.set(e.unit, fi);
    }
  }
  return cuts;
}

/** Two ribbons (cleared band, scraped strip) through every cut cell, with the reveal position at each vertex. */
function buildLines(cuts: Cut[], info: TerrainInfo): { cleared: THREE.BufferGeometry; scraped: THREE.BufferGeometry } | null {
  if (!cuts.length) return null;
  const layers = [
    { width: CLEARED_M, lift: 0.1, pos: [] as number[], reveal: [] as number[], index: [] as number[] },
    { width: SCRAPED_M, lift: 0.16, pos: [] as number[], reveal: [] as number[], index: [] as number[] },
  ];
  const rand = mulberry32(31);
  {
    cuts.forEach((c) => {
      // Its neighbours on the line: the (up to two) nearest other cut cells within LINK_M, whoever cut them (two crews
      // often cut one line from both ends). The strip grows from the side cut first towards the other.
      const near = cuts
        .filter((o) => o !== c && Math.hypot(o.x - c.x, o.y - c.y) < LINK_M)
        .sort((a, b) => Math.hypot(a.x - c.x, a.y - c.y) - Math.hypot(b.x - c.x, b.y - c.y))
        .slice(0, 2)
        .sort((a, b) => a.frame - b.frame);
      let prev: Cut | null = near[0] ?? null;
      let next: Cut | null = near[1] ?? null;
      if (prev && !next && prev.frame > c.frame) [prev, next] = [null, prev]; // the only neighbour came later: grow towards it
      let dx = (next ? next.x : c.x) - (prev ? prev.x : c.x);
      let dy = (next ? next.y : c.y) - (prev ? prev.y : c.y);
      const len = Math.hypot(dx, dy);
      [dx, dy] = len > 0 ? [dx / len, dy / len] : [1, 0];
      // From half-way to the previous cut to half-way to the next one, so neighbouring cells join without a gap.
      const ax = prev ? (prev.x + c.x) / 2 : c.x - dx * HALF_CELL_M;
      const ay = prev ? (prev.y + c.y) / 2 : c.y - dy * HALF_CELL_M;
      const bx = next ? (next.x + c.x) / 2 : c.x + dx * HALF_CELL_M;
      const by = next ? (next.y + c.y) / 2 : c.y + dy * HALF_CELL_M;
      const steps = Math.max(2, Math.ceil(Math.hypot(bx - ax, by - ay) / STEP_M));
      for (const layer of layers) {
        const base = layer.pos.length / 3;
        for (let s = 0; s <= steps; s++) {
          const f = s / steps;
          const px = ax + (bx - ax) * f;
          const py = ay + (by - ay) * f;
          // The line follows the ground; its edge is a little uneven (dug by hand), never wider than its cell.
          const half = (layer.width / 2) * (0.85 + 0.3 * rand());
          for (const side of [-1, 1]) {
            const x = px - dy * half * side;
            const y = py + dx * half * side;
            layer.pos.push(toWorldX(info, x), meshGroundY(info, x, y) + layer.lift * info.exaggeration, toWorldZ(info, y));
            layer.reveal.push(c.start + (c.frame - c.start) * f);
          }
          if (s > 0) {
            const v = base + 2 * s;
            layer.index.push(v - 2, v, v - 1, v - 1, v, v + 1);
          }
        }
      }
    });
  }
  const geometry = (l: (typeof layers)[number]) => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(l.pos, 3));
    g.setAttribute("aReveal", new THREE.Float32BufferAttribute(l.reveal, 1));
    g.setIndex(l.index);
    g.computeVertexNormals();
    return g;
  };
  return { cleared: geometry(layers[0]), scraped: geometry(layers[1]) };
}

/** A ground material that hides every fragment the playhead has not reached yet (aReveal > uNow). */
function lineMaterial(color: string, offset: number, now: { value: number }): THREE.MeshStandardMaterial {
  const m = new THREE.MeshStandardMaterial({ color, roughness: 1, polygonOffset: true, polygonOffsetFactor: offset, polygonOffsetUnits: offset, side: THREE.DoubleSide });
  m.onBeforeCompile = (shader) => {
    shader.uniforms.uNow = now;
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nattribute float aReveal;\nvarying float vReveal;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvReveal = aReveal;");
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nuniform float uNow;\nvarying float vReveal;")
      .replace("void main() {", "void main() {\n  if (vReveal > uNow) discard;");
  };
  return m;
}

export default function FireLines({ replay, info, playhead }: { replay: Replay; info: TerrainInfo; playhead: React.MutableRefObject<Playhead> }) {
  const now = useMemo(() => ({ value: 0 }), []);
  const built = useMemo(() => buildLines(collectCuts(replay), info), [replay, info]);
  // Dug earth: the cleared band a darker trampled brown, the scraped strip pale limestone soil (Mount Lebanon).
  const mats = useMemo(() => ({ cleared: lineMaterial("#3f342a", -3, now), scraped: lineMaterial("#7a6650", -4, now) }), [now]);
  useEffect(
    () => () => {
      built?.cleared.dispose();
      built?.scraped.dispose();
    },
    [built],
  );
  useEffect(
    () => () => {
      mats.cleared.dispose();
      mats.scraped.dispose();
    },
    [mats],
  );
  useFrame(() => {
    now.value = playhead.current.position;
  });
  if (!built) return null;
  return (
    <group>
      <mesh geometry={built.cleared} material={mats.cleared} receiveShadow renderOrder={1} />
      <mesh geometry={built.scraped} material={mats.scraped} receiveShadow renderOrder={1} />
    </group>
  );
}
