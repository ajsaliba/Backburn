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

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { STATE_CODE } from "../lib/replay";
import type { MapFile } from "../lib/data";
import { hash2 } from "../lib/noise";
import type { Replay } from "../lib/replay";
import { groundY, mulberry32, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";
import { sunHeight } from "./Environment";
import { nightAmount } from "../lib/vehicleLook";

const FLAMES_PER_CELL = 4;
const MAX_FLAMES = 6000;
const SMOKE_PARTICLES = 420;
/** Visual flame height (m) by land cover, near real size (was 26/12/6/6/16, "larger than life"): an active forest front
 * torches into the ~12 m crowns, maquis 3–10 m, grass 1–3 m, gardens/houses ~6 m. */
const FLAME_HEIGHT_M: Record<number, number> = { 10: 14, 20: 7, 30: 2.5, 40: 2.5, 50: 7 };
const SMOKE_RISE = 16; // m/s at birth, slowing with age
const SMOKE_DRIFT = 2.5; // visual multiplier on the wind speed (m/s), so drift is visible at playback speed
const FIRE_LIGHT = 2600; // point-light intensity at full fire, at night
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

const FLAME_VERT = /* glsl */ `
  attribute float aSeed;
  uniform float uTime;
  uniform vec2 uWind; // horizontal lean of the flame tip, per metre of flame height
  varying vec2 vUv;
  varying float vSeed;
  void main() {
    vUv = uv;
    vSeed = aSeed;
    vec3 base = (modelMatrix * instanceMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
    float width = length(instanceMatrix[0].xyz);
    float height = length(instanceMatrix[1].xyz);
    // Face the camera by turning around the vertical axis only.
    vec3 toCam = cameraPosition - base;
    vec3 side = vec3(toCam.z, 0.0, -toCam.x);
    vec3 right = length(side) > 0.001 ? normalize(side) : vec3(1.0, 0.0, 0.0);
    float sway = sin(uTime * 3.0 + aSeed * 40.0) * 0.12 * uv.y;
    vec3 p = base + right * (position.x + sway) * width + vec3(0.0, position.y * height, 0.0);
    p.xz += uWind * uv.y * uv.y * height; // the tip leans downwind more than the base
    gl_Position = projectionMatrix * viewMatrix * vec4(p, 1.0);
  }
`;

const FLAME_FRAG = /* glsl */ `
  uniform float uTime;
  varying vec2 vUv;
  varying float vSeed;
  ${NOISE_GLSL}
  void main() {
    // Turbulence scrolling upward through the flame.
    vec2 q = vec2(vUv.x * 3.0 + vSeed * 7.0, vUv.y * 2.5 - uTime * 2.4 - vSeed * 13.0);
    float n = noise(q) * 0.6 + noise(q * 2.3) * 0.4;
    // Teardrop silhouette: wide at the base, narrowing to a tip; the noise eats into the edges.
    float halfWidth = 0.5 * sqrt(max(1.0 - vUv.y, 0.0)) + 0.02;
    float body = 1.0 - abs(vUv.x - 0.5) / halfWidth;
    float heat = clamp(body * 1.4, 0.0, 1.0) * smoothstep(1.0, 0.1, vUv.y + (n - 0.5) * 0.7) * smoothstep(0.0, 0.06, vUv.y);
    heat *= 0.75 + 0.5 * n;
    // Colour ramp: dark red edges → orange → yellow → near-white core. Values > 1 feed the bloom.
    vec3 col = mix(vec3(0.5, 0.04, 0.0), vec3(1.0, 0.32, 0.02), smoothstep(0.1, 0.45, heat));
    col = mix(col, vec3(1.0, 0.72, 0.22), smoothstep(0.45, 0.8, heat));
    col = mix(col, vec3(1.0, 0.95, 0.75), smoothstep(0.8, 1.0, heat));
    float alpha = smoothstep(0.05, 0.3, heat);
    gl_FragColor = vec4(col * 1.7, alpha);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

const SMOKE_VERT = /* glsl */ `
  attribute float aSeed;
  attribute float aAlpha;
  attribute float aAge;
  varying vec2 vUv;
  varying float vSeed;
  varying float vAlpha;
  varying float vAge;
  void main() {
    vUv = uv;
    vSeed = aSeed;
    vAlpha = aAlpha;
    vAge = aAge;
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
  varying vec2 vUv;
  varying float vSeed;
  varying float vAlpha;
  varying float vAge;
  ${NOISE_GLSL}
  void main() {
    float d = length(vUv - 0.5) * 2.0;
    float puff = smoothstep(1.0, 0.15, d) * (0.55 + 0.45 * noise(vUv * 5.0 + vSeed * 31.0));
    // Young smoke is dark and, at night, lit orange from below by the fire; old smoke is pale grey.
    vec3 dark = vec3(0.09, 0.085, 0.08);
    vec3 pale = vec3(0.45, 0.45, 0.47);
    vec3 col = mix(dark, pale, smoothstep(0.0, 0.7, vAge)) * (0.25 + 0.75 * uDaylight);
    col += vec3(0.9, 0.35, 0.08) * (1.0 - uDaylight) * (1.0 - smoothstep(0.0, 0.35, vAge)) * 0.8;
    gl_FragColor = vec4(col, puff * vAlpha);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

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
  const centre = useRef(new THREE.Vector3());
  const spawnDebt = useRef(0);
  const rng = useMemo(() => mulberry32(99), []); // seeded, like every random number in the project

  const flameGeometry = useMemo(() => {
    const g = new THREE.PlaneGeometry(1, 1);
    g.translate(0, 0.5, 0); // base at y = 0
    g.setAttribute("aSeed", new THREE.InstancedBufferAttribute(new Float32Array(MAX_FLAMES), 1));
    return g;
  }, []);
  const flameMaterial = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: FLAME_VERT,
        fragmentShader: FLAME_FRAG,
        uniforms: { uTime: { value: 0 }, uWind: { value: new THREE.Vector2() } },
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        side: THREE.DoubleSide,
      }),
    [],
  );

  // Smoke particle state lives in typed arrays (no objects created per frame).
  const particles = useMemo(
    () => ({
      pos: new Float32Array(SMOKE_PARTICLES * 3),
      age: new Float32Array(SMOKE_PARTICLES).fill(1), // age / life; ≥ 1 means dead
      life: new Float32Array(SMOKE_PARTICLES),
      size: new Float32Array(SMOKE_PARTICLES),
    }),
    [],
  );
  const smokeGeometry = useMemo(() => {
    const g = new THREE.PlaneGeometry(1, 1);
    const seeds = Float32Array.from({ length: SMOKE_PARTICLES }, (_, i) => hash2(i, 77));
    g.setAttribute("aSeed", new THREE.InstancedBufferAttribute(seeds, 1));
    g.setAttribute("aAlpha", new THREE.InstancedBufferAttribute(new Float32Array(SMOKE_PARTICLES), 1));
    g.setAttribute("aAge", new THREE.InstancedBufferAttribute(new Float32Array(SMOKE_PARTICLES), 1));
    return g;
  }, []);
  const smokeMaterial = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: SMOKE_VERT,
        fragmentShader: SMOKE_FRAG,
        uniforms: { uDaylight: { value: 1 } },
        transparent: true,
        depthWrite: false,
      }),
    [],
  );

  const m = useMemo(() => new THREE.Matrix4(), []);
  const q = useMemo(() => new THREE.Quaternion(), []);
  const v = useMemo(() => new THREE.Vector3(), []);
  const s = useMemo(() => new THREE.Vector3(), []);

  /** Rebuild the flame instances from the current burning cells. */
  const rebuildFlames = () => {
    const mesh = flames.current;
    if (!mesh) return;
    const seeds = flameGeometry.getAttribute("aSeed") as THREE.InstancedBufferAttribute;
    const list: number[] = [];
    let count = 0;
    centre.current.set(0, 0, 0);
    for (let cell = 0; cell < replay.state.length; cell++) {
      if (replay.state[cell] !== STATE_CODE.BURNING) continue;
      list.push(cell); // smoke rises from flaming and smouldering cells alike
      if (replay.smouldering(cell)) continue;
      const r = Math.floor(cell / info.n);
      const c = cell % info.n;
      const baseH = FLAME_HEIGHT_M[map.layers.landcover[cell]] ?? 6;
      for (let k = 0; k < FLAMES_PER_CELL && count < MAX_FLAMES; k++, count++) {
        // Deterministic jitter per (cell, k): the same flame stays in the same spot while it burns.
        const x = (c + 0.1 + 0.8 * hash2(cell, k)) * info.cell;
        const y = (r + 0.1 + 0.8 * hash2(k, cell)) * info.cell;
        const h = baseH * (0.55 + 0.9 * hash2(cell + 7, k + 3));
        v.set(toWorldX(info, x), groundY(info, x, y) - 0.5, toWorldZ(info, y));
        m.compose(v, q, s.set(h * 0.6, h, h * 0.6));
        mesh.setMatrixAt(count, m);
        seeds.setX(count, hash2(cell, k + 11));
        centre.current.add(v);
      }
    }
    mesh.count = count;
    mesh.instanceMatrix.needsUpdate = true;
    seeds.needsUpdate = true;
    if (count) centre.current.divideScalar(count);
    burning.current = list;
  };

  /** Place a new smoke puff over a random burning cell. */
  const spawn = (i: number) => {
    const list = burning.current;
    const cell = list[Math.floor(rng() * list.length)];
    const r = Math.floor(cell / info.n);
    const c = cell % info.n;
    const x = (c + rng()) * info.cell;
    const y = (r + rng()) * info.cell;
    particles.pos[3 * i] = toWorldX(info, x);
    particles.pos[3 * i + 1] = groundY(info, x, y) + 8;
    particles.pos[3 * i + 2] = toWorldZ(info, y);
    particles.age[i] = 0;
    particles.life[i] = 9 + rng() * 9; // seconds
    particles.size[i] = 25 + rng() * 25;
  };

  useFrame(({ clock }, delta) => {
    const dt = Math.min(delta, 0.1);
    const frame = replay.frames[replay.frame];
    const [wx, wz] = windVector(frame.wind.speed, frame.wind.dir);
    if (replay.version !== lastVersion.current) {
      rebuildFlames();
      lastVersion.current = replay.version;
    }
    flameMaterial.uniforms.uTime.value = clock.elapsedTime;
    (flameMaterial.uniforms.uWind.value as THREE.Vector2).set(wx * 0.06, wz * 0.06);
    const day = THREE.MathUtils.clamp(sunHeight(replay.hourAt(playhead.current.position)) * 2.5, 0, 1);
    smokeMaterial.uniforms.uDaylight.value = day;

    // Smoke: emit (more puffs for a bigger fire), then move, grow and fade every live puff.
    const n = burning.current.length;
    if (n) spawnDebt.current += dt * Math.min(70, 8 + n * 1.5);
    const mesh = smoke.current;
    if (!mesh) return;
    const alpha = smokeGeometry.getAttribute("aAlpha") as THREE.InstancedBufferAttribute;
    const ageAttr = smokeGeometry.getAttribute("aAge") as THREE.InstancedBufferAttribute;
    for (let i = 0; i < SMOKE_PARTICLES; i++) {
      if (particles.age[i] >= 1 && n && spawnDebt.current >= 1) {
        spawn(i);
        spawnDebt.current -= 1;
      }
      const a = particles.age[i];
      if (a >= 1) {
        alpha.setX(i, 0);
        m.makeScale(0, 0, 0);
        mesh.setMatrixAt(i, m);
        continue;
      }
      const rise = SMOKE_RISE * (1 - 0.7 * a);
      particles.pos[3 * i] += wx * SMOKE_DRIFT * a * dt;
      particles.pos[3 * i + 1] += rise * dt;
      particles.pos[3 * i + 2] += wz * SMOKE_DRIFT * a * dt;
      particles.age[i] = a + dt / particles.life[i];
      const size = particles.size[i] * (1 + 4 * a);
      v.set(particles.pos[3 * i], particles.pos[3 * i + 1], particles.pos[3 * i + 2]);
      m.compose(v, q, s.set(size, size, size));
      mesh.setMatrixAt(i, m);
      alpha.setX(i, 0.7 * Math.min(1, a * 8) * (1 - a)); // quick fade-in, slow fade-out
      ageAttr.setX(i, a);
    }
    if (spawnDebt.current > 5) spawnDebt.current = 5; // pool full: don't build up a backlog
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
      <instancedMesh ref={smoke} args={[smokeGeometry, smokeMaterial, SMOKE_PARTICLES]} frustumCulled={false} renderOrder={3} />
      <pointLight ref={light} color="#ff7a2a" intensity={0} distance={FIRE_LIGHT_M} decay={1.2} />
    </group>
  );
}
