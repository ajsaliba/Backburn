// Brain mode in the 3D scene (D241): what the commander's network decided, drawn on the terrain.
//  - the explained unit's probability for each of the 64 sectors, draped over the ground (brighter = more likely;
//    the chosen sector outlined, masked sectors left clear);
//  - one arc per unit from where it stood when the order was given to the centre of its ordered sector.
// Everything comes from the brain trace (lib/brain.ts) and the recorded frames; nothing is routed or guessed.
// Rebuilt only when the decision or the explained unit changes (no allocation in a plain frame).

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { Line2 } from "three/examples/jsm/lines/Line2.js";
import { LineGeometry } from "three/examples/jsm/lines/LineGeometry.js";
import { LineMaterial } from "three/examples/jsm/lines/LineMaterial.js";
import { brainBus, decisionAt } from "../lib/brain";
import type { Replay } from "../lib/replay";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

const SUB = 6; // sub-quads per sector side, so the drape follows the relief
const LIFT = 8; // metres above the ground (no z-fighting with the terrain)
const ARC_PTS = 24;
const MAX_UNITS = 13;
// Brain mode's own colours (the drape is a data layer over the map, the same in both themes):
const HEAT_LO = new THREE.Color("#3b2a6b"); // unlikely: dim violet
const HEAT_HI = new THREE.Color("#f5c400"); // likely: Nomex yellow, the interface accent
const TMP = new THREE.Color();
const TYPE_COLOUR: Record<string, string> = { heli: "#f2c94c", engine: "#e85d3a", handcrew: "#d9894a", drone: "#56ccf2" };

export default function BrainOverlay({ info, replay, playhead }: { info: TerrainInfo; replay: Replay; playhead: React.MutableRefObject<Playhead> }) {
  const size = useThree((s) => s.size);
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const side = 8;
  const sectorM = (info.n / side) * info.cell;

  // The drape: 64 sectors × SUB² quads, non-indexed so each sector has its own colour.
  const drape = useMemo(() => {
    const pos: number[] = [];
    const sec: number[] = [];
    for (let s = 0; s < side * side; s++) {
      const x0 = (s % side) * sectorM;
      const y0 = Math.floor(s / side) * sectorM;
      const step = sectorM / SUB;
      for (let i = 0; i < SUB; i++)
        for (let j = 0; j < SUB; j++) {
          const xa = x0 + j * step + 1.5; // a small gap between sectors reads as the grid
          const xb = x0 + (j + 1) * step - (j === SUB - 1 ? 1.5 : 0);
          const ya = y0 + i * step + 1.5;
          const yb = y0 + (i + 1) * step - (i === SUB - 1 ? 1.5 : 0);
          const v = (x: number, y: number) => {
            pos.push(toWorldX(info, x), groundY(info, x, y) + LIFT, toWorldZ(info, y));
            sec.push(s);
          };
          v(xa, ya); v(xa, yb); v(xb, ya);
          v(xb, ya); v(xa, yb); v(xb, yb);
        }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("color", new THREE.Float32BufferAttribute(new Float32Array((pos.length / 3) * 4), 4));
    return { geometry: g, sector: Int16Array.from(sec) };
  }, [info, sectorM]);

  // The chosen sector's outline (closed loop on the ground) and the arcs, as fat lines.
  const lines = useMemo(() => {
    const outline = new Line2(new LineGeometry(), new LineMaterial({ color: 0xf5c400, linewidth: 3, transparent: true, depthWrite: false }));
    const arcs = Array.from({ length: MAX_UNITS }, () => new Line2(new LineGeometry(), new LineMaterial({ color: 0xffffff, linewidth: 2, transparent: true, opacity: 0.9, depthWrite: false })));
    outline.renderOrder = 6;
    arcs.forEach((a) => (a.renderOrder = 6));
    return { outline, arcs };
  }, []);
  useEffect(() => {
    for (const l of [lines.outline, ...lines.arcs]) (l.material as LineMaterial).resolution.set(size.width, size.height);
  }, [lines, size]);
  useEffect(() => () => {
    drape.geometry.dispose();
    for (const l of [lines.outline, ...lines.arcs]) {
      l.geometry.dispose();
      (l.material as LineMaterial).dispose();
    }
  }, [drape, lines]);

  const group = useRef<THREE.Group>(null);
  const mesh = useRef<THREE.Mesh>(null);
  const key = useRef("");

  // The camera's view moves left by half the panel (brainBus.shift), so what it looks at is centred beside the panel.
  const shifted = useRef(-1);
  useEffect(() => () => {
    camera.clearViewOffset();
    shifted.current = -1;
  }, [camera]);

  useFrame(() => {
    const want = brainBus.on ? brainBus.shift : 0;
    if (want !== shifted.current || (want && camera.view && camera.view.fullWidth !== size.width)) {
      shifted.current = want;
      if (want) camera.setViewOffset(size.width, size.height, want, 0, size.width, size.height);
      else camera.clearViewOffset();
    }
    const trace = brainBus.trace;
    if (group.current) group.current.visible = !!trace && brainBus.on;
    if (!trace || !brainBus.on) return;
    const frame = replay.frames[Math.min(replay.frames.length - 1, Math.floor(playhead.current.position))];
    const k = decisionAt(trace, frame.t);
    const now = `${k}:${brainBus.slot}`;
    if (now === key.current) return;
    key.current = now;
    const d = trace.decisions[k];
    const unit = d.units.find((u) => u.slot === brainBus.slot) ?? d.units[0];

    // Drape colours: probability → colour and opacity (√p so the small but real chances still show).
    const col = drape.geometry.getAttribute("color") as THREE.BufferAttribute;
    const arr = col.array as Float32Array;
    const peak = Math.max(...unit.sector_probs) || 1;
    const c = TMP;
    for (let v = 0; v < drape.sector.length; v++) {
      const p = unit.sector_probs[drape.sector[v]] / peak;
      c.copy(HEAT_LO).lerp(HEAT_HI, Math.sqrt(p));
      arr[v * 4] = c.r;
      arr[v * 4 + 1] = c.g;
      arr[v * 4 + 2] = c.b;
      arr[v * 4 + 3] = unit.sector_probs[drape.sector[v]] > 0 ? 0.12 + 0.5 * Math.sqrt(p) : 0;
    }
    col.needsUpdate = true;

    // Outline of the chosen sector, along the ground.
    const sx = (unit.sector % side) * sectorM;
    const sy = Math.floor(unit.sector / side) * sectorM;
    const ring: number[] = [];
    const corners = [[sx, sy], [sx + sectorM, sy], [sx + sectorM, sy + sectorM], [sx, sy + sectorM], [sx, sy]];
    for (let e = 0; e < 4; e++)
      for (let q = 0; q < 12; q++) {
        const [ax, ay] = corners[e];
        const [bx, by] = corners[e + 1];
        const x = ax + ((bx - ax) * q) / 12;
        const y = ay + ((by - ay) * q) / 12;
        ring.push(toWorldX(info, x), groundY(info, x, y) + LIFT + 2, toWorldZ(info, y));
      }
    ring.push(ring[0], ring[1], ring[2]);
    (lines.outline.geometry as LineGeometry).setPositions(ring);
    lines.outline.computeLineDistances();

    // Arcs: from the unit's recorded position at the decision minute to its ordered sector's centre.
    const at = replay.frames.find((f) => f.t === d.t) ?? frame;
    lines.arcs.forEach((arc, i) => {
      const u = d.units[i];
      const pos = u && at.units.find((e) => e.id === u.id);
      arc.visible = !!pos;
      if (!u || !pos) return;
      const tx = ((u.sector % side) + 0.5) * sectorM;
      const ty = (Math.floor(u.sector / side) + 0.5) * sectorM;
      const dist = Math.hypot(tx - pos.x, ty - pos.y);
      const pts: number[] = [];
      for (let q = 0; q <= ARC_PTS; q++) {
        const s = q / ARC_PTS;
        const x = pos.x + (tx - pos.x) * s;
        const y = pos.y + (ty - pos.y) * s;
        const h = Math.sin(Math.PI * s) * Math.min(600, 80 + dist * 0.25); // an arc, higher for a longer order
        pts.push(toWorldX(info, x), groundY(info, x, y) + LIFT + 10 + h, toWorldZ(info, y));
      }
      (arc.geometry as LineGeometry).setPositions(pts);
      const m = arc.material as LineMaterial;
      const selected = u.slot === unit.slot;
      m.color.set(TYPE_COLOUR[u.type] ?? "#ffffff");
      m.linewidth = selected ? 4 : 2;
      m.opacity = selected ? 1 : 0.55;
    });
  });

  return (
    <group ref={group} visible={false}>
      <mesh ref={mesh} geometry={drape.geometry} renderOrder={5}>
        <meshBasicMaterial vertexColors transparent depthWrite={false} toneMapped={false} side={THREE.DoubleSide} />
      </mesh>
      <primitive object={lines.outline} />
      {lines.arcs.map((a, i) => (
        <primitive key={i} object={a} />
      ))}
    </group>
  );
}
