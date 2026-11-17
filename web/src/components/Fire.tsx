// Flames, smoke and fire light over the BURNING cells. Purely visual: it reads the replay state and
// the wind, never changes anything.
//
// Flames — FLAMES_PER_CELL quads per FLAMING cell (V5: a BURNING cell past its flaming time is smouldering and
//   gets no tall flames; the terrain shader draws its embers), one InstancedMesh. A small shader turns each quad
//   to face the camera (around the vertical axis only, so flames stay upright), draws a flickering
//   teardrop with rising noise, and leans the tip downwind. Additive blending = they glow; with bloom
//   on they also bleed light. Flame height depends on the fuel (crown fire in forest ≫ grass fire).
//   Instances are rebuilt only when the replay state changes.
// Smoke — a fixed pool of SMOKE_PARTICLES soft puffs. Each puff is born over a random burning cell,
//   rises, drifts with the episode wind, grows and fades. Updated every frame without allocating.
// Light — one orange point light at the centre of the fire, flickering; it matters most at night.
// V4 (D195): flames by fuel — grass: a low, dense flickering line (many short, wide flames per cell; grass flames
//   only for its ~2 flaming minutes, so they sit on the front); shrub: medium; forest: crown flames on the drawn trees
//   (lib/crowns.ts), from mid-trunk up to ~2 x the trunk height. Smoke: a few plumes (burning cells binned into
//   PLUME_BIN_CELLS squares, the largest PLUMES of them), born PLUME_BASE_M above the ground so the front stays
//   visible, drifting with the recorded wind, thinner when the camera is close. Steam: white puffs over a cell put
//   out by water, for STEAM_MIN sim-minutes after the recorded `extinguish`.

import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import * as THREE from "three";
import { STATE_CODE } from "../lib/replay";
import type { MapFile } from "../lib/data";
import { hash2 } from "../lib/noise";
import type { Replay } from "../lib/replay";
import { groundY, mulberry32, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";
import { sunHeight } from "./Environment";
import { nightAmount } from "../lib/vehicleLook";
import { CROWNS } from "../lib/crowns";
import { fireNoiseTexture } from "../lib/fireNoise";

const FLAMES_PER_CELL = 4;
const MAX_FLAMES = 7000;
const MAX_WALL = 6000; // flame-wall segments (cell edges on the front) 🔴 visual
const WALL_SINK_M = 0.4; // the wall's foot is this far in the ground, so no gap shows on a slope
const SMOKE_PARTICLES = 420; // V6: 320 → 420 for the extra plumes
/** Flames per cell and width (x height), by land cover (V4, D195) 🔴 visual. */
const FLAME_STYLE: Record<number, { per: number; width: number }> = { 30: { per: 7, width: 1.5 }, 40: { per: 7, width: 1.5 }, 20: { per: 4, width: 0.7 } };
const CROWN_FLAMES = 4; // crown flames per forest cell (on its first trees)
const CROWN_FLAME_X = 1.9; // crown flame height x the trunk height (a torching tree: flames ~2 x its height) 🔴
const PLUMES = 7; // smoke plumes at most 🔴 visual (V6: 5 → 7, a long front shows more than one column)
const PLUME_BIN_CELLS = 24; // burning cells are binned into squares of this many cells per side (720 m)
const PLUME_BASE_M = 28; // puffs are born this high, so they never hide the flames at the front 🔴 visual
const SMOKE_NEAR_M = 1500; // closer than this, smoke thins (to 25 % at the camera) 🔴 visual
const MAX_EMBERS = 2400; // 🔴 visual
const EMBERS_PER_EMITTER = 6;
const STEAM_MIN = 1; // sim-minutes of steam over a cell put out by water 🔴 visual
/** Visual flame height (m) by land cover, near real size (was 26/12/6/6/16, "larger than life"): an active forest front
 * torches into the ~12 m crowns, maquis 3–10 m, grass 1–3 m, gardens/houses ~6 m. */
const FLAME_HEIGHT_M: Record<number, number> = { 10: 14, 20: 5, 30: 1.6, 40: 1.6, 50: 7 };
const SMOKE_RISE = 16; // m/s at birth, slowing with age
const SMOKE_DRIFT = 2.5; // visual multiplier on the wind speed (m/s), so drift is visible at playback speed
const FIRE_LIGHT = 1500; // point-light intensity at full fire, at night (V4: was 2600, it lit whole valleys orange)
// By day a fire does not visibly light ground hundreds of metres away: the light keeps FIRE_LIGHT_DAY of its strength
// in full sun and reaches FIRE_LIGHT_M (it was 2.6 km at full strength day and night, which tinted whole slopes orange
// several hundred metres from the fire and read as a burned strip, 2026-11-16). 🔴 visual
const FIRE_LIGHT_DAY = 0.12;
const FIRE_LIGHT_M = 900;

// ---------- shaders (GLSL). Kept short; every line is explained in docs/how-viewer-works.md.

const NOISE_GLSL = /* glsl */ `
  float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
  }
`;

// V6: flames are real 3D shapes, not camera-facing cards. A TUFT is three crossed vertical planes (60° apart), a WALL
// segment is one plane standing on a cell edge where the burning cell meets unburned fuel; collinear wall segments
// share one along-the-edge coordinate, so a front reads as one continuous, ragged flame wall. Planes seen edge-on fade
// out (no thin lines). Turbulence comes from the baked noise texture (lib/fireNoise.ts): one read, not 16 hashes.
const FLAME_VERT = /* glsl */ `
  attribute float aSeed;
  uniform float uTime;
  uniform vec2 uWind; // horizontal lean of the flame tip, per metre of flame height
  varying vec2 vUv;
  varying float vSeed;
  varying float vAlong;  // metres along the plane, in world units (walls: continuous along an edge)
  varying float vFacing; // 0 = plane seen edge-on … 1 = face on
  void main() {
    vUv = uv;
    vSeed = aSeed;
    mat4 im = modelMatrix * instanceMatrix;
    float height = length(instanceMatrix[1].xyz);
    vec3 p = (im * vec4(position, 1.0)).xyz;
    vec3 axis = normalize(im[0].xyz);
    float sway = sin(uTime * 2.6 + aSeed * 40.0 + p.x * 0.05) * 0.06 * uv.y * uv.y * height;
    p += axis * sway;
    p.xz += uWind * uv.y * uv.y * height; // the tip leans downwind more than the base
    vAlong = dot(p.xz, normalize(axis.xz + vec2(1e-5)));
    vec3 nrm = normalize(mat3(im) * normal); // each plane of a tuft has its own facing
    vFacing = abs(dot(nrm, normalize(cameraPosition - p)));
    gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0);
  }
`;

const FLAME_FRAG = /* glsl */ `
  uniform float uTime;
  uniform sampler2D uNoise;
  varying vec2 vUv;
  varying float vSeed;
  varying float vAlong;
  varying float vFacing;
  void main() {
    float t = uTime * (0.9 + 0.3 * vSeed);
    #ifdef WALL
      // A wall: tongues ~3 m wide, the wall's height wanders along the edge and in time, torn at the top.
      float along = vAlong / 3.0;
      float turb = texture2D(uNoise, vec2(along * 0.21, vUv.y * 0.55 - t * 0.55)).r;
      float tongue = texture2D(uNoise, vec2(along * 0.37 + 0.5, vUv.y * 0.3 - t * 0.4)).b;
      float top = 0.42 + 0.58 * texture2D(uNoise, vec2(along * 0.045 + vSeed, t * 0.03)).g;
      float y = vUv.y / top;
      float heat = (1.0 - smoothstep(0.25, 1.0, y + (turb - 0.5) * 0.75 - (tongue - 0.5) * 0.6)) * smoothstep(0.0, 0.05, vUv.y);
      heat *= 0.55 + 0.75 * turb;
      float base = 1.0 - smoothstep(0.0, 0.35, y);
    #else
      // A tuft: a teardrop, wide at the base, torn into tongues towards the tip.
      float n = texture2D(uNoise, vec2(vUv.x * 0.35 + vSeed * 3.1, vUv.y * 0.42 - t * 0.5)).r;
      float lick = (texture2D(uNoise, vec2(vUv.y * 0.3 - t * 0.25, vSeed * 2.3)).a - 0.5) * 0.6 * vUv.y;
      float x = vUv.x - 0.5 + lick;
      float halfWidth = 0.48 * pow(max(1.0 - vUv.y, 0.0), 0.7) + 0.02;
      float body = 1.0 - abs(x) / halfWidth;
      float heat = clamp(body * 1.5, 0.0, 1.0) * smoothstep(1.0, 0.05, vUv.y + (n - 0.5) * 1.0) * smoothstep(0.0, 0.05, vUv.y);
      heat *= 0.55 + 0.9 * n;
      float base = 1.0 - vUv.y;
    #endif
    // Blackbody-like ramp: deep red edges -> orange -> yellow -> white-hot core near the base. Values > 1 feed the bloom.
    vec3 col = mix(vec3(0.45, 0.03, 0.0), vec3(1.0, 0.3, 0.02), smoothstep(0.08, 0.4, heat));
    col = mix(col, vec3(1.0, 0.68, 0.18), smoothstep(0.4, 0.75, heat));
    col = mix(col, vec3(1.0, 0.95, 0.78), smoothstep(0.75, 1.0, heat) * base);
    float alpha = smoothstep(0.04, 0.28, heat) * smoothstep(0.05, 0.35, vFacing);
    gl_FragColor = vec4(col * 1.8, alpha);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

// Embers (V4, D195): GPU sparks. Each point has a fixed emitter (a flaming cell or a burning crown, set when the fire
// changes) and a seed; its whole life is computed in the vertex shader from the time, so nothing is updated per frame:
// it rises with the plume, is carried by the recorded wind, swirls, cools from yellow to red and winks out.
const EMBER_VERT = /* glsl */ `
  attribute vec3 aBase;
  attribute float aSeed;
  uniform float uTime;
  uniform vec2 uWind;     // world m/s the sparks drift with (recorded wind)
  uniform float uPixel;   // pixels per metre at 1 m distance (from the camera)
  varying float vLife;
  varying float vSeed;
  void main() {
    float life = 2.2 + aSeed * 2.6;                       // seconds
    float ph = fract(uTime / life + aSeed * 7.31);
    float age = ph * life;
    vec3 p = aBase;
    p.y += age * (4.0 + aSeed * 6.0) - age * age * 0.35;  // buoyant rise, slowing
    p.xz += uWind * age * (0.9 + aSeed * 0.6);
    float sw = aSeed * 40.0 + uTime * (1.5 + aSeed * 2.0);
    p.xz += vec2(sin(sw), cos(sw * 1.3)) * (0.6 + age * 0.9);
    vec4 mv = modelViewMatrix * vec4(p, 1.0);
    gl_Position = projectionMatrix * mv;
    float size = 0.35 + aSeed * 0.45;                     // m
    gl_PointSize = clamp(size * uPixel / -mv.z, 1.5, 9.0);
    vLife = ph;
    vSeed = aSeed;
  }
`;

const EMBER_FRAG = /* glsl */ `
  uniform float uTime;
  varying float vLife;
  varying float vSeed;
  void main() {
    float d = length(gl_PointCoord - 0.5) * 2.0;
    float core = smoothstep(1.0, 0.0, d);
    float twinkle = 0.65 + 0.35 * sin(uTime * (18.0 + vSeed * 25.0) + vSeed * 60.0);
    vec3 col = mix(vec3(1.0, 0.85, 0.45), vec3(1.0, 0.25, 0.03), smoothstep(0.0, 0.6, vLife));
    col = mix(col, vec3(0.5, 0.06, 0.01), smoothstep(0.6, 1.0, vLife));
    float alpha = core * twinkle * smoothstep(0.0, 0.06, vLife) * (1.0 - smoothstep(0.7, 1.0, vLife));
    gl_FragColor = vec4(col * 2.2, alpha);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

const SMOKE_VERT = /* glsl */ `
  attribute float aSeed;
  attribute float aAlpha;
  attribute float aAge;
  attribute float aSteam;
  varying vec2 vUv;
  varying float vSeed;
  varying float vAlpha;
  varying float vAge;
  varying float vSteam;
  void main() {
    vUv = uv;
    vSeed = aSeed;
    vAlpha = aAlpha;
    vAge = aAge;
    vSteam = aSteam;
    vec3 center = (modelMatrix * instanceMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
    float size = length(instanceMatrix[0].xyz);
    // Billboard: offset the corners in view space, so the puff always faces the camera (rotated by seed).
    float a = aSeed * 6.283;
    vec2 corner = mat2(cos(a), sin(a), -sin(a), cos(a)) * position.xy;
    vec4 mv = viewMatrix * vec4(center, 1.0);
    mv.xy += corner * size;
    gl_Position = projectionMatrix * mv;
  }
`;

const SMOKE_FRAG = /* glsl */ `
  uniform float uDaylight; // 0 night … 1 noon
  uniform float uTime;
  varying vec2 vUv;
  varying float vSeed;
  varying float vAlpha;
  varying float vAge;
  varying float vSteam;
  ${NOISE_GLSL}
  void main() {
    float d = length(vUv - 0.5) * 2.0;
    vec2 sw = vec2(uTime * 0.07, -uTime * 0.05);
    float billow = noise(vUv * 4.0 + vSeed * 31.0 + sw) * 0.6 + noise(vUv * 9.0 - sw * 1.7 + vSeed * 7.0) * 0.4;
    float puff = smoothstep(1.0, 0.1, d + (billow - 0.5) * 0.45) * (0.5 + 0.5 * billow);
    // Young smoke is dark and, at night, lit orange from below by the fire; old smoke is pale grey.
    vec3 dark = vec3(0.09, 0.085, 0.08);
    vec3 pale = vec3(0.45, 0.45, 0.47);
    vec3 col = mix(dark, pale, smoothstep(0.0, 0.7, vAge)) * (0.25 + 0.75 * uDaylight);
    col += vec3(0.9, 0.35, 0.08) * (1.0 - uDaylight) * (1.0 - smoothstep(0.0, 0.35, vAge)) * 0.8;
    col = mix(col, vec3(0.82, 0.84, 0.86) * (0.3 + 0.7 * uDaylight), vSteam); // steam: white
    gl_FragColor = vec4(col, puff * vAlpha);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

const UP = new THREE.Vector3(0, 1, 0);
const EDGES: [number, number][] = [[-1, 0], [1, 0], [0, -1], [0, 1]]; // N, S, W, E neighbours (row, col)

interface Props {
  map: MapFile;
  info: TerrainInfo;
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
}

/** Wind as a world-space unit vector (x, z) pointing where the wind blows TO, times speed (m/s). */
function windVector(speed: number, fromDeg: number): [number, number] {
  const to = ((fromDeg + 180) * Math.PI) / 180; // meteorological "from" → "to"; 0° = north = −Z
  return [Math.sin(to) * speed, -Math.cos(to) * speed];
}

export default function Fire({ map, info, replay, playhead }: Props) {
  const flames = useRef<THREE.InstancedMesh>(null);
  const smoke = useRef<THREE.InstancedMesh>(null);
  const light = useRef<THREE.PointLight>(null);
  const lastVersion = useRef(-1);
  const burning = useRef<number[]>([]); // indices of burning cells (refreshed on state change)
  const plumes = useRef<number[]>([]); // per plume: x, ground y, z, radius (m), weight (burning cells)
  const plumeTotal = useRef(0);
  const steaming = useRef<number[]>([]); // steam sources: x, y (episode m), radius, size (put out, water on fire, drops)
  const steamDebt = useRef(0);
  const centre = useRef(new THREE.Vector3());
  const spawnDebt = useRef(0);
  const rng = useMemo(() => mulberry32(99), []); // seeded, like every random number in the project

  // A tuft: three crossed planes, 60° apart, base at y = 0 (V6).
  const flameGeometry = useMemo(() => {
    const planes = [0, 1, 2].map((k) => new THREE.PlaneGeometry(1, 1, 1, 4).translate(0, 0.5, 0).rotateY((k * Math.PI) / 3));
    const g = mergeGeometries(planes)!;
    g.setAttribute("aSeed", new THREE.InstancedBufferAttribute(new Float32Array(MAX_FLAMES), 1));
    return g;
  }, []);
  // A wall segment: one plane, unit wide and high, base at y = 0; the instance matrix lays it along a cell edge.
  const wallGeometry = useMemo(() => {
    const g = new THREE.PlaneGeometry(1, 1, 6, 4).translate(0, 0.5, 0);
    g.setAttribute("aSeed", new THREE.InstancedBufferAttribute(new Float32Array(MAX_WALL), 1));
    return g;
  }, []);
  const noise = useMemo(fireNoiseTexture, []);
  const flameUniforms = useMemo(() => ({ uTime: { value: 0 }, uWind: { value: new THREE.Vector2() }, uNoise: { value: noise } }), [noise]);
  const makeFlameMaterial = (wall: boolean) =>
    new THREE.ShaderMaterial({
      vertexShader: FLAME_VERT,
      fragmentShader: FLAME_FRAG,
      uniforms: flameUniforms,
      defines: wall ? { WALL: 1 } : {},
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const flameMaterial = useMemo(() => makeFlameMaterial(false), [flameUniforms]);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const wallMaterial = useMemo(() => makeFlameMaterial(true), [flameUniforms]);
  const wall = useRef<THREE.InstancedMesh>(null);
  useEffect(
    () => () => {
      for (const o of [flameGeometry, wallGeometry, flameMaterial, wallMaterial]) o.dispose();
    },
    [flameGeometry, wallGeometry, flameMaterial, wallMaterial],
  );

  // Smoke particle state lives in typed arrays (no objects created per frame).
  const particles = useMemo(
    () => ({
      pos: new Float32Array(SMOKE_PARTICLES * 3),
      age: new Float32Array(SMOKE_PARTICLES).fill(1), // age / life; ≥ 1 means dead
      life: new Float32Array(SMOKE_PARTICLES),
      size: new Float32Array(SMOKE_PARTICLES),
      steam: new Uint8Array(SMOKE_PARTICLES),
    }),
    [],
  );
  const smokeGeometry = useMemo(() => {
    const g = new THREE.PlaneGeometry(1, 1);
    const seeds = Float32Array.from({ length: SMOKE_PARTICLES }, (_, i) => hash2(i, 77));
    g.setAttribute("aSeed", new THREE.InstancedBufferAttribute(seeds, 1));
    g.setAttribute("aAlpha", new THREE.InstancedBufferAttribute(new Float32Array(SMOKE_PARTICLES), 1));
    g.setAttribute("aAge", new THREE.InstancedBufferAttribute(new Float32Array(SMOKE_PARTICLES), 1));
    g.setAttribute("aSteam", new THREE.InstancedBufferAttribute(new Float32Array(SMOKE_PARTICLES), 1));
    return g;
  }, []);
  const smokeMaterial = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: SMOKE_VERT,
        fragmentShader: SMOKE_FRAG,
        uniforms: { uDaylight: { value: 1 }, uTime: { value: 0 } },
        transparent: true,
        depthWrite: false,
      }),
    [],
  );

  const embers = useRef<THREE.Points>(null);
  const emberGeometry = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(MAX_EMBERS * 3), 3));
    g.setAttribute("aBase", new THREE.BufferAttribute(new Float32Array(MAX_EMBERS * 3), 3));
    g.setAttribute("aSeed", new THREE.BufferAttribute(Float32Array.from({ length: MAX_EMBERS }, (_, i) => hash2(i, 313)), 1));
    g.setDrawRange(0, 0);
    return g;
  }, []);
  const emberMaterial = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: EMBER_VERT,
        fragmentShader: EMBER_FRAG,
        uniforms: { uTime: { value: 0 }, uWind: { value: new THREE.Vector2() }, uPixel: { value: 800 } },
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      }),
    [],
  );
  const m = useMemo(() => new THREE.Matrix4(), []);
  const a0 = useMemo(() => new THREE.Vector3(), []);
  const a1 = useMemo(() => new THREE.Vector3(), []);
  const xa = useMemo(() => new THREE.Vector3(), []);
  const ya = useMemo(() => new THREE.Vector3(), []);
  const za = useMemo(() => new THREE.Vector3(), []);
  const q = useMemo(() => new THREE.Quaternion(), []);
  const v = useMemo(() => new THREE.Vector3(), []);
  const s = useMemo(() => new THREE.Vector3(), []);

  /** Rebuild the flame instances from the current burning cells. */
  const rebuildFlames = () => {
    const mesh = flames.current;
    if (!mesh) return;
    const seeds = flameGeometry.getAttribute("aSeed") as THREE.InstancedBufferAttribute;
    const wallMesh = wall.current;
    const wallSeeds = wallGeometry.getAttribute("aSeed") as THREE.InstancedBufferAttribute;
    let walls = 0;
    const list: number[] = [];
    let count = 0;
    centre.current.set(0, 0, 0);
    const t = replay.frames[replay.frame].t;
    const steam: number[] = [];
    const B = PLUME_BIN_CELLS;
    const bins = new Map<number, number[]>(); // bin -> [count, sum x, sum y]
    const emit: number[] = []; // ember emitters: x, y, z
    let k0 = 0;
    const place = (x: number, y: number, h: number, width: number, seed: number) => {
      v.set(toWorldX(info, x), groundY(info, x, y) - 0.5, toWorldZ(info, y));
      q.setFromAxisAngle(UP, seed * Math.PI); // each tuft turned its own way (crossed planes, V6)
      m.compose(v, q, s.set(h * width, h, h * width));
      mesh.setMatrixAt(count, m);
      seeds.setX(count, seed);
      centre.current.add(v);
      if (k0++ % 2 === 0) emit.push(v.x, v.y + h * 0.5, v.z);
      count++;
    };
    for (let cell = 0; cell < replay.state.length; cell++) {
      const cr = Math.floor(cell / info.n);
      const cc = cell % info.n;
      if (replay.putOutT[cell] <= t && t - replay.putOutT[cell] <= STEAM_MIN && replay.putOut(cell)) steam.push((cc + 0.5) * info.cell, (cr + 0.5) * info.cell, 15, 1);
      // Water meeting fire (V4): a WET cell next to a BURNING one hisses (the front is held there).
      if (replay.state[cell] === STATE_CODE.WET) {
        const n = info.n;
        const near = (rr: number, c2: number) => rr >= 0 && c2 >= 0 && rr < n && c2 < n && replay.state[rr * n + c2] === STATE_CODE.BURNING;
        if (near(cr - 1, cc) || near(cr + 1, cc) || near(cr, cc - 1) || near(cr, cc + 1)) steam.push((cc + 0.5) * info.cell, (cr + 0.5) * info.cell, 15, 0.7);
      }
      if (replay.state[cell] !== STATE_CODE.BURNING) continue;
      list.push(cell); // smoke rises from flaming and smouldering cells alike
      const r = Math.floor(cell / info.n);
      const c = cell % info.n;
      const key = Math.floor(r / B) * 1000 + Math.floor(c / B);
      let bin = bins.get(key);
      if (!bin) bins.set(key, (bin = [0, 0, 0]));
      bin[0]++;
      bin[1] += (c + 0.5) * info.cell;
      bin[2] += (r + 0.5) * info.cell;
      if (replay.smouldering(cell)) continue;
      const lc = map.layers.landcover[cell];
      const baseH = FLAME_HEIGHT_M[lc] ?? 6;
      // The flame wall (V6): one segment on each edge where this flaming cell meets fuel the fire has not reached yet.
      const wallH = lc === 10 ? 3 : baseH * 0.9;
      for (const [dr, dc] of EDGES) {
        const rr = r + dr;
        const c2 = c + dc;
        if (rr < 0 || c2 < 0 || rr >= info.n || c2 >= info.n || walls >= MAX_WALL) continue;
        const nb = rr * info.n + c2;
        if (map.layers.fuel[nb] < 0 || (replay.igniteT[nb] >= 0 && replay.igniteT[nb] <= t)) continue;
        // Edge end points (episode m): the shared side of the two cells.
        const ex = (c + (dc === 1 ? 1 : 0)) * info.cell;
        const ey = (r + (dr === 1 ? 1 : 0)) * info.cell;
        const fx = ex + (dr !== 0 ? info.cell : 0);
        const fy = ey + (dc !== 0 ? info.cell : 0);
        a0.set(toWorldX(info, ex), groundY(info, ex, ey) - WALL_SINK_M, toWorldZ(info, ey));
        a1.set(toWorldX(info, fx), groundY(info, fx, fy) - WALL_SINK_M, toWorldZ(info, fy));
        const h = wallH * (0.8 + 0.4 * hash2(cell, dr * 3 + dc + 40));
        xa.subVectors(a1, a0);
        za.crossVectors(xa, UP).normalize();
        m.makeBasis(xa, ya.set(0, h, 0), za).setPosition(v.addVectors(a0, a1).multiplyScalar(0.5));
        wallMesh?.setMatrixAt(walls, m);
        wallSeeds?.setX(walls, hash2(cell, dr * 5 + dc + 70));
        walls++;
      }
      const crowns = lc === 10 ? CROWNS.byCell.get(cell) : undefined;
      if (crowns && crowns.length) {
        // Crown fire: flames on the drawn trees, from mid-trunk up to ~2 x the trunk height, and a low ground fire.
        for (let k = 0; k < CROWN_FLAMES && 4 * k < crowns.length && count < MAX_FLAMES; k++) {
          const trunk = crowns[4 * k + 3];
          const h = trunk * CROWN_FLAME_X * (0.75 + 0.5 * hash2(cell + 7, k + 3));
          v.set(crowns[4 * k], crowns[4 * k + 1] + trunk * 0.45, crowns[4 * k + 2]);
          q.setFromAxisAngle(UP, hash2(cell, k + 11) * Math.PI);
          m.compose(v, q, s.set(h * 0.55, h, h * 0.55));
          mesh.setMatrixAt(count, m);
          seeds.setX(count, hash2(cell, k + 11));
          centre.current.add(v);
          emit.push(v.x, v.y + h * 0.6, v.z); // a torching crown throws the most sparks
          count++;
        }
        for (let k = 0; k < 2 && count < MAX_FLAMES; k++) {
          place((c + 0.1 + 0.8 * hash2(cell, k + 5)) * info.cell, (r + 0.1 + 0.8 * hash2(k + 5, cell)) * info.cell, 2.5 * (0.6 + 0.8 * hash2(cell, k + 9)), 1.0, hash2(cell, k + 21));
        }
        continue;
      }
      const style = FLAME_STYLE[lc] ?? { per: FLAMES_PER_CELL, width: 0.6 };
      for (let k = 0; k < style.per && count < MAX_FLAMES; k++) {
        // Deterministic jitter per (cell, k): the same flame stays in the same spot while it burns.
        const x = (c + 0.08 + 0.84 * hash2(cell, k)) * info.cell;
        const y = (r + 0.08 + 0.84 * hash2(k, cell)) * info.cell;
        place(x, y, baseH * (0.55 + 0.9 * hash2(cell + 7, k + 3)), style.width, hash2(cell, k + 11));
      }
    }
    // The largest bins become the plumes (weight = burning cells in the bin).
    const top = [...bins.values()].sort((p1, p2) => p2[0] - p1[0]).slice(0, PLUMES);
    const out: number[] = [];
    let total = 0;
    for (const [k, sx, sy] of top) {
      const x = sx / k;
      const y = sy / k;
      out.push(toWorldX(info, x), groundY(info, x, y), toWorldZ(info, y), Math.min(B * info.cell * 0.45, 25 + Math.sqrt(k) * info.cell * 0.45), k);
      total += k;
    }
    // Embers: EMBERS_PER_EMITTER per emitter, spread over the emitters when there are too many.
    const bases = emberGeometry.getAttribute("aBase") as THREE.BufferAttribute;
    const nEmit = emit.length / 3;
    const nEmbers = Math.min(MAX_EMBERS, nEmit * EMBERS_PER_EMITTER);
    for (let e = 0; e < nEmbers; e++) {
      const j = 3 * Math.floor((e * nEmit) / nEmbers);
      bases.setXYZ(e, emit[j] + (hash2(e, 5) - 0.5) * 6, emit[j + 1] - 1, emit[j + 2] + (hash2(5, e) - 0.5) * 6);
    }
    bases.needsUpdate = true;
    emberGeometry.setDrawRange(0, nEmbers);
    plumes.current = out;
    plumeTotal.current = total;
    // Where water hit the ground in the last STEAM_MIN minutes (recorded drop / spray / extinguish points): a burst of
    // steam, bigger and longer for a bucket drop (weighted 4x so most puffs go there).
    for (let f = Math.max(1, replay.frame - STEAM_MIN); f <= replay.frame; f++) {
      for (const e of replay.frames[f].events as { type: string; x?: number; y?: number }[]) {
        if (e.x === undefined || e.y === undefined) continue;
        if (e.type === "drop") for (let k = 0; k < 4; k++) steam.push(e.x, e.y, 22, 2.2);
        else if (e.type === "spray" || e.type === "extinguish") steam.push(e.x, e.y, 8, 1.2);
      }
    }
    steaming.current = steam;
    mesh.count = count;
    mesh.instanceMatrix.needsUpdate = true;
    seeds.needsUpdate = true;
    if (wallMesh) {
      wallMesh.count = walls;
      wallMesh.instanceMatrix.needsUpdate = true;
      wallSeeds.needsUpdate = true;
    }
    if (count) centre.current.divideScalar(count);
    burning.current = list;
  };

  /** Place a new smoke puff in one of the plumes (chosen by its weight), or a steam puff over a cell put out. */
  const spawn = (i: number, steam: boolean) => {
    if (steam) {
      const list = steaming.current; // x, y (episode m), radius (m), size
      const j = 4 * Math.floor((rng() * list.length) / 4);
      const a = rng() * Math.PI * 2;
      const d = Math.sqrt(rng()) * list[j + 2];
      const x = list[j] + Math.cos(a) * d;
      const y = list[j + 1] + Math.sin(a) * d;
      const big = list[j + 3];
      particles.pos[3 * i] = toWorldX(info, x);
      particles.pos[3 * i + 1] = groundY(info, x, y) + 1.5;
      particles.pos[3 * i + 2] = toWorldZ(info, y);
      particles.life[i] = (3 + rng() * 3) * Math.sqrt(big);
      particles.size[i] = (4 + rng() * 5) * big;
      particles.steam[i] = 1;
    } else {
      const p = plumes.current;
      let pick = rng() * plumeTotal.current;
      let j = 0;
      while (j + 5 < p.length && pick > p[j + 4]) {
        pick -= p[j + 4];
        j += 5;
      }
      const a = rng() * Math.PI * 2;
      const d = Math.sqrt(rng()) * p[j + 3];
      particles.pos[3 * i] = p[j] + Math.cos(a) * d;
      particles.pos[3 * i + 1] = p[j + 1] + PLUME_BASE_M + rng() * 15;
      particles.pos[3 * i + 2] = p[j + 2] + Math.sin(a) * d;
      particles.life[i] = 11 + rng() * 9; // seconds
      particles.size[i] = 30 + rng() * 25;
      particles.steam[i] = 0;
    }
    particles.age[i] = 0;
  };

  useFrame(({ clock, camera }, delta) => {
    const dt = Math.min(delta, 0.1);
    const frame = replay.frames[replay.frame];
    const [wx, wz] = windVector(frame.wind.speed, frame.wind.dir);
    if (replay.version !== lastVersion.current) {
      rebuildFlames();
      lastVersion.current = replay.version;
    }
    flameUniforms.uTime.value = clock.elapsedTime;
    emberMaterial.uniforms.uTime.value = clock.elapsedTime;
    smokeMaterial.uniforms.uTime.value = clock.elapsedTime;
    (emberMaterial.uniforms.uWind.value as THREE.Vector2).set(wx * 0.35, wz * 0.35);
    const persp = camera as THREE.PerspectiveCamera;
    if (persp.isPerspectiveCamera) emberMaterial.uniforms.uPixel.value = window.innerHeight / (2 * Math.tan((persp.fov * Math.PI) / 360));
    flameUniforms.uWind.value.set(wx * 0.06, wz * 0.06);
    const day = THREE.MathUtils.clamp(sunHeight(replay.hourAt(playhead.current.position)) * 2.5, 0, 1);
    smokeMaterial.uniforms.uDaylight.value = day;

    // Smoke: emit (more puffs for a bigger fire), then move, grow and fade every live puff.
    const n = burning.current.length;
    if (n) spawnDebt.current += dt * Math.min(45, 6 + n);
    const ns = steaming.current.length / 4;
    if (ns) steamDebt.current += dt * Math.min(18, 3 + ns * 2);
    const mesh = smoke.current;
    if (!mesh) return;
    const alpha = smokeGeometry.getAttribute("aAlpha") as THREE.InstancedBufferAttribute;
    const ageAttr = smokeGeometry.getAttribute("aAge") as THREE.InstancedBufferAttribute;
    const steamAttr = smokeGeometry.getAttribute("aSteam") as THREE.InstancedBufferAttribute;
    const cam = camera.position;
    for (let i = 0; i < SMOKE_PARTICLES; i++) {
      if (particles.age[i] >= 1 && ns && steamDebt.current >= 1) {
        spawn(i, true);
        steamDebt.current -= 1;
        steamAttr.setX(i, 1);
      } else if (particles.age[i] >= 1 && n && plumes.current.length && spawnDebt.current >= 1) {
        spawn(i, false);
        spawnDebt.current -= 1;
        steamAttr.setX(i, 0);
      }
      const a = particles.age[i];
      if (a >= 1) {
        alpha.setX(i, 0);
        m.makeScale(0, 0, 0);
        mesh.setMatrixAt(i, m);
        continue;
      }
      const steamy = particles.steam[i] === 1;
      const rise = (steamy ? 2.5 : SMOKE_RISE) * (1 - 0.7 * a);
      const drift = steamy ? 0.4 : SMOKE_DRIFT * a;
      particles.pos[3 * i] += wx * drift * dt;
      particles.pos[3 * i + 1] += rise * dt;
      particles.pos[3 * i + 2] += wz * drift * dt;
      particles.age[i] = a + dt / particles.life[i];
      const size = particles.size[i] * (1 + 4 * a);
      v.set(particles.pos[3 * i], particles.pos[3 * i + 1], particles.pos[3 * i + 2]);
      m.compose(v, q, s.set(size, size, size));
      mesh.setMatrixAt(i, m);
      // Fade in slowly (a soft plume base) and out slowly; thinner when the camera is close (never a wall in front of it).
      const near = Math.min(1, Math.max(0.25, Math.hypot(v.x - cam.x, v.y - cam.y, v.z - cam.z) / SMOKE_NEAR_M));
      alpha.setX(i, (steamy ? 0.45 : 0.55 * near) * Math.min(1, a * 5) * (1 - a));
      ageAttr.setX(i, a);
    }
    if (spawnDebt.current > 5) spawnDebt.current = 5; // pool full: don't build up a backlog
    if (steamDebt.current > 3) steamDebt.current = 3;
    steamAttr.needsUpdate = true;
    mesh.instanceMatrix.needsUpdate = true;
    alpha.needsUpdate = true;
    ageAttr.needsUpdate = true;

    // Fire light: brighter for a larger fire, flickering.
    if (light.current) {
      const t = clock.elapsedTime;
      const flicker = 0.85 + 0.1 * Math.sin(t * 13) + 0.05 * Math.sin(t * 31);
      light.current.intensity = FIRE_LIGHT * Math.min(1, n / 30) * flicker * (FIRE_LIGHT_DAY + (1 - FIRE_LIGHT_DAY) * nightAmount());
      light.current.position.set(centre.current.x, centre.current.y + 90, centre.current.z);
    }
  });

  return (
    <group>
      <instancedMesh ref={flames} args={[flameGeometry, flameMaterial, MAX_FLAMES]} frustumCulled={false} renderOrder={2} />
      <instancedMesh ref={wall} args={[wallGeometry, wallMaterial, MAX_WALL]} count={0} frustumCulled={false} renderOrder={2} />
      <points ref={embers} args={[emberGeometry, emberMaterial]} frustumCulled={false} renderOrder={2} />
      <instancedMesh ref={smoke} args={[smokeGeometry, smokeMaterial, SMOKE_PARTICLES]} frustumCulled={false} renderOrder={3} />
      <pointLight ref={light} color="#ff7a2a" intensity={0} distance={FIRE_LIGHT_M} decay={1.2} />
    </group>
  );
}
