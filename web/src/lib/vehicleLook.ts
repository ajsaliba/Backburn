// Shared materials for the vehicles (helicopter, fire engine, drone) and the sky they reflect (D127, viewer only).
//
// Why shared: every unit used to create ~30 materials of its own. One set for all units = fewer shader programs and
// one place to tune paint, glass and chrome.
//
// Why a reflection map: paint, glass and chrome look like plastic without something to reflect. The scene has no
// environment map (lighting all the trees and the ground with one would change their calibrated colours), so only
// these vehicle materials get one: a small image of the current sky, built with three's PMREMGenerator (the
// pre-filtered cube map that MeshStandardMaterial reads for reflections). It is rebuilt only when the light has
// changed noticeably (DAY_STEPS steps between night and full day), never every frame: one rebuild takes a few ms.

import * as THREE from "three";
import { SKY } from "./sky";

const DAY_STEPS = 6; // rebuilds between night and day (🔴 visual: the eye does not see finer steps in a reflection)
const GROUND = new THREE.Color("#5a4d3c"); // lower half of the reflection: sunlit dry earth

const registry: THREE.MeshStandardMaterial[] = [];

/** Remember a material so it receives the sky reflection, and return it. */
function reflective<T extends THREE.MeshStandardMaterial>(m: T, intensity: number): T {
  m.envMapIntensity = intensity;
  registry.push(m);
  return m;
}

const paints = new Map<string, THREE.MeshPhysicalMaterial>();

/** Glossy vehicle paint with a clear coat (one material per colour, cached). */
export function paint(color: string): THREE.MeshPhysicalMaterial {
  let m = paints.get(color);
  if (!m) {
    m = reflective(new THREE.MeshPhysicalMaterial({ color, roughness: 0.38, metalness: 0.15, clearcoat: 0.8, clearcoatRoughness: 0.25 }), 0.9);
    paints.set(color, m);
  }
  return m;
}

export const MAT = {
  glass: reflective(new THREE.MeshStandardMaterial({ color: "#16212c", roughness: 0.04, metalness: 0.85 }), 1.4),
  chrome: reflective(new THREE.MeshStandardMaterial({ color: "#c9ccd0", roughness: 0.18, metalness: 1 }), 1.2),
  steel: reflective(new THREE.MeshStandardMaterial({ color: "#7d8288", roughness: 0.45, metalness: 0.8 }), 0.8),
  darkMetal: reflective(new THREE.MeshStandardMaterial({ color: "#2b2d30", roughness: 0.55, metalness: 0.6 }), 0.5),
  rubber: new THREE.MeshStandardMaterial({ color: "#151515", roughness: 0.95 }),
  blade: reflective(new THREE.MeshStandardMaterial({ color: "#222427", roughness: 0.5, metalness: 0.3 }), 0.4),
  tip: new THREE.MeshStandardMaterial({ color: "#e8c92a", roughness: 0.5 }), // painted blade tips (seen from the ground)
  white: reflective(new THREE.MeshStandardMaterial({ color: "#eeeeea", roughness: 0.4, metalness: 0.1 }), 0.6),
  bucket: new THREE.MeshStandardMaterial({ color: "#e2541f", roughness: 0.75, side: THREE.DoubleSide }), // PVC fabric
  rope: new THREE.MeshStandardMaterial({ color: "#1a1a1a", roughness: 0.9 }),
  hose: new THREE.MeshStandardMaterial({ color: "#b8241c", roughness: 0.8 }),
  // Lights: their emissive intensity is set per frame by the unit (blinking, night only).
  navRed: new THREE.MeshStandardMaterial({ color: "#ff2a2a", emissive: "#ff2a2a", emissiveIntensity: 2 }),
  navGreen: new THREE.MeshStandardMaterial({ color: "#2aff5a", emissive: "#2aff5a", emissiveIntensity: 2 }),
  head: new THREE.MeshStandardMaterial({ color: "#fff6dd", emissive: "#fff2cc", emissiveIntensity: 0.3 }),
  tail: new THREE.MeshStandardMaterial({ color: "#7a0a0a", emissive: "#ff1a1a", emissiveIntensity: 0.2 }),
  // Model files (lib/unitAssets.ts, D192): their own vertex colours; painted metal (vehicles) or matte (site models).
  modelPaint: reflective(new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.5, metalness: 0.2 }), 0.7),
  modelMatte: new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.8, metalness: 0.1 }),
};

/** Night amount 0 (day) … 1 (night) from the shared sky: headlights and navigation lights follow it. */
export const nightAmount = () => THREE.MathUtils.clamp(1 - SKY.day * 1.6, 0, 1);

// ---------- the sky reflection

let pmrem: THREE.PMREMGenerator | null = null;
let envTarget: THREE.WebGLRenderTarget | null = null;
let builtStep = -1;
let pmremGl: THREE.WebGLRenderer | null = null;
const skyScene = new THREE.Scene();
const skyUniforms = { uHorizon: { value: new THREE.Color() }, uZenith: { value: new THREE.Color() }, uGround: { value: GROUND.clone() }, uSunDir: { value: new THREE.Vector3() }, uSun: { value: new THREE.Color() } };
skyScene.add(
  new THREE.Mesh(
    new THREE.SphereGeometry(10, 32, 16),
    new THREE.ShaderMaterial({
      side: THREE.BackSide,
      uniforms: skyUniforms,
      vertexShader: /* glsl */ `varying vec3 vDir; void main() { vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      // Same gradient as the sky dome (Environment.tsx) above the horizon, earth below, a bright sun spot.
      fragmentShader: /* glsl */ `
        uniform vec3 uHorizon; uniform vec3 uZenith; uniform vec3 uGround; uniform vec3 uSunDir; uniform vec3 uSun;
        varying vec3 vDir;
        void main() {
          vec3 d = normalize(vDir);
          vec3 sky = mix(uHorizon, uZenith, pow(clamp(d.y, 0.0, 1.0), 0.45));
          vec3 col = d.y >= 0.0 ? sky : mix(uHorizon, uGround, clamp(-d.y * 6.0, 0.0, 1.0));
          col += uSun * pow(max(dot(d, normalize(uSunDir)), 0.0), 300.0) * 4.0;
          gl_FragColor = vec4(col, 1.0);
        }`,
    }),
  ),
);

/**
 * Rebuild the vehicles' sky reflection if the light has changed by one step (Environment.tsx calls this every frame;
 * it returns at once otherwise). Night: the reflection goes almost black, so vehicles are lit by the fire, not the sky.
 */
export function updateVehicleSky(gl: THREE.WebGLRenderer) {
  // A new episode remounts the canvas (new renderer, V6): the generator and target of the old one are dropped.
  if (pmremGl !== gl) {
    pmrem = null;
    envTarget = null;
    pmremGl = gl;
    builtStep = -1;
  }
  const step = Math.round(SKY.day * DAY_STEPS);
  if (step === builtStep) return;
  builtStep = step;
  skyUniforms.uHorizon.value.copy(SKY.horizon);
  skyUniforms.uZenith.value.copy(SKY.zenith);
  skyUniforms.uGround.value.copy(GROUND).multiplyScalar(0.05 + 0.95 * SKY.day);
  skyUniforms.uSunDir.value.copy(SKY.sunDir);
  skyUniforms.uSun.value.copy(SKY.sunColor).multiplyScalar(SKY.day);
  pmrem ??= new THREE.PMREMGenerator(gl);
  const next = pmrem.fromScene(skyScene, 0.02);
  for (const m of registry) {
    m.envMap = next.texture;
    m.needsUpdate = true; // first assignment switches the shader to the reflection variant; later ones are cheap
  }
  envTarget?.dispose();
  envTarget = next;
}
