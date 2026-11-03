// Wind streamlines over the window (D131, viewer only, Display → Wind): thin white streaks that drift with the
// recorded wind of the current frame (speed and "from" direction, the same wind the simulator used; it is uniform
// over the window). Each streak is the recent path of a particle, fading towards its tail.
// 🔴 Visual: particles move WIND_SPEEDUP (60) × faster than the real wind (at true speed a 5 m/s wind crosses the 5.76 km
// window in 19 minutes of real time, too slow to read); a slight meander is added so parallel streaks do not look
// like a grid. Heights follow the ground, so streaks flow over ridges and down valleys.

import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { fbm } from "../lib/noise";
import type { Replay } from "../lib/replay";
import { SYMBOL_LAYER } from "../lib/selection";
import { groundY, mulberry32, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

const STREAKS = 320;
const TRAIL = 18; // points per streak (its recent positions)
const SAMPLE_S = 0.1; // real seconds between two trail points
const WIND_SPEEDUP = 60;
const LIFT_M = 25; // above the ground
const LIFE_S = 6; // a particle is re-seeded after this, so the field stays even

export default function WindFlow({ replay, info, playhead }: { replay: Replay; info: TerrainInfo; playhead: React.MutableRefObject<Playhead> }) {
  const kit = useMemo(() => {
    const size = info.n * info.cell;
    const rand = mulberry32(17);
    const positions = new Float32Array(STREAKS * (TRAIL - 1) * 2 * 3); // line segments between trail points
    const colors = new Float32Array(STREAKS * (TRAIL - 1) * 2 * 4); // RGBA: alpha fades to the tail
    const trail = new Float32Array(STREAKS * TRAIL * 3); // world positions, newest first
    const head = new Float32Array(STREAKS * 2); // episode metres
    const age = new Float32Array(STREAKS);
    const seed = (k: number) => {
      head[2 * k] = rand() * size;
      head[2 * k + 1] = rand() * size;
      age[k] = rand() * LIFE_S;
      const wy = groundY(info, head[2 * k], head[2 * k + 1]) + LIFT_M * info.exaggeration;
      for (let j = 0; j < TRAIL; j++) trail.set([toWorldX(info, head[2 * k]), wy, toWorldZ(info, head[2 * k + 1])], 3 * (k * TRAIL + j));
    };
    for (let k = 0; k < STREAKS; k++) seed(k);
    for (let k = 0; k < STREAKS; k++) {
      for (let j = 0; j < TRAIL - 1; j++) {
        const base = 8 * (k * (TRAIL - 1) + j);
        const a0 = 0.9 * (1 - j / (TRAIL - 1));
        const a1 = 0.9 * (1 - (j + 1) / (TRAIL - 1));
        colors.set([1, 1, 1, a0, 1, 1, 1, a1], base);
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geo.setAttribute("color", new THREE.BufferAttribute(colors, 4));
    const mat = new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false });
    const lines = new THREE.LineSegments(geo, mat);
    lines.frustumCulled = false;
    lines.renderOrder = 3;
    lines.layers.set(SYMBOL_LAYER);
    return { lines, geo, mat, positions, trail, head, age, seed, size, timer: 0 };
  }, [info]);
  useEffect(
    () => () => {
      kit.geo.dispose();
      kit.mat.dispose();
    },
    [kit],
  );

  useFrame(({ clock }, dt) => {
    const { head, trail, age, positions, size } = kit;
    const f = replay.frames[Math.min(replay.frames.length - 1, Math.floor(playhead.current.position))];
    const to = ((f.wind.dir + 180) * Math.PI) / 180; // meteorological "from" → "to"; 0° = north = −y
    const step = Math.min(dt, 0.1) * f.wind.speed * WIND_SPEEDUP;
    kit.timer += dt;
    const shift = kit.timer >= SAMPLE_S; // time to push a new trail point
    if (shift) kit.timer = 0;
    const t = clock.elapsedTime;
    for (let k = 0; k < STREAKS; k++) {
      age[k] += dt;
      let x = head[2 * k];
      let y = head[2 * k + 1];
      const meander = (fbm(x / 600 + t * 0.05, y / 600, 2) - 0.5) * 0.8; // radians
      x += Math.sin(to + meander) * step;
      y += -Math.cos(to + meander) * step;
      if (age[k] > LIFE_S || x < 0 || y < 0 || x > size || y > size) {
        kit.seed(k);
        continue;
      }
      head[2 * k] = x;
      head[2 * k + 1] = y;
      const base = 3 * k * TRAIL;
      if (shift) trail.copyWithin(base + 3, base, base + 3 * (TRAIL - 1)); // older points move one place back
      trail[base] = toWorldX(info, x);
      trail[base + 1] = groundY(info, x, y) + LIFT_M * info.exaggeration;
      trail[base + 2] = toWorldZ(info, y);
      for (let j = 0; j < TRAIL - 1; j++) {
        const p = 6 * (k * (TRAIL - 1) + j); // segment j = trail points j and j + 1 (no allocation per frame)
        for (let q = 0; q < 6; q++) positions[p + q] = trail[base + 3 * j + q];
      }
    }
    kit.geo.attributes.position.needsUpdate = true;
  });

  return <primitive object={kit.lines} />;
}
