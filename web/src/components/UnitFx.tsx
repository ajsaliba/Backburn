// Things around a unit that make its motion readable (D127, viewer only — the physics never sees them):
// - RouteLine: the followed unit's whole recorded route, draped on the ground like a GPS track. Solid and faint
//   behind it (where it has been), dashed and bright ahead (where the recording says it goes next; the dashes flow
//   in the direction of travel). It is the recorded `path` (lib/tracks.ts), never a route the viewer computes (D98).
// - Downwash: a helicopter low over the ground blows dust out in rings from under the rotor.
// - DustTrail: an engine on a dirt track (or off the road) raises a dust cloud behind it; paved roads stay clean.

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { Line2 } from "three/examples/jsm/lines/Line2.js";
import { LineGeometry } from "three/examples/jsm/lines/LineGeometry.js";
import { LineMaterial } from "three/examples/jsm/lines/LineMaterial.js";
import type { CameraBus } from "../lib/camera";
import { TRACK, type RoadNet } from "../lib/roads";
import { SYMBOL_LAYER } from "../lib/selection";
import { SKY } from "../lib/sky";
import { groundY, onMap, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import { arcAt, type Track } from "../lib/tracks";
import type { Playhead } from "./Director";

const ROUTE_STEP_M = 20; // route resampled this often, so it follows the relief between recorded points
const ROUTE_LIFT_M = 3; // above the ground, so the terrain does not hide it
const DASH_M = 30; // dash + gap of the route ahead (world metres)

/** Fuzzy ring of dust (alpha only), shared by the downwash and the trail puffs. */
function dustTexture(ring: boolean): THREE.CanvasTexture {
  const cv = document.createElement("canvas");
  cv.width = cv.height = 128;
  const ctx = cv.getContext("2d")!;
  let seed = 7;
  const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  for (let k = 0; k < 140; k++) {
    // Many soft blobs: on a ring for the downwash, anywhere in a disc for a puff.
    const a = rand() * Math.PI * 2;
    const r = ring ? 40 + rand() * 18 : rand() * 34;
    const x = 64 + Math.cos(a) * r;
    const y = 64 + Math.sin(a) * r;
    const g = ctx.createRadialGradient(x, y, 0, x, y, 10 + rand() * 12);
    g.addColorStop(0, "rgba(255,255,255,0.16)");
    g.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 128, 128);
  }
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}
const DUST_RING = dustTexture(true);
const DUST_PUFF = dustTexture(false);
const DUST_COLOR = new THREE.Color("#b8a382"); // dry Lebanese summer soil

// ---------- route

export function RouteLine({ track, info, color, playhead, owner, bus }: {
  track: Track;
  info: TerrainInfo;
  color: string;
  playhead: React.MutableRefObject<Playhead>;
  owner: React.RefObject<THREE.Group>; // the unit's scene object: the route shows while the camera follows it
  bus: CameraBus;
}) {
  const { size } = useThree();
  const route = useMemo(() => {
    // Resample the recorded path every ROUTE_STEP_M on the ground; keep each point's arc length (same as track.cum
    // along straight pieces), so the playhead's arc length tells which point the unit has reached.
    const { path, cum } = track;
    const pts: number[] = [];
    const arc: number[] = [];
    const push = (x: number, y: number, s: number) => {
      pts.push(toWorldX(info, x), groundY(info, x, y) + ROUTE_LIFT_M * info.exaggeration, toWorldZ(info, y));
      arc.push(s);
    };
    const count = path.length / 2;
    if (count) push(path[0], path[1], 0);
    for (let k = 1; k < count; k++) {
      const [x0, y0, x1, y1] = [path[2 * k - 2], path[2 * k - 1], path[2 * k], path[2 * k + 1]];
      const len = cum[k] - cum[k - 1];
      const steps = Math.max(1, Math.ceil(len / ROUTE_STEP_M));
      for (let j = 1; j <= steps; j++) push(x0 + ((x1 - x0) * j) / steps, y0 + ((y1 - y0) * j) / steps, cum[k - 1] + (len * j) / steps);
    }
    if (arc.length < 2) return null;
    // The route ahead is drawn from the END backwards, so "show only the last k segments" = instanceCount k.
    const reversed: number[] = [];
    for (let i = pts.length - 3; i >= 0; i -= 3) reversed.push(pts[i], pts[i + 1], pts[i + 2]);
    const pastGeo = new LineGeometry();
    pastGeo.setPositions(pts);
    const aheadGeo = new LineGeometry();
    aheadGeo.setPositions(reversed);
    const past = new Line2(pastGeo, new LineMaterial({ color, linewidth: 2, transparent: true, opacity: 0.5, depthWrite: false }));
    const ahead = new Line2(aheadGeo, new LineMaterial({ color, linewidth: 3.5, dashed: true, dashSize: DASH_M * 0.6, gapSize: DASH_M * 0.4, depthWrite: false }));
    ahead.computeLineDistances();
    for (const l of [past, ahead]) {
      l.visible = false;
      l.renderOrder = 4;
      l.layers.set(SYMBOL_LAYER); // a map symbol: not in the sensor picture
    }
    return { past, ahead, arc: Float32Array.from(arc), segments: arc.length - 1 };
  }, [track, info, color]);

  useEffect(() => {
    if (!route) return;
    for (const l of [route.past, route.ahead]) l.material.resolution.set(size.width, size.height);
  }, [route, size]);
  useEffect(
    () => () => {
      if (!route) return;
      for (const l of [route.past, route.ahead]) {
        l.geometry.dispose();
        l.material.dispose();
      }
    },
    [route],
  );

  useFrame((_, dt) => {
    if (!route) return;
    const shown = bus.follow !== null && bus.follow === owner.current;
    route.past.visible = route.ahead.visible = shown;
    if (!shown) return;
    // First resampled point beyond the unit (binary search on arc length).
    const s = arcAt(track, playhead.current.position);
    let lo = 0;
    let hi = route.arc.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (route.arc[mid] < s) lo = mid + 1;
      else hi = mid;
    }
    route.past.geometry.instanceCount = lo; // segments 0 … lo − 1
    route.ahead.geometry.instanceCount = route.segments - lo + 1; // segments lo − 1 … end (one overlaps)
    route.ahead.material.dashOffset += dt * 20; // dashes flow towards the route's end = the way the unit goes
  });

  if (!route) return null;
  return (
    <>
      <primitive object={route.past} />
      <primitive object={route.ahead} />
    </>
  );
}

// ---------- helicopter downwash

const DOWNWASH_AGL_M = 35; // 🔴 visual: dust lifts below about 2.5 rotor diameters
const RINGS = 2;

/** Two rings of dust that grow out from under the rotor and fade; placed by the parent at ground level. */
export function Downwash({ amount }: { amount: React.MutableRefObject<number> }) {
  const rings = useRef<(THREE.Mesh | null)[]>([]);
  const mats = useMemo(
    () => Array.from({ length: RINGS }, () => new THREE.MeshBasicMaterial({ map: DUST_RING, color: DUST_COLOR, transparent: true, opacity: 0, depthWrite: false })),
    [],
  );
  useEffect(() => () => mats.forEach((m) => m.dispose()), [mats]);
  useFrame(({ clock }) => {
    const a = amount.current;
    rings.current.forEach((ring, k) => {
      if (!ring) return;
      ring.visible = a > 0.01;
      if (!ring.visible) return;
      const f = (clock.elapsedTime * 0.7 + k / RINGS) % 1; // 0 → 1 over ~1.4 s
      ring.scale.setScalar(14 + 46 * f); // from the rotor disc (14 m) out to ~60 m
      ring.rotation.z = clock.elapsedTime * 0.3 + k;
      mats[k].opacity = a * 0.55 * (1 - f) * Math.min(1, f * 5) * (0.35 + 0.65 * SKY.day);
    });
  });
  return (
    <group rotation={[-Math.PI / 2, 0, 0]}>
      {mats.map((m, k) => (
        <mesh key={k} ref={(r) => (rings.current[k] = r)} material={m} visible={false}>
          <planeGeometry args={[1, 1]} />
        </mesh>
      ))}
    </group>
  );
}

/** Downwash strength 0–1 for a helicopter `agl` metres above the ground with rotor speed `spin`. */
export const downwashAmount = (agl: number, spin: number) => THREE.MathUtils.clamp(1 - agl / DOWNWASH_AGL_M, 0, 1) * THREE.MathUtils.smoothstep(spin, 0.4, 0.9);

// ---------- engine dust trail

const PUFFS = 14;
const PUFF_LIFE_S = 3;
const PUFF_EVERY_S = 0.15;
const MIN_SPEED = 1.5; // m of track per real second before dust shows (a crawling truck raises none)

/**
 * Dust puffs behind an engine driving on a dirt track or off the road. The parent writes where the rear of the truck
 * is and how fast it moves (`at`, world coordinates; `speed` in m per real second) every frame; this keeps a small
 * pool of puffs that grow, rise and fade.
 */
export function DustTrail({ at, roads, info }: { at: React.MutableRefObject<{ x: number; y: number; wx: number; wy: number; wz: number; speed: number }>; roads: RoadNet; info: TerrainInfo }) {
  const sprites = useRef<(THREE.Sprite | null)[]>([]);
  const state = useMemo(() => ({ age: new Float32Array(PUFFS).fill(PUFF_LIFE_S), next: 0, timer: 0 }), []);
  const mats = useMemo(
    () => Array.from({ length: PUFFS }, () => new THREE.SpriteMaterial({ map: DUST_PUFF, color: DUST_COLOR, transparent: true, opacity: 0, depthWrite: false })),
    [],
  );
  useEffect(() => () => mats.forEach((m) => m.dispose()), [mats]);
  useFrame((_, dt) => {
    const p = at.current;
    // Dust only on unpaved ground inside the window (outside it the map has no road classes).
    let dusty = false;
    if (p.speed > MIN_SPEED && onMap(info, p.x, p.y)) {
      const cls = roads.cellClass[Math.floor(p.y / info.cell) * info.n + Math.floor(p.x / info.cell)];
      dusty = cls === 0 || cls === TRACK;
    }
    state.timer += dt;
    if (dusty && state.timer > PUFF_EVERY_S) {
      state.timer = 0;
      const k = state.next;
      state.next = (k + 1) % PUFFS;
      state.age[k] = 0;
      sprites.current[k]?.position.set(p.wx, p.wy + 1.2, p.wz);
    }
    for (let k = 0; k < PUFFS; k++) {
      const s = sprites.current[k];
      if (!s) continue;
      state.age[k] += dt;
      const f = state.age[k] / PUFF_LIFE_S;
      s.visible = f < 1;
      if (!s.visible) continue;
      s.scale.setScalar(3 + 9 * f);
      s.position.y += dt * 0.8;
      mats[k].opacity = 0.45 * (1 - f) * (0.35 + 0.65 * SKY.day);
    }
  });
  return (
    <group>
      {mats.map((m, k) => (
        <sprite key={k} ref={(s) => (sprites.current[k] = s)} material={m} visible={false} />
      ))}
    </group>
  );
}
