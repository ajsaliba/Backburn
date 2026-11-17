// Sun, sky, haze, stars and water — driven by the episode's clock, so night looks like night
// (helicopters are grounded then, and the fire glow dominates the scene).
//
// The sky is a large sphere seen from inside, coloured by a tiny shader: a gradient from the horizon
// colour to the zenith colour plus a glow around the sun. Colours blend from day to dusk to night
// with the sim clock; stars fade in after sunset. The fog uses the same horizon colour, so distant
// terrain melts into the haze like on a hot Lebanese summer day. The world has no edge (World.tsx):
// sky, stars and the sun's shadow box travel with the camera, and the haze closes in before the
// streamed terrain ends. (drei's physical <Sky> was tried
// first, but it is far brighter than 1.0 and the bloom pass turned the whole picture white.)

import { Stars } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import { FLAGS } from "../lib/perf";
import { SHADOW_SNAP_M, SHADOWS, SUN_STEP_H } from "../lib/shadowCache";
import * as THREE from "three";
import { SKY } from "../lib/sky";
import { updateVehicleSky } from "../lib/vehicleLook";
import type { MapFile } from "../lib/data";
import type { Replay } from "../lib/replay";
import { type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

// Haze (visual only, 🔴 by eye): from this many half-windows, or from just beyond the point looked at, to FOG_FAR_M or
// FOG_DEPTH_M further, whichever is later.
const FOG_NEAR_HALVES = 2.2;
const FOG_FAR_M = 14000;
const FOG_DEPTH_M = 3000;

const DAY_HAZE = new THREE.Color("#c3d3e0");
const DUSK_HAZE = new THREE.Color("#d9a07a");
const NIGHT_HAZE = new THREE.Color("#0a0f1e");
const DAY_ZENITH = new THREE.Color("#3f7fc4");
const DUSK_ZENITH = new THREE.Color("#4a5a8a");
const NIGHT_ZENITH = new THREE.Color("#02040b");

const SKY_VERT = /* glsl */ `
  varying vec3 vDir;
  void main() {
    vDir = normalize(position);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const SKY_FRAG = /* glsl */ `
  uniform vec3 uHorizon;
  uniform vec3 uZenith;
  uniform vec3 uSunDir;
  uniform float uSunGlow; // 0 at night
  varying vec3 vDir;
  void main() {
    vec3 dir = normalize(vDir);
    float up = clamp(dir.y, 0.0, 1.0);
    vec3 col = mix(uHorizon, uZenith, pow(up, 0.45));
    float toSun = max(dot(dir, normalize(uSunDir)), 0.0);
    col += vec3(1.0, 0.85, 0.6) * (pow(toSun, 12.0) * 0.25 + pow(toSun, 900.0) * 1.5) * uSunGlow;
    gl_FragColor = vec4(col, 1.0);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

/** Sun elevation factor: 1 at noon, 0 at 06:00/18:00, negative at night (matches 18:00–06:00 grounding). */
export const sunHeight = (hour: number) => Math.sin((Math.PI * (hour - 6)) / 12);

// Screenshot aid (V2c): ?sun=9 lights the scene as at that hour, whatever the episode clock says (a low sun reads the
// relief). The clock and the data are not changed; App.tsx shows a note while it is on.
export const SUN_OVERRIDE = (() => {
  const v = Number(new URLSearchParams(window.location.search).get("sun"));
  return Number.isFinite(v) && v > 0 && v < 24 ? v : null;
})();

export default function Environment({ replay, playhead, info, map }: { replay: Replay; playhead: React.MutableRefObject<Playhead>; info: TerrainInfo; map: MapFile }) {
  const sun = useRef<THREE.DirectionalLight>(null);
  const sky = useRef<THREE.Mesh>(null);
  const { camera, controls } = useThree();
  const sunTarget = useMemo(() => new THREE.Object3D(), []);
  const hemi = useRef<THREE.HemisphereLight>(null);
  const zenith = useMemo(() => new THREE.Color(), []);
  const stars = useRef<THREE.Points>(null);
  const { scene, gl } = useThree();
  const haze = useMemo(() => new THREE.Color(), []);
  const sunDir = useMemo(() => new THREE.Vector3(), []);
  // V6 (lib/shadowCache.ts): the shadow map is redrawn only when what it shows changed.
  const lightDir = useMemo(() => new THREE.Vector3(), []);
  const shadowKey = useRef("");
  useEffect(() => {
    gl.shadowMap.autoUpdate = !FLAGS.shadowCache;
    SHADOWS.dirty = true;
    return () => {
      gl.shadowMap.autoUpdate = true;
    };
  }, [gl]);
  const skyMaterial = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: SKY_VERT,
        fragmentShader: SKY_FRAG,
        uniforms: { uHorizon: { value: new THREE.Color() }, uZenith: { value: new THREE.Color() }, uSunDir: { value: new THREE.Vector3() }, uSunGlow: { value: 1 } },
        side: THREE.BackSide,
        depthWrite: false,
        fog: false,
      }),
    [],
  );

  // Sea / reservoir plane: only if the window contains water near sea level.
  const water = useMemo(() => {
    const cells = map.layers.landcover.map((lc, i) => (lc === 80 ? info.heights[i] : NaN)).filter((h) => !Number.isNaN(h));
    if (cells.length < 30) return null;
    const level = Math.min(...cells);
    return (level - info.minElev) * info.exaggeration + 0.8;
  }, [map, info]);

  useFrame(() => {
    // Sky and stars are centred on the camera; the sun (and its shadow box) on the point looked at.
    sky.current?.position.copy(camera.position);
    stars.current?.position.copy(camera.position);
    const focus = (controls as unknown as { target?: THREE.Vector3 } | null)?.target;
    // The shadow box follows the point looked at in SHADOW_SNAP_M steps (a cached map stays valid in between).
    if (focus) sunTarget.position.set(Math.round(focus.x / SHADOW_SNAP_M) * SHADOW_SNAP_M, Math.round(focus.y / SHADOW_SNAP_M) * SHADOW_SNAP_M, Math.round(focus.z / SHADOW_SNAP_M) * SHADOW_SNAP_M);
    sunTarget.updateMatrixWorld();
    const hour = SUN_OVERRIDE ?? replay.hourAt(playhead.current.position);
    const h = sunHeight(hour);
    const day = THREE.MathUtils.clamp(h * 2.5, 0, 1);
    const dusk = THREE.MathUtils.clamp(1 - Math.abs(h) * 4, 0, 1);
    // Sun moves east → south → west through the day (X = east, Z = south).
    const az = (Math.PI * (hour - 6)) / 12;
    sunDir.set(-Math.cos(az), h, 0.4).normalize();
    // The light (and so the shadows) moves in SUN_STEP_H steps; the sky colours keep the continuous sun.
    const hq = Math.round(hour / SUN_STEP_H) * SUN_STEP_H;
    const azq = (Math.PI * (hq - 6)) / 12;
    const hhq = sunHeight(hq);
    lightDir.set(-Math.cos(azq), hhq, 0.4).normalize();
    const key = `${hq.toFixed(3)}|${sunTarget.position.x}|${sunTarget.position.y}|${sunTarget.position.z}`;
    if (SHADOWS.dirty || key !== shadowKey.current) {
      shadowKey.current = key;
      SHADOWS.dirty = false;
      gl.shadowMap.needsUpdate = true;
    }

    haze.copy(NIGHT_HAZE).lerp(DAY_HAZE, day).lerp(DUSK_HAZE, dusk * 0.6);
    scene.background = haze;
    if (scene.fog) {
      const fog = scene.fog as THREE.Fog;
      fog.color.copy(haze);
      // The haze starts beyond the map looked at, however far the camera is (V2 2026-11-15: zoomed out, the camera stood
      // 5–11 km from the window and the fixed 6.3–14 km haze washed the whole map, trees first, into a milky blur).
      const look = focus ? camera.position.distanceTo(focus) : 0;
      fog.near = Math.max(FOG_NEAR_HALVES * info.half, look + info.half * 0.9);
      fog.far = Math.max(FOG_FAR_M, fog.near + FOG_DEPTH_M);
    }
    zenith.copy(NIGHT_ZENITH).lerp(DAY_ZENITH, day).lerp(DUSK_ZENITH, dusk * 0.5);
    skyMaterial.uniforms.uHorizon.value.copy(haze);
    skyMaterial.uniforms.uZenith.value.copy(zenith);
    skyMaterial.uniforms.uSunDir.value.copy(sunDir);
    skyMaterial.uniforms.uSunGlow.value = THREE.MathUtils.clamp(h * 4 + 0.3, 0, 1);
    if (stars.current) stars.current.visible = h < 0.05;
    if (sun.current) {
      sun.current.position.copy(lightDir).multiplyScalar(3000).setY(Math.max(hhq, 0.05) * 3000).add(sunTarget.position);
      sun.current.intensity = 0.1 + 2.6 * day;
      sun.current.color.set(dusk > 0.3 ? "#ffbf85" : "#fff4e2");
    }
    if (hemi.current) hemi.current.intensity = 0.1 + 0.6 * day;
    // Share the sky with the water (lib/sky.ts).
    SKY.sunDir.copy(sunDir);
    SKY.sunColor.set(dusk > 0.3 ? "#ffbf85" : "#fff4e2");
    SKY.sunIntensity = 0.1 + 2.6 * day;
    SKY.horizon.copy(haze);
    SKY.zenith.copy(zenith);
    SKY.day = day;
    updateVehicleSky(gl); // vehicles reflect this sky (rebuilt only when the light changes, lib/vehicleLook.ts)
  });

  return (
    <>
      <fog attach="fog" args={["#c3d3e0", FOG_NEAR_HALVES * info.half, FOG_FAR_M]} />
      <mesh ref={sky} material={skyMaterial} renderOrder={-1}>
        <sphereGeometry args={[30000, 32, 16]} />
      </mesh>
      <primitive object={sunTarget} />
      <Stars ref={stars} radius={9000} depth={3000} count={5000} factor={250} saturation={0} fade />
      <hemisphereLight ref={hemi} args={["#cfe3ff", "#4a3f30", 0.6]} />
      <directionalLight ref={sun} target={sunTarget} castShadow intensity={2} shadow-mapSize={[2048, 2048]} shadow-bias={-0.0004} shadow-normalBias={1.5}>
        <orthographicCamera attach="shadow-camera" args={[-2200, 2200, 2200, -2200, 10, 9000]} />
      </directionalLight>
      {water !== null && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, water, 0]}>
          <planeGeometry args={[info.half * 2, info.half * 2]} />
          <meshStandardMaterial color="#2f6fa8" transparent opacity={0.82} roughness={0.15} metalness={0.1} />
        </mesh>
      )}
    </>
  );
}
