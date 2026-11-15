// Where the units come from and where they get their water (PROJECT.md §5.4), drawn in the world:
//
// - Reservoir (dip site): the water the helicopters fill their Bambi buckets from, for each dip site outside the
//   window. On real tiles these are real places (D101: the nearest sea point, Lake Qaraoun, Chabrouh, ...), labelled
//   with their name from the map's `places`; the round lake is a stand-in for the shore (the world outside the window
//   is procedural). Synthetic maps ASSUME one (scenario dip_distance_km), labelled "Dip site (assumed)". It sits in a
//   basin carved by lib/terrain.ts, with a smooth shore and a small water shader (WATER_FRAG). Around the dip point
//   the surface is a real wave simulation (lib/waterSim.ts, D125): rotor downwash and the bucket move the water.
// - Helibase (V3b, D192): concrete hardstand turned to the wind, three marked landing decks (one per helicopter, each
//   parked on its own, facing into the wind), hangar, fuel bowser, water tank, windsock, floodlights, access road.
//   Helicopters take off from here, refuel here, and stay on their pads at night. On real tiles it is the nearest air
//   base (named), 8–30 km outside the window.
// - Staging area / incident command post (ICP): where engines and drones wait and drones swap batteries.
// - Water points: where engines refill their tank — hydrants/tanks at the village edges and lake
//   shores (the sim parks them on cells a truck can actually reach). Drawn at the roadside of that cell,
//   clear of roads, trees and houses (lib/waterPoints.ts, D95).
//
// Positions come from the map file's meta (written by the env for this episode). Real sizes; the
// labels say what each place is.

import { Html } from "@react-three/drei";
import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { loadSiteModels, type SiteModels } from "../lib/treeModels";
import * as THREE from "three";
import type { MapFile } from "../lib/data";
import { WATER_POINT_RADIUS_M, drawnWaterSites, type WaterSite, stationSpot } from "../lib/waterPoints";
import { fbm } from "../lib/noise";
import type { Replay } from "../lib/replay";
import { SKY } from "../lib/sky";
import { makeSample, sampleTrack, type Track } from "../lib/tracks";
import { bucketDepth, MAX_HELIS, ROTOR, rotorWash, WaterSim, WAVES, type Wash } from "../lib/waterSim";
import { type Flat, groundY, LAKE_FREEBOARD_M, lakeSurfaceY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";
import { registerSite, SCENE_SITES } from "../lib/probe";
import { baseToEpisode, DECK_H_M, helibaseLayout, PAD_COUNT, PAD_M, padX, type HelibaseLayout } from "../lib/helibase";
import type { BaseAsset } from "../lib/unitAssets";
import { MAT, nightAmount } from "../lib/vehicleLook";
import { useUnitAssets } from "./UnitModels";
const TANK_R_M = 1.8; // water-point tank radius

const WATER_POINT_SCALE = 1; // true size (REALISM_BRIEF Part C; was 2.2): a 3.6 m tank; the blue ring marks it from afar

/** A real off-map dip site of the map file (D101). */
type DipPlace = NonNullable<NonNullable<MapFile["meta"]["places"]>["dip_sites"]>[number];

interface Props {
  map: MapFile;
  info: TerrainInfo;
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  showLabels: boolean;
  tracks: Track[]; // the units' smooth tracks (Scene builds them once): helicopters force the water at the dip site
}

function PlaceLabel({ text, sub, y }: { text: string; sub?: string; y: number }) {
  return (
    <group position={[0, y, 0]}>
      <Html center zIndexRange={[9, 0]} style={{ pointerEvents: "none" }}>
        <div className="place-label">
          <span>{text}</span>
          {sub && <span className="place-label-sub">{sub}</span>}
        </div>
      </Html>
    </group>
  );
}

// Helibase layout in the base's local frame (lib/helibase.ts: −Z = into the wind, the pads in a row across it at z = 0).
// Everything else stands behind the row (downwind, +Z) or beside it, out of the take-off and landing paths. 🔴 sizes.
const HARDSTAND = { x0: -72, x1: 72, z0: -24, z1: 68 }; // concrete, inside the levelled 120 m (lib/terrain.ts)
const SUPPORT: Record<string, [number, number, number]> = {
  // [x, y, z] in the base frame
  hangar: [-34, 0, 46], // 26 × 26 m maintenance hangar, door towards the pads
  bowser: [10, 0, 34], // fuel bowser (2,700 L towed tank), parked on the hardstand
  tank: [32, 0, 44], // water tank (ground steel tank, 6 m across)
  sock: [-58, 0, -6], // windsock beside the row, seen from every pad
  mast: [58, 0, -6], // weather mast
  lightA: [-60, 0, 30], // floodlight masts (16 m) at the back corners
  lightB: [60, 0, 30],
};
const HANGAR_SCALE: [number, number, number] = [1.6, 0.95, 1.6]; // the 16 m depot hangar → 26 × 10.6 m 🔴
const BOWSER_SCALE = 1.4; // 1,000 L water bowser → ≈ 2,700 L fuel bowser 🔴
const ROAD = { x: 50, length: 320, width: 6 }; // access road out of the back of the hardstand 🔴
const PAD_LIGHTS = 12; // green edge lights around each landing deck (TLOF perimeter lights are green)
const PAD_LIGHT_GEO = new THREE.CylinderGeometry(0.12, 0.15, 0.3, 8);
const PAD_LIGHT_MAT = new THREE.MeshStandardMaterial({ color: "#3cff6a", emissive: "#3cff6a", emissiveIntensity: 0.5 });
const FLOOD_MAT = new THREE.MeshStandardMaterial({ color: "#fff4d6", emissive: "#fff1c8", emissiveIntensity: 0.2 });

/** The access road: a 6 m asphalt ribbon on the terrain from the hardstand's back edge (base-local frame). The
 * episode's roads are cut to its window and the helibase is 8–30 km outside it, so this road cannot be joined to the
 * recorded network; it is drawn to the edge of the base's own ground and stops (docs/audit/viewer/DATA_REQUESTS.md). */
function accessRoad(info: TerrainInfo, layout: HelibaseLayout, g0: number): THREE.BufferGeometry {
  const pos: number[] = [];
  const idx: number[] = [];
  const steps = ROAD.length / 5;
  for (let k = 0; k <= steps; k++) {
    const lz = HARDSTAND.z1 - 2 + k * 5;
    for (const side of [-1, 1]) {
      const lx = ROAD.x + (side * ROAD.width) / 2;
      const [ex, ey] = baseToEpisode(layout, lx, lz);
      pos.push(lx, groundY(info, ex, ey) - g0 + 0.15, lz);
    }
    if (k > 0) idx.push(2 * k - 2, 2 * k - 1, 2 * k, 2 * k - 1, 2 * k + 1, 2 * k);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  return geo;
}

/** Site keys for the scene check (stable references, so each registration effect runs once). */
const BASE_SITES: Record<string, [string, string]> = Object.fromEntries(
  ["deck-0", "deck-1", "deck-2", "hangar", "bowser", "tank", "sock", "mast", "lightA", "lightB"].map((k) => [k, [`helibase-${k}`, k.replace(/-\d$/, "")]]),
);

/**
 * The helibase (V3b, D192): a levelled concrete hardstand turned to the episode's wind, three marked landing decks in a
 * row across it (one per helicopter; Units.tsx parks each on its own, facing into the wind), a maintenance hangar, a
 * fuel bowser, a water tank, a windsock that follows the recorded wind, a weather mast, floodlight masts, green deck
 * edge lights, and an access road. Models: Polyfork (CC BY 4.0, web/ASSETS.md); tank and lights built here.
 */
function Helibase({ info, layout, name, showLabels, models, base, replay, playhead }: { info: TerrainInfo; layout: HelibaseLayout; name?: string; showLabels: boolean; models: SiteModels | null; base: BaseAsset | null; replay: Replay; playhead: React.MutableRefObject<Playhead> }) {
  const sock = useRef<THREE.Group>(null);
  const lights = useRef<THREE.InstancedMesh>(null);
  const g = groundY(info, layout.x, layout.y);
  const road = useMemo(() => accessRoad(info, layout, g), [info, layout, g]);
  useEffect(() => () => road.dispose(), [road]);
  useLayoutEffect(() => {
    const m = lights.current;
    if (!m) return;
    const o = new THREE.Object3D();
    for (let k = 0; k < PAD_COUNT; k++)
      for (let i = 0; i < PAD_LIGHTS; i++) {
        // around the deck's square edge, 0.4 m outside it
        const a = (i / PAD_LIGHTS) * Math.PI * 2;
        const r = (PAD_M / 2 + 0.4) / Math.max(Math.abs(Math.cos(a)), Math.abs(Math.sin(a)));
        o.position.set(padX(k) + Math.cos(a) * r, 0.15, Math.sin(a) * r);
        o.updateMatrix();
        m.setMatrixAt(k * PAD_LIGHTS + i, o.matrix);
      }
    m.instanceMatrix.needsUpdate = true;
  }, []);
  useFrame(({ clock }) => {
    const night = nightAmount();
    PAD_LIGHT_MAT.emissiveIntensity = 0.5 + 3.5 * night;
    FLOOD_MAT.emissiveIntensity = 0.2 + 6 * night;
    if (sock.current) {
      // The sock points downwind of the recorded wind; the base was laid out for the first frame's wind (+Z downwind).
      const f = replay.frames[Math.min(replay.frames.length - 1, Math.floor(playhead.current.position))];
      const veer = THREE.MathUtils.degToRad(f.wind.dir - layout.windFrom);
      sock.current.rotation.y = -veer + 0.05 * Math.sin(clock.elapsedTime * 2.3);
    }
  });
  const site = (key: string) => BASE_SITES[key];
  const at = (key: string, y = 0): [number, number, number] => [SUPPORT[key][0], y, SUPPORT[key][2]];
  return (
    <group position={[toWorldX(info, layout.x), g, toWorldZ(info, layout.y)]} rotation={[0, layout.turn, 0]}>
      {/* hardstand: concrete slab on the levelled ground */}
      <mesh position={[(HARDSTAND.x0 + HARDSTAND.x1) / 2, -0.85, (HARDSTAND.z0 + HARDSTAND.z1) / 2]} receiveShadow>
        <boxGeometry args={[HARDSTAND.x1 - HARDSTAND.x0, 2, HARDSTAND.z1 - HARDSTAND.z0]} />
        <meshStandardMaterial color="#9a9890" roughness={0.95} />
      </mesh>
      <mesh geometry={road} receiveShadow>
        <meshStandardMaterial color="#4a4a4c" roughness={0.95} />
      </mesh>
      {base && (
        <>
          {[0, 1, 2].map((k) => (
            <group key={k} position={[padX(k), 0, 0]}>
              <SiteModel geometry={base.deck} position={[0, 0, 0]} scale={[PAD_M, DECK_H_M, PAD_M]} site={site(`deck-${k}`)} />
              <mesh geometry={base.decal} material={MAT.modelMatte} position={[0, DECK_H_M + 0.03, 0]} scale={[PAD_M * 0.8, 1, PAD_M * 0.8]} receiveShadow />
            </group>
          ))}
          <SiteModel geometry={base.hangar} position={at("hangar")} scale={HANGAR_SCALE} site={site("hangar")} />
          <SiteModel geometry={base.bowser} position={at("bowser")} turn={Math.PI / 2} scale={[BOWSER_SCALE, BOWSER_SCALE, BOWSER_SCALE]} metal={0.3} site={site("bowser")} />
          <SiteModel geometry={base.floodlight} position={at("lightA")} metal={0.4} site={site("lightA")} />
          <SiteModel geometry={base.floodlight} position={at("lightB")} metal={0.4} site={site("lightB")} />
          {[at("lightA", 16.2), at("lightB", 16.2)].map((p, i) => (
            <mesh key={i} position={p} material={FLOOD_MAT}>
              <boxGeometry args={[2.6, 0.9, 0.2]} />
            </mesh>
          ))}
          <SiteModel geometry={base.sockMast} position={at("sock")} metal={0.3} site={site("sock")} />
          <group position={at("sock")}>
            <group ref={sock} position={base.sock.at}>
              <mesh geometry={base.sock.geometry} material={MAT.modelMatte} castShadow />
            </group>
          </group>
        </>
      )}
      {/* water tank: a ground steel tank on a plinth, 6 m across, 4.5 m tall, with its ladder */}
      <group position={at("tank")}>
        <SiteMesh site={site("tank")} position={[0, 2.25, 0]}>
          <cylinderGeometry args={[3, 3, 4.5, 24]} />
          <meshStandardMaterial color="#8a9488" roughness={0.6} metalness={0.4} />
        </SiteMesh>
        <mesh position={[0, 4.6, 0]}>
          <coneGeometry args={[3.05, 0.6, 24]} />
          <meshStandardMaterial color="#7b847a" roughness={0.6} metalness={0.4} />
        </mesh>
        <mesh position={[0, 2.4, -3.1]}>
          <boxGeometry args={[0.5, 4.8, 0.08]} />
          <meshStandardMaterial color="#555b55" metalness={0.6} roughness={0.5} />
        </mesh>
      </group>
      {models && <SiteModel geometry={models.mast} position={at("mast")} metal={0.4} site={site("mast")} />}
      <instancedMesh ref={lights} args={[PAD_LIGHT_GEO, PAD_LIGHT_MAT, PAD_COUNT * PAD_LIGHTS]} position={[0, DECK_H_M, 0]} />
      {showLabels && <PlaceLabel text={name ?? "Helibase"} sub={name ? "helibase · refuel · night parking" : "refuel · night parking"} y={40} />}
    </group>
  );
}

/** A primitive site mesh registered for the scene check like a site model. */
function SiteMesh({ site, position, children }: { site: [string, string]; position: [number, number, number]; children: React.ReactNode }) {
  const ref = useRef<THREE.Mesh>(null);
  useEffect(() => {
    registerSite(site[0], site[1], ref.current);
    return () => registerSite(site[0], site[1], null);
  }, [site]);
  return (
    <mesh ref={ref} position={position} castShadow receiveShadow>
      {children}
    </mesh>
  );
}

function Staging({ info, x, y, showLabels }: { info: TerrainInfo; x: number; y: number; showLabels: boolean }) {
  const g = groundY(info, x, y);
  return (
    <group position={[toWorldX(info, x), g, toWorldZ(info, y)]}>
      <mesh position={[0, 0.12, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <circleGeometry args={[42, 40]} />
        <meshStandardMaterial color="#8a7b66" roughness={1} />
      </mesh>
      {/* command tent */}
      <group position={[-18, 0, -14]}>
        <mesh position={[0, 1.5, 0]} castShadow>
          <boxGeometry args={[9, 3, 6]} />
          <meshStandardMaterial color="#efeee8" roughness={0.9} />
        </mesh>
        <mesh position={[0, 3.9, 0]} rotation={[0, Math.PI / 4, 0]} scale={[1.5, 1, 1]} castShadow>
          <coneGeometry args={[4.6, 1.8, 4]} />
          <meshStandardMaterial color="#c0161f" roughness={0.8} />
        </mesh>
      </group>
      {/* flag pole */}
      <mesh position={[-6, 5, -20]}>
        <cylinderGeometry args={[0.08, 0.1, 10, 6]} />
        <meshStandardMaterial color="#cfcfcf" />
      </mesh>
      <mesh position={[-5, 9.2, -20]}>
        <boxGeometry args={[2, 1.2, 0.05]} />
        <meshStandardMaterial color="#ff6a1a" side={THREE.DoubleSide} />
      </mesh>
      {showLabels && <PlaceLabel text="Staging · ICP" sub="engines · drone battery swap" y={26} />}
    </group>
  );
}

/**
 * Civil Defence station (V2): where the episode records it (`places.stations`, format v2) — engines, hand crews and
 * drones start here. A two-storey white station with its garage doors and the orange band of the Lebanese Civil
 * Defence (🔴 look from photos; true size, about 18 × 12 m).
 */
/** One site model (lib/treeModels.ts): its own vertex colours, a matte painted finish (`metal` for bare steel). */
function SiteModel({ geometry, position, turn = 0, metal = 0.1, scale = [1, 1, 1], site }: { geometry: THREE.BufferGeometry; position: [number, number, number]; turn?: number; metal?: number; scale?: [number, number, number]; site: [string, string] }) {
  // The scene check (lib/probe.ts) measures where each model really stands: [unique key, kind].
  const ref = useRef<THREE.Mesh>(null);
  useEffect(() => {
    registerSite(site[0], site[1], ref.current);
    return () => registerSite(site[0], site[1], null);
  }, [site]);
  return (
    <mesh ref={ref} geometry={geometry} position={position} rotation={[0, turn, 0]} scale={scale} castShadow receiveShadow>
      <meshStandardMaterial vertexColors roughness={0.72} metalness={metal} />
    </mesh>
  );
}

function Station({ map, info, x, y, showLabels, models }: { map: MapFile; info: TerrainInfo; x: number; y: number; showLabels: boolean; models: SiteModels | null }) {
  const spot = stationSpot(map, x, y);
  const g = groundY(info, spot.x, spot.y);
  return (
    <group position={[toWorldX(info, spot.x), g - 0.8, toWorldZ(info, spot.y)]} rotation={[0, spot.angle, 0]}>
      {/* Site models (V2c): the station building and a water tower beside it; the plain box is drawn until they load. */}
      {models && <SiteModel geometry={models.tower} position={[14, 0.8, 3]} metal={0.35} site={siteKeys(x, y).tower} />}
      {models && <SiteModel geometry={models.station} position={[0, 0.8, 0]} site={siteKeys(x, y).station} />}
      {!models && (
        <>
      <mesh position={[0, 3.9, 0]} castShadow receiveShadow>
        <boxGeometry args={[18, 7.8, 12]} />
        <meshStandardMaterial color="#ecebe4" roughness={0.85} />
      </mesh>
      <mesh position={[0, 6.6, 0]}>
        <boxGeometry args={[18.08, 0.7, 12.08]} />
        <meshStandardMaterial color="#e8641e" roughness={0.7} />
      </mesh>
      {/* garage doors on the side facing the road (local −Z after the turn) */}
      {[-5, 0, 5].map((dx) => (
        <mesh key={dx} position={[dx, 2.2, -6.02]} rotation={[0, Math.PI, 0]}>
          <planeGeometry args={[3.6, 3.8]} />
          <meshStandardMaterial color="#c43a1c" roughness={0.6} />
        </mesh>
      ))}
        </>
      )}
      <mesh position={[0, 0.9, -10]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[18, 10]} />
        <meshStandardMaterial color="#5d5a55" roughness={0.95} />
      </mesh>
      {showLabels && <PlaceLabel text="Civil Defence station" sub="engines · hand crews · drones start here" y={24} />}
    </group>
  );
}

// ---------- water shader (D96). Physically motivated, all in one pass:
// - Waves: six directional deep-water waves around the wind direction (wavelength 0.8–9 m, dispersion ω = √(g k),
//   slope ∝ wind speed) plus fine noise ripples; only their SLOPES are used, to tilt the normal (the mesh is flat).
// - Reflection: the current sky (lib/sky.ts) along the reflected ray, weighted by Schlick's Fresnel term
//   (F0 = 0.02 for water: ~2 % looking straight down, a mirror at grazing angles), plus the sun's glint.
// - Body: light absorbed with depth (Beer–Lambert, red first): the shallow shore shows its brown bed and fades
//   into the bank (transparent), deep water turns dark teal. Depth comes from the basin lib/terrain.ts carves:
//   depth = LAKE_DEPTH (1 − ρ²) − freeboard, ρ = distance / radius.
// - A thin broken foam line where the water is shallower than 0.3 m.
// - Interactive water near the dip site (D125, lib/waterSim.ts): the slope of the GPU heightfield (bucket rings,
//   downwash dimple and chop) is added to the wave slope. Under a helicopter the rotor's wall jet is a local wind:
//   where it is stronger than the real wind, the waves run outward from the rotor at that speed, whitecap spray
//   appears above 11 m/s (Beaufort 6, where whitecaps start) and water breaks where the heightfield slope passes 0.3.
const WATER_VERT = /* glsl */ `
  varying vec2 vUv;
  varying vec3 vWorld;
  #include <fog_pars_vertex>
  void main() {
    vUv = uv;
    vec4 world = modelMatrix * vec4(position, 1.0);
    vWorld = world.xyz;
    vec4 mvPosition = viewMatrix * world;
    gl_Position = projectionMatrix * mvPosition;
    #include <fog_vertex>
  }
`;
const WATER_FRAG = /* glsl */ `
  uniform float uTime;
  uniform vec3 uSunDir;
  uniform vec3 uSunColor;
  uniform float uSunIntensity;
  uniform vec3 uHorizon;
  uniform vec3 uZenith;
  uniform float uDay;
  uniform vec2 uWindDir;   // world XZ, the way the wind blows
  uniform float uWind;     // m/s
  uniform float uMaxDepth; // m, basin depth at the centre
  uniform float uFreeboard;
  uniform vec2 uLakeCenter;  // world XZ of the lake (and of the wave patch)
  uniform sampler2D uWaves;  // R = heightfield height (m)
  uniform float uWaveSize;   // patch side, m
  uniform float uWaveCell;   // patch cell, m
  uniform vec4 uWash[${MAX_HELIS}]; // rotor discs: x, z (m from the lake centre), radius m, wall-jet speed m/s
  varying vec2 vUv;
  varying vec3 vWorld;
  #include <fog_pars_fragment>
  float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
  }
  vec3 skyAlong(vec3 dir) {
    return mix(uHorizon, uZenith, pow(clamp(dir.y, 0.0, 1.0), 0.45));
  }
  void main() {
    vec2 p = vWorld.xz;
    vec2 local = p - uLakeCenter;
    float dist = length(cameraPosition - vWorld);
    // Local wind: the real wind, or a rotor's wall jet where that is stronger (speed ~ 1/r beyond the disc,
    // blowing outward from it).
    float wind = uWind;
    vec2 windDir = uWindDir;
    for (int i = 0; i < ${MAX_HELIS}; i++) {
      vec4 w = uWash[i];
      if (w.w <= 0.0) continue;
      vec2 off = local - w.xy;
      float r = max(length(off), 0.5);
      float jet = w.w * min(1.0, w.z / r);
      float take = clamp((jet - wind) / 3.0, 0.0, 1.0);
      windDir = normalize(mix(windDir, off / r, take) + 1e-4);
      wind = max(wind, jet);
    }
    float spray = smoothstep(11.0, 14.0, wind);
    // Waves fade with distance (they would only alias), and grow with the wind (calm ≈ glassy).
    float sea = clamp(wind / 8.0, 0.12, 1.2) * (1.0 - smoothstep(600.0, 3000.0, dist));
    vec2 slope = vec2(0.0);
    for (int i = 0; i < 6; i++) {
      float fi = float(i);
      float ang = (fi - 2.5) * 0.28 + 0.15 * sin(fi * 7.3);
      vec2 d = vec2(windDir.x * cos(ang) - windDir.y * sin(ang), windDir.x * sin(ang) + windDir.y * cos(ang));
      float lambda = 9.0 / pow(1.55, fi);          // 9 m … 1 m
      float k = 6.2831853 / lambda;
      float omega = sqrt(9.81 * k);                // deep-water dispersion
      float steep = 0.09 * sea / (1.0 + 0.25 * fi); // slope amplitude (k·a)
      slope += d * steep * cos(k * dot(d, p) - omega * uTime + fi * 1.7);
    }
    // Fine capillary ripples (noise gradient), drifting downwind.
    vec2 q = p * 1.3 - windDir * uTime * 0.6;
    float e = 0.1;
    float n0 = noise(q);
    slope += 0.05 * sea * vec2(noise(q + vec2(e, 0.0)) - n0, noise(q + vec2(0.0, e)) - n0) / e;
    // The heightfield's own slope (central differences, one cell either side).
    float steep = 0.0;
    vec2 wuv = local / uWaveSize + 0.5;
    if (wuv.x > 0.0 && wuv.x < 1.0 && wuv.y > 0.0 && wuv.y < 1.0) {
      float t = uWaveCell / uWaveSize;
      vec2 g = vec2(texture2D(uWaves, wuv + vec2(t, 0.0)).r - texture2D(uWaves, wuv - vec2(t, 0.0)).r,
                    texture2D(uWaves, wuv + vec2(0.0, t)).r - texture2D(uWaves, wuv - vec2(0.0, t)).r) / (2.0 * uWaveCell);
      slope += g;
      steep = length(g);
    }
    vec3 n = normalize(vec3(-slope.x, 1.0, -slope.y));

    vec3 v = normalize(cameraPosition - vWorld);
    float cosT = max(dot(n, v), 0.0);
    float fresnel = 0.02 + 0.98 * pow(1.0 - cosT, 5.0);
    vec3 reflected = skyAlong(reflect(-v, n));
    // Sun glint (Blinn-Phong, very sharp) — the sun's own colour and strength.
    vec3 h = normalize(uSunDir + v);
    float glint = pow(max(dot(n, h), 0.0), 600.0) * 40.0 + pow(max(dot(n, h), 0.0), 60.0) * 0.4;
    vec3 sunLight = uSunColor * uSunIntensity * step(0.0, uSunDir.y);

    // Depth of water under this point (from the carved basin), and the light it lets through.
    float rho = length(vUv - 0.5) * 2.0 * 1.02;
    float depth = max(uMaxDepth * (1.0 - rho * rho) - uFreeboard, 0.0);
    vec3 absorb = vec3(0.45, 0.11, 0.07);               // per metre: red goes first (Beer–Lambert)
    vec3 bed = vec3(0.20, 0.16, 0.11);                  // wet earth and stones
    vec3 deep = vec3(0.010, 0.055, 0.065);              // the colour water scatters back when deep
    vec3 through = exp(-absorb * 2.0 * depth);          // down to the bed and back up
    float ambient = 0.25 + 0.75 * uDay;
    vec3 body = (bed * through + deep * (1.0 - exp(-0.4 * depth))) * ambient * (0.6 + 0.4 * max(uSunDir.y, 0.0));

    vec3 col = mix(body, reflected, fresnel) + sunLight * glint * fresnel * 2.0;
    // Shore: a broken thin foam line where it is very shallow.
    // Two noise scales (patches of a few metres, broken up finely) so the foam never forms an even dashed ring.
    float patches = 0.6 * noise(p * 0.12 + uTime * 0.04) + 0.4 * noise(p * 0.9 - uTime * 0.15);
    float foam = (1.0 - smoothstep(0.05, 0.3, depth)) * smoothstep(0.55, 0.85, patches) * 0.35;
    // Spray under the rotor (streaks running outward) and white water where the heightfield breaks.
    float streaks = noise(p * 0.7 - windDir * uTime * 3.0);
    foam = max(foam, spray * smoothstep(0.35, 0.75, streaks) * 0.8);
    foam = max(foam, smoothstep(0.3, 0.5, steep) * 0.7);
    col = mix(col, vec3(0.78, 0.8, 0.78) * ambient * (0.3 + 0.7 * uDay), foam);
    // Shallow water is clear: it fades into the bank instead of ending at a hard edge.
    float alpha = clamp(1.0 - exp(-1.4 * depth) + fresnel * 0.5 + foam * 0.5, 0.0, 0.97);
    gl_FragColor = vec4(col, alpha);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
    #include <fog_fragment>
  }
`;

function Reservoir({ info, lake, place, replay, playhead, showLabels, tracks }: { info: TerrainInfo; lake: Flat; place?: DipPlace; replay: Replay; playhead: React.MutableRefObject<Playhead>; showLabels: boolean; tracks: Track[] }) {
  const { gl } = useThree();
  const surface = lakeSurfaceY(info, lake);
  const cx = toWorldX(info, lake.x);
  const cz = toWorldZ(info, lake.y);
  // The interactive patch (lib/waterSim.ts) and the helicopter tracks that force it.
  const sim = useMemo(() => new WaterSim(gl), [gl]);
  useEffect(() => () => sim.dispose(), [sim]);
  const helis = useMemo(() => tracks.filter((t) => t.type === "heli").slice(0, MAX_HELIS), [tracks]);
  const scratch = useMemo(() => ({ sample: makeSample(), wash: { active: false, radiusM: 0, headM: 0, windMs: 0 } as Wash }), []);
  // Water outline: a circle whose radius wobbles gently (low-frequency noise, 2 octaves, 256 segments) so the shore
  // is irregular but smooth — no jagged teeth. Rings of vertices inside follow the same wobble.
  const geometry = useMemo(() => {
    const g = new THREE.CircleGeometry(lake.inner * 1.02, 256);
    const p = g.attributes.position as THREE.BufferAttribute;
    for (let i = 1; i < p.count; i++) {
      const a = Math.atan2(p.getY(i), p.getX(i));
      const k = 0.92 + 0.16 * fbm(Math.cos(a) * 1.3 + 5, Math.sin(a) * 1.3 + 5, 2);
      p.setXY(i, p.getX(i) * k, p.getY(i) * k);
    }
    return g;
  }, [lake]);
  const water = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: WATER_VERT,
        fragmentShader: WATER_FRAG,
        uniforms: THREE.UniformsUtils.merge([
          THREE.UniformsLib.fog,
          {
            uTime: { value: 0 },
            uSunDir: { value: new THREE.Vector3() },
            uSunColor: { value: new THREE.Color() },
            uSunIntensity: { value: 1 },
            uHorizon: { value: new THREE.Color() },
            uZenith: { value: new THREE.Color() },
            uDay: { value: 1 },
            uWindDir: { value: new THREE.Vector2(1, 0) },
            uWind: { value: 3 },
            uMaxDepth: { value: lake.depth },
            uFreeboard: { value: LAKE_FREEBOARD_M },
            uLakeCenter: { value: new THREE.Vector2(cx, cz) },
            uWaves: { value: null },
            uWaveSize: { value: WAVES.sizeM },
            uWaveCell: { value: WAVES.sizeM / WAVES.cells },
            uWash: { value: Array.from({ length: MAX_HELIS }, () => new THREE.Vector4()) },
          },
        ]),
        transparent: true,
        fog: true,
      }),
    [lake, cx, cz],
  );
  useEffect(() => () => water.dispose(), [water]);
  useFrame(({ clock }, delta) => {
    const position = playhead.current.position;
    const frame = replay.frames[Math.floor(position)];
    const u = water.uniforms;
    u.uTime.value = clock.elapsedTime;
    u.uSunDir.value.copy(SKY.sunDir);
    u.uSunColor.value.copy(SKY.sunColor);
    u.uSunIntensity.value = SKY.sunIntensity;
    u.uHorizon.value.copy(SKY.horizon);
    u.uZenith.value.copy(SKY.zenith);
    u.uDay.value = SKY.day;
    // Waves run the way the wind blows ("from" + 180°; world X = east, Z = south) and grow with its speed.
    const toward = THREE.MathUtils.degToRad(frame.wind.dir + 180);
    u.uWindDir.value.set(Math.sin(toward), -Math.cos(toward));
    u.uWind.value = frame.wind.speed;
    // Every helicopter near the patch forces the water: its rotor downwash and, when low enough, its bucket.
    const { sample, wash } = scratch;
    const reach = WAVES.sizeM / 2 + ROTOR.diameterM;
    for (let i = 0; i < MAX_HELIS; i++) {
      const t = helis[i];
      wash.active = false;
      let x = 0;
      let z = 0;
      let bucket: number | null = null;
      if (t) {
        sampleTrack(t, position, sample);
        x = toWorldX(info, sample.x) - cx;
        z = toWorldZ(info, sample.y) - cz;
        const landed = sample.agl < 2; // same rule as Units.tsx (the bucket is stowed)
        if (Math.abs(x) < reach && Math.abs(z) < reach && !landed) {
          const above = sample.alt - surface; // helicopter origin above the water, m
          rotorWash(above + ROTOR.hubAboveOriginM, wash);
          bucket = bucketDepth(above);
        }
      }
      sim.setHeli(i, x, z, wash, bucket);
      u.uWash.value[i].set(x, z, wash.radiusM, wash.active ? wash.windMs : 0);
    }
    sim.update(Math.min(delta, 0.1), clock.elapsedTime);
    u.uWaves.value = sim.texture;
  });
  return (
    <group position={[cx, surface, cz]}>
      <mesh geometry={geometry} material={water} rotation={[-Math.PI / 2, 0, 0]} />
      {/* Real tiles name the place (sea, reservoir); without a name the env ASSUMED it (scenario dip_distance_km). */}
      {showLabels &&
        (place ? (
          <PlaceLabel text={place.name} sub={`dip site · ${place.dist_km.toFixed(1)} km · helicopter refill`} y={30} />
        ) : (
          <PlaceLabel text="Dip site (assumed)" sub="no real water nearby · helicopter refill" y={30} />
        ))}
    </group>
  );
}

/** Water points: elevated tanks with a standpipe, instanced (dozens of them). */
function WaterPoints({ info, sites }: { info: TerrainInfo; sites: WaterSite[] }) {
  const tank = useRef<THREE.InstancedMesh>(null);
  const post = useRef<THREE.InstancedMesh>(null);
  const ring = useRef<THREE.InstancedMesh>(null);
  useLayoutEffect(() => {
    const m = new THREE.Matrix4();
    const flat = new THREE.Matrix4().makeRotationX(-Math.PI / 2);
    sites.forEach(({ x, y }, i) => {
      const g = groundY(info, x, y);
      const wx = toWorldX(info, x);
      const wz = toWorldZ(info, y);
      const s = WATER_POINT_SCALE;
      tank.current?.setMatrixAt(i, m.makeScale(s, s, s).setPosition(wx, g + 5.2 * s, wz));
      post.current?.setMatrixAt(i, m.makeScale(s, s, s).setPosition(wx, g + 1.7 * s, wz));
      ring.current?.setMatrixAt(i, m.copy(flat).scale(new THREE.Vector3(s, s, s)).setPosition(wx, g + 0.4, wz));
    });
    for (const mesh of [tank.current, post.current, ring.current]) if (mesh) mesh.instanceMatrix.needsUpdate = true;
  }, [info, sites]);
  if (!sites.length) return null;
  return (
    <group>
      <instancedMesh ref={tank} args={[undefined, undefined, sites.length]} castShadow>
        <cylinderGeometry args={[TANK_R_M, TANK_R_M, 3, 16]} />
        <meshStandardMaterial color="#2f7fd0" roughness={0.45} metalness={0.2} />
      </instancedMesh>
      <instancedMesh ref={post} args={[undefined, undefined, sites.length]}>
        <cylinderGeometry args={[0.35, 0.45, 3.6, 8]} />
        <meshStandardMaterial color="#c9ccd1" metalness={0.5} roughness={0.4} />
      </instancedMesh>
      <instancedMesh ref={ring} args={[undefined, undefined, sites.length]} renderOrder={4}>
        <ringGeometry args={[WATER_POINT_RADIUS_M - 1.5, WATER_POINT_RADIUS_M, 32]} />
        <meshBasicMaterial color="#56b0ff" transparent opacity={0.8} depthWrite={false} />
      </instancedMesh>
    </group>
  );
}

const keyCache = new Map<string, { tower: [string, string]; station: [string, string] }>();
/** Stable [key, kind] pairs for a station's two models (so their registration effect runs once). */
function siteKeys(x: number, y: number) {
  const k = `${x},${y}`;
  if (!keyCache.has(k)) keyCache.set(k, { tower: [`station-tower@${k}`, "tower"], station: [`station@${k}`, "station"] });
  return keyCache.get(k)!;
}
const hydrantKeys: [string, string][] = [];
const hydrantKey = (i: number) => (hydrantKeys[i] ??= [`hydrant-${i}`, "hydrant"]);

/** The water-point tanks' footprints (cylinder radius TANK_R_M, drawn by WaterPoints) for the scene check. */
function TankSites({ info, sites }: { info: TerrainInfo; sites: { x: number; y: number }[] }) {
  useEffect(() => {
    sites.forEach((s, i) => {
      const r = TANK_R_M * WATER_POINT_SCALE; // as drawn (WaterPoints scales the tank)
      // the tank is round: a 16-sided outline (a square would claim its corners)
      const corners = Array.from({ length: 16 }, (_, k) => [s.x + r * Math.cos((k * Math.PI) / 8), s.y + r * Math.sin((k * Math.PI) / 8)] as [number, number]);
      SCENE_SITES.set(`tank-${i}`, { kind: "tank", corners });
    });
    return () => sites.forEach((_, i) => SCENE_SITES.delete(`tank-${i}`));
  }, [info, sites]);
  return null;
}

export default function Logistics({ map, info, replay, playhead, showLabels, tracks }: Props) {
  const [models, setModels] = useState<SiteModels | null>(null);
  useEffect(() => {
    let alive = true;
    loadSiteModels()
      .then((m) => alive && setModels(m))
      .catch((e) => console.warn("Site models not loaded; the simple shapes are drawn.", e));
    return () => {
      alive = false;
    };
  }, []);
  const stations = replay.header.places?.stations ?? []; // recorded (format v2); older files have none
  const { staging, places } = map.meta;
  const layout = useMemo(() => helibaseLayout(map, replay), [map, replay]);
  const unitAssets = useUnitAssets();
  // The named place at a lake's position (the map's dip_sites are rounded to 0.1 m, places are not).
  const placeAt = (lake: Flat) => places?.dip_sites?.find((p) => Math.hypot(p.x - lake.x, p.y - lake.y) < 1);
  return (
    <group>
      {info.lakes.map((lake, i) => (
        <Reservoir key={i} info={info} lake={lake} place={placeAt(lake)} replay={replay} playhead={playhead} showLabels={showLabels} tracks={tracks} />
      ))}
      {layout && <Helibase info={info} layout={layout} name={places?.helibase?.name} showLabels={showLabels} models={models} base={unitAssets?.base ?? null} replay={replay} playhead={playhead} />}
      {staging && <Staging info={info} x={staging[0]} y={staging[1]} showLabels={showLabels} />}
      <WaterPoints info={info} sites={drawnWaterSites(map)} />
      <TankSites info={info} sites={drawnWaterSites(map)} />
      {/* A hydrant at every water point, between the tank and the road where the engine stands (V2c). */}
      {models &&
        drawnWaterSites(map).map((site, i) => {
          // Towards the road where the engine stands; no road beside it: east of the tank (was: on the tank's centre).
          // Its distance from the tank comes from the hydrant model's own size (V2 2026-11-15 spacing check).
          const d = Math.hypot(site.parkX - site.x, site.parkY - site.y);
          const [ux, uy] = d > 0.5 ? [(site.parkX - site.x) / d, (site.parkY - site.y) / d] : [1, 0];
          models.hydrant.computeBoundingBox();
          const hb = models.hydrant.boundingBox!;
          // the model's origin need not be its centre: its farthest footprint corner from the origin
          const reach = Math.max(...[hb.min.x, hb.max.x].flatMap((x) => [hb.min.z, hb.max.z].map((z) => Math.hypot(x, z))));
          const off = TANK_R_M * WATER_POINT_SCALE + reach + 0.5;
          const hx = site.x + ux * off;
          const hy = site.y + uy * off;
          return <SiteModel key={`h${i}`} geometry={models.hydrant} position={[toWorldX(info, hx), groundY(info, hx, hy) - 0.05, toWorldZ(info, hy)]} metal={0.3} site={hydrantKey(i)} />;
        })}
      {showLabels &&
        drawnWaterSites(map).map((site, i) => (
          <group key={i} position={[toWorldX(info, site.x), groundY(info, site.x, site.y), toWorldZ(info, site.y)]}>
            <PlaceLabel text="Water point" sub="engines refill" y={14} />
          </group>
        ))}
      {stations.map((st, i) => (
        <Station key={i} map={map} info={info} x={st.x} y={st.y} showLabels={showLabels} models={models} />
      ))}
    </group>
  );
}
