// Interactive water at a dip site (D125): a square patch of the reservoir where the water surface really moves, solved
// on the GPU. The technique is the one in the threejs-water reference (heightfield + ping-pong render targets, after
// Evan Wallace's WebGL Water), but here every quantity is in SI units so the numbers can be checked by hand.
//
// State per cell (one RGBA half-float texel): R = surface height h (m above rest), G = vertical velocity v (m/s).
// Each fixed step dt solves the linear wave equation with a surface-pressure term:
//     ∂²h/∂t² = c² ∇²(h + η_p),   η_p = p / (ρ_water g)   (the pressure on the water, as a height of water)
// discretised with the 5-point Laplacian and semi-implicit Euler:
//     v += dt · c² · ∇²(h + η_p);   v *= exp(−γ dt);   h += dt · v
// A steady pressure alone makes a dimple of depth η_p (the water carries the load); gusts in it make the chop.
//
// Two things force the water:
// - Rotor downwash (rotorWash): momentum theory. A hovering rotor pushes air down with a force equal to the
//   helicopter's weight T = m g; that momentum reaches the water as a jet, so the pressure on the surface integrates
//   to T, spread over a disc that widens with height (round jet, spreading rate 0.1). The air then runs outward along
//   the water (a wall jet) at U = √(T / (ρ_air π R²)), falling off ~1/r: the water shader turns that local wind into
//   chop and spray.
// - The Bambi bucket (bucketDepth): Archimedes. Each frame the water column the bucket occupies moves with it
//   (h += column(old) − column(new)), so going in pushes water out in a ring and lifting out leaves a hole that
//   refills — the moveSphere idea of the reference, with the bucket's true size.
//
// Waves run in wall-clock time, like the wind waves of the water shader (sim time at 30× playback would be a blur).
// Every number below is a viewer assumption (the simulator has no water surface); see docs/knowledge/assumptions.md.

import * as THREE from "three";

const G = 9.81; // m/s²
const RHO_AIR = 1.2; // kg/m³, sea level
const RHO_WATER = 1000; // kg/m³

export const WAVES = {
  cells: 384, // grid cells per side
  sizeM: 160, // patch side (m) → 0.42 m cells; centred on the dip site, well inside the 260 m lake
  dt: 1 / 60, // s, fixed step; CFL: c·dt/dx = 2.5 × 0.0167 / 0.42 = 0.1 (stable below 0.7)
  maxSteps: 4, // per rendered frame (a slow frame does not make the water explode, it slows it down)
  // One wave speed for the patch: deep-water phase speed c = √(g λ / 2π) of a representative ripple. The real
  // water is dispersive (long waves faster); a single c is the simple, stable choice. 🟡
  lambdaRefM: 4,
  dampOpen: 0.15, // 1/s: ripples fade over ~10 s once the helicopter leaves (real decay is mostly spreading) 🟡
  dampEdge: 4, // 1/s at the patch border, so waves leave the patch instead of bouncing off an invisible wall
  sponge: 0.12, // border width (fraction of the patch) over which that damping ramps up
};

export const ROTOR = {
  massKg: 4500, // AB 212 / Huey II class with crew, fuel and a full 700 L bucket (units.yaml bucket_L) 🟡
  diameterM: 14.6, // Bell 212 main rotor
  hubAboveOriginM: 2.05, // rotor hub above the helicopter model's origin (Units.tsx)
  spread: 0.1, // round-jet spreading rate: wake radius grows 0.1 m per m of height 🟡
  fadeFromD: 2, // the wash on the water fades out between 2 and 4 rotor diameters of height 🟡
  fadeToD: 4,
  gust: 0.6, // ± fraction of the mean pressure (turbulent wake) 🔴
  gustScaleM: 3, // size of the gust eddies
  gustHz: 1.5,
};

export const BUCKET = {
  radiusM: 0.95, // mean radius of the bucket model (1.1 m top, 0.75 m bottom; Units.tsx)
  heightM: 1.8,
  bottomBelowOriginM: 13.5, // bucket bottom below the helicopter origin (line 10 m + bucket; Units.tsx)
};

export const MAX_HELIS = 3; // v2 fleet slots (contract): at most 3 helicopters

export interface Wash {
  active: boolean;
  radiusM: number; // radius of the pressure disc on the water
  headM: number; // peak pressure head η_p at the centre (m of water)
  windMs: number; // wall-jet speed at the disc edge
}

/** Downwash on the water from a rotor whose hub is `hubAboveM` metres above the surface (momentum theory). */
export function rotorWash(hubAboveM: number, out: Wash): Wash {
  const d = ROTOR.diameterM;
  const fade = 1 - THREE.MathUtils.smoothstep(hubAboveM, ROTOR.fadeFromD * d, ROTOR.fadeToD * d);
  out.active = hubAboveM > 0 && fade > 0;
  if (!out.active) return out;
  const thrust = ROTOR.massKg * G * fade; // N; hover: thrust = weight
  const r = d / 2 + ROTOR.spread * hubAboveM;
  // Pressure profile p0 · exp(−(ρ/R)⁴); its integral is p0 · 0.8862 π R², which must equal the thrust.
  const p0 = thrust / (0.8862 * Math.PI * r * r);
  out.radiusM = r;
  out.headM = p0 / (RHO_WATER * G);
  out.windMs = Math.sqrt(thrust / (RHO_AIR * Math.PI * r * r));
  return out;
}

/** How deep the bucket bottom is below the water surface (m, ≤ 0 = out of the water). */
export const bucketDepth = (originAboveWaterM: number) => BUCKET.bottomBelowOriginM - originAboveWaterM;

const QUAD_VERT = /* glsl */ `
  varying vec2 vUv;
  void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }
`;

// Rotor uniforms are shared by the step pass and the water surface shader: vec4(x, z local m, radius m, head m).
const NOISE = /* glsl */ `
  float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
  }
`;

const STEP_FRAG = /* glsl */ `
  uniform sampler2D uState;
  uniform vec2 uTexel;     // 1 / cells
  uniform float uSize;     // patch side, m
  uniform float uDx;       // cell size, m
  uniform float uDt;
  uniform float uC2;       // wave speed squared, m²/s²
  uniform float uDampOpen;
  uniform float uDampEdge;
  uniform float uSponge;
  uniform float uTime;
  uniform float uGust;
  uniform float uGustScale;
  uniform float uGustHz;
  uniform vec4 uRotor[${MAX_HELIS}];
  varying vec2 vUv;
  ${NOISE}
  // Pressure head (m of water) at a point of the patch: the sum of the rotor discs, with turbulent gusts.
  float pressureHead(vec2 uv) {
    vec2 p = (uv - 0.5) * uSize;
    float eta = 0.0;
    for (int i = 0; i < ${MAX_HELIS}; i++) {
      vec4 r = uRotor[i];
      if (r.w <= 0.0) continue;
      float rho = length(p - r.xy) / r.z;
      float gust = 1.0 + uGust * (2.0 * noise(p / uGustScale + uTime * uGustHz * vec2(1.0, 0.6) + float(i) * 17.0) - 1.0);
      eta += r.w * exp(-pow(rho, 4.0)) * gust;
    }
    return eta;
  }
  float surface(vec2 uv) { return texture2D(uState, uv).r + pressureHead(uv); }
  void main() {
    vec4 s = texture2D(uState, vUv);
    float c = s.r + pressureHead(vUv);
    float lap = (surface(vUv + vec2(uTexel.x, 0.0)) + surface(vUv - vec2(uTexel.x, 0.0))
               + surface(vUv + vec2(0.0, uTexel.y)) + surface(vUv - vec2(0.0, uTexel.y)) - 4.0 * c) / (uDx * uDx);
    // Sponge: damping grows towards the border, so outgoing waves are absorbed (no reflections from the patch edge).
    float edge = min(min(vUv.x, 1.0 - vUv.x), min(vUv.y, 1.0 - vUv.y));
    float sponge = 1.0 - smoothstep(0.0, uSponge, edge);
    float gamma = uDampOpen + uDampEdge * sponge * sponge;
    s.g += uDt * uC2 * lap;
    s.g *= exp(-gamma * uDt);
    s.r += uDt * s.g;
    s.r *= exp(-uDampEdge * sponge * sponge * uDt);
    gl_FragColor = s;
  }
`;

const DISPLACE_FRAG = /* glsl */ `
  uniform sampler2D uState;
  uniform float uSize;
  uniform float uRadius;
  uniform float uHeight;
  uniform vec4 uOld[${MAX_HELIS}]; // x, z local m, bucket bottom depth below the surface (m), w = 1 if present
  uniform vec4 uNew[${MAX_HELIS}];
  varying vec2 vUv;
  // Height of the water column the bucket fills at this point (smooth edge: exp(−ρ⁶), as in the reference).
  float column(vec4 b, vec2 p) {
    if (b.w < 0.5) return 0.0;
    float rho = length(p - b.xy) / uRadius;
    return exp(-pow(rho, 6.0)) * clamp(b.z, 0.0, uHeight);
  }
  void main() {
    vec4 s = texture2D(uState, vUv);
    vec2 p = (vUv - 0.5) * uSize;
    for (int i = 0; i < ${MAX_HELIS}; i++) s.r += column(uOld[i], p) - column(uNew[i], p);
    gl_FragColor = s;
  }
`;

const vec4s = () => Array.from({ length: MAX_HELIS }, () => new THREE.Vector4());

/** The GPU heightfield of one dip site. Call `update` once per frame before the scene renders. */
export class WaterSim {
  readonly cellM = WAVES.sizeM / WAVES.cells;
  /** Rotor discs in patch coordinates (x, z, radius, head); also read by the water surface shader. */
  readonly rotors = vec4s();
  private a: THREE.WebGLRenderTarget;
  private b: THREE.WebGLRenderTarget;
  private scene = new THREE.Scene();
  private camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  private quad: THREE.Mesh;
  private step: THREE.ShaderMaterial;
  private displace: THREE.ShaderMaterial;
  private oldBuckets = vec4s();
  private newBuckets = vec4s();
  private carry = 0; // seconds of simulation owed to the wall clock
  private calm = true; // the state is all zeros (nothing to step)
  private idleS = Infinity; // seconds since anything last forced the water

  constructor(private gl: THREE.WebGLRenderer) {
    const opts: THREE.RenderTargetOptions = {
      type: THREE.HalfFloatType,
      format: THREE.RGBAFormat,
      minFilter: THREE.LinearFilter, // the surface shader reads it between texels; the step reads texel centres
      magFilter: THREE.LinearFilter,
      depthBuffer: false,
      stencilBuffer: false,
    };
    this.a = new THREE.WebGLRenderTarget(WAVES.cells, WAVES.cells, opts);
    this.b = new THREE.WebGLRenderTarget(WAVES.cells, WAVES.cells, opts);
    this.step = new THREE.ShaderMaterial({
      vertexShader: QUAD_VERT,
      fragmentShader: STEP_FRAG,
      uniforms: {
        uState: { value: null },
        uTexel: { value: new THREE.Vector2(1 / WAVES.cells, 1 / WAVES.cells) },
        uSize: { value: WAVES.sizeM },
        uDx: { value: this.cellM },
        uDt: { value: WAVES.dt },
        uC2: { value: (G * WAVES.lambdaRefM) / (2 * Math.PI) },
        uDampOpen: { value: WAVES.dampOpen },
        uDampEdge: { value: WAVES.dampEdge },
        uSponge: { value: WAVES.sponge },
        uTime: { value: 0 },
        uGust: { value: ROTOR.gust },
        uGustScale: { value: ROTOR.gustScaleM },
        uGustHz: { value: ROTOR.gustHz },
        uRotor: { value: this.rotors },
      },
    });
    this.displace = new THREE.ShaderMaterial({
      vertexShader: QUAD_VERT,
      fragmentShader: DISPLACE_FRAG,
      uniforms: {
        uState: { value: null },
        uSize: { value: WAVES.sizeM },
        uRadius: { value: BUCKET.radiusM },
        uHeight: { value: BUCKET.heightM },
        uOld: { value: this.oldBuckets },
        uNew: { value: this.newBuckets },
      },
    });
    this.quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.step);
    this.quad.frustumCulled = false;
    this.scene.add(this.quad);
    this.clear();
  }

  /** The current state texture (R = height m, G = velocity m/s), for the water surface shader. */
  get texture() {
    return this.a.texture;
  }

  /** Set helicopter `i`'s rotor disc (patch metres) and bucket; call for every slot each frame, then `update`. */
  setHeli(i: number, x: number, z: number, wash: Wash, bucketBottomDepthM: number | null) {
    this.rotors[i].set(x, z, wash.radiusM, wash.active ? wash.headM : 0);
    this.newBuckets[i].set(x, z, bucketBottomDepthM ?? 0, bucketBottomDepthM !== null && bucketBottomDepthM > 0 ? 1 : 0);
  }

  /** Advance the water by the frame's wall-clock time `delta` (s). */
  update(delta: number, time: number) {
    const forced = this.rotors.some((r) => r.w > 0) || this.newBuckets.some((b) => b.w > 0) || this.oldBuckets.some((b) => b.w > 0);
    this.idleS = forced ? 0 : this.idleS + delta;
    // Nothing near the water for 30 s: the ripples have died out (damping 0.15/s → 1 %). Stop stepping and zero it.
    if (this.idleS > 30) {
      if (!this.calm) this.clear();
      this.carry = 0;
      return;
    }
    this.calm = false;
    const previous = this.gl.getRenderTarget();
    this.render(this.displace); // the bucket moved from old to new this frame
    for (let i = 0; i < MAX_HELIS; i++) this.oldBuckets[i].copy(this.newBuckets[i]);
    this.carry = Math.min(this.carry + delta, WAVES.maxSteps * WAVES.dt);
    this.step.uniforms.uTime.value = time;
    while (this.carry >= WAVES.dt) {
      this.render(this.step);
      this.carry -= WAVES.dt;
    }
    this.gl.setRenderTarget(previous);
  }

  dispose() {
    this.a.dispose();
    this.b.dispose();
    this.step.dispose();
    this.displace.dispose();
    this.quad.geometry.dispose();
  }

  /** One pass: read state A, write state B, swap (ping-pong). */
  private render(material: THREE.ShaderMaterial) {
    material.uniforms.uState.value = this.a.texture;
    this.quad.material = material;
    this.gl.setRenderTarget(this.b);
    this.gl.render(this.scene, this.camera);
    [this.a, this.b] = [this.b, this.a];
  }

  private clear() {
    const previous = this.gl.getRenderTarget();
    const color = this.gl.getClearColor(new THREE.Color());
    const alpha = this.gl.getClearAlpha();
    this.gl.setClearColor(0x000000, 0);
    for (const t of [this.a, this.b]) {
      this.gl.setRenderTarget(t);
      this.gl.clear(true, false, false);
    }
    this.gl.setClearColor(color, alpha);
    this.gl.setRenderTarget(previous);
    this.calm = true;
  }
}
