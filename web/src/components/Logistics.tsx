// Where the units come from and where they get their water (PROJECT.md §5.4), drawn in the world:
//
// - Reservoir (dip site): the water the helicopters fill their Bambi buckets from, for each dip site outside the
//   window. On real tiles these are real places (D101: the nearest sea point, Lake Qaraoun, Chabrouh, ...), labelled
//   with their name from the map's `places`; the round lake is a stand-in for the shore (the world outside the window
//   is procedural). Synthetic maps ASSUME one (scenario dip_distance_km), labelled "Dip site (assumed)". It sits in a
//   basin carved by lib/terrain.ts, with a smooth shore and a small water shader (WATER_FRAG); rings ripple on the
//   water while a helicopter is filling there.
// - Helibase: concrete apron, two helipads, hangar, fuel tanks and a windsock. Helicopters take off
//   from here, refuel here, and stay on the pads at night. On real tiles it is the nearest air base (named).
// - Staging area / incident command post (ICP): where engines and drones wait and drones swap batteries.
// - Water points: where engines refill their tank — hydrants/tanks at the village edges and lake
//   shores (the sim parks them on cells a truck can actually reach). Drawn at the roadside of that cell,
//   clear of roads, trees and houses (lib/waterPoints.ts, D95).
//
// Positions come from the map file's meta (written by the env for this episode). Real sizes; the
// labels say what each place is.

import { Html } from "@react-three/drei";
import { useFrame } from "@react-three/fiber";
import { useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { MapFile } from "../lib/data";
import { WATER_POINT_RADIUS_M, waterSites, type WaterSite } from "../lib/waterPoints";
import { fbm } from "../lib/noise";
import type { Replay } from "../lib/replay";
import { SKY } from "../lib/sky";
import { type Flat, groundY, LAKE_FREEBOARD_M, lakeSurfaceY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

const WATER_POINT_SCALE = 1; // true size (REALISM_BRIEF Part C; was 2.2): a 3.6 m tank; the blue ring marks it from afar

/** A real off-map dip site of the map file (D101). */
type DipPlace = NonNullable<NonNullable<MapFile["meta"]["places"]>["dip_sites"]>[number];

interface Props {
  map: MapFile;
  info: TerrainInfo;
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  showLabels: boolean;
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

/** A helipad marking: white "H" in a circle on dark asphalt (drawn once to a canvas). */
function helipadTexture(): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = c.height = 256;
  const g = c.getContext("2d")!;
  g.fillStyle = "#3a3d40";
  g.fillRect(0, 0, 256, 256);
  g.strokeStyle = "#f2f2f2";
  g.lineWidth = 12;
  g.beginPath();
  g.arc(128, 128, 104, 0, Math.PI * 2);
  g.stroke();
  g.fillStyle = "#f2f2f2";
  g.font = "bold 150px sans-serif";
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.fillText("H", 128, 136);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  return tex;
}

function Helibase({ info, x, y, name, showLabels }: { info: TerrainInfo; x: number; y: number; name?: string; showLabels: boolean }) {
  const pad = useMemo(helipadTexture, []);
  const sock = useRef<THREE.Group>(null);
  useFrame(({ clock }) => {
    if (sock.current) sock.current.rotation.z = -1.2 + 0.08 * Math.sin(clock.elapsedTime * 3); // flapping
  });
  const g = groundY(info, x, y);
  return (
    <group position={[toWorldX(info, x), g, toWorldZ(info, y)]}>
      <mesh position={[0, -0.6, 0]} receiveShadow>
        <boxGeometry args={[220, 2, 140]} />
        <meshStandardMaterial color="#8f8e88" roughness={0.95} />
      </mesh>
      {[-45, 45].map((dx) => (
        <mesh key={dx} position={[dx, 0.45, 15]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
          <circleGeometry args={[16, 48]} />
          <meshStandardMaterial map={pad} roughness={0.9} />
        </mesh>
      ))}
      {/* hangar: walls + half-cylinder roof */}
      <group position={[-60, 0, -45]}>
        {/* real size: ~40 × 26 m, 6 m walls + a low arched roof ≈ 10.5 m tall (was 23 m) */}
        <mesh position={[0, 3, 0]} castShadow receiveShadow>
          <boxGeometry args={[40, 6, 26]} />
          <meshStandardMaterial color="#c9c4b8" roughness={0.8} />
        </mesh>
        <mesh position={[0, 6, 0]} rotation={[0, 0, Math.PI / 2]} scale={[0.35, 1, 1]} castShadow>
          <cylinderGeometry args={[13, 13, 40, 24, 1, false, 0, Math.PI]} />
          <meshStandardMaterial color="#6f7b84" roughness={0.5} metalness={0.4} side={THREE.DoubleSide} />
        </mesh>
        <mesh position={[0, 2.7, 13.05]}>
          <boxGeometry args={[30, 5.4, 0.2]} />
          <meshStandardMaterial color="#2d3136" />
        </mesh>
      </group>
      {/* fuel tanks */}
      {[0, 9].map((dx) => (
        <group key={dx} position={[60 + dx, 0, -45]}>
          <mesh position={[0, 2.5, 0]} castShadow>
            <cylinderGeometry args={[3.5, 3.5, 5, 20]} />
            <meshStandardMaterial color="#e9e9e4" roughness={0.5} />
          </mesh>
          <mesh position={[0, 3.6, 0]}>
            <cylinderGeometry args={[3.52, 3.52, 0.6, 20]} />
            <meshStandardMaterial color="#c0161f" />
          </mesh>
        </group>
      ))}
      {/* windsock */}
      <group position={[95, 0, 55]}>
        <mesh position={[0, 4, 0]}>
          <cylinderGeometry args={[0.12, 0.15, 8, 6]} />
          <meshStandardMaterial color="#d8d8d8" metalness={0.5} />
        </mesh>
        <group ref={sock} position={[0, 7.8, 0]}>
          <mesh position={[0, 1.6, 0]}>
            <coneGeometry args={[0.6, 3.2, 10, 1, true]} />
            <meshStandardMaterial color="#ff7a1a" side={THREE.DoubleSide} />
          </mesh>
        </group>
      </group>
      {showLabels && <PlaceLabel text={name ?? "Helibase"} sub={name ? "helibase · refuel · night parking" : "refuel · night parking"} y={40} />}
    </group>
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

// ---------- water shader (D96). Physically motivated, all in one pass:
// - Waves: six directional deep-water waves around the wind direction (wavelength 0.8–9 m, dispersion ω = √(g k),
//   slope ∝ wind speed) plus fine noise ripples; only their SLOPES are used, to tilt the normal (the mesh is flat).
// - Reflection: the current sky (lib/sky.ts) along the reflected ray, weighted by Schlick's Fresnel term
//   (F0 = 0.02 for water: ~2 % looking straight down, a mirror at grazing angles), plus the sun's glint.
// - Body: light absorbed with depth (Beer–Lambert, red first): the shallow shore shows its brown bed and fades
//   into the bank (transparent), deep water turns dark teal. Depth comes from the basin lib/terrain.ts carves:
//   depth = LAKE_DEPTH (1 − ρ²) − freeboard, ρ = distance / radius.
// - A thin broken foam line where the water is shallower than 0.3 m.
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
    float dist = length(cameraPosition - vWorld);
    // Waves fade with distance (they would only alias), and grow with the wind (calm ≈ glassy).
    float sea = clamp(uWind / 8.0, 0.12, 1.2) * (1.0 - smoothstep(600.0, 3000.0, dist));
    vec2 slope = vec2(0.0);
    for (int i = 0; i < 6; i++) {
      float fi = float(i);
      float ang = (fi - 2.5) * 0.28 + 0.15 * sin(fi * 7.3);
      vec2 d = vec2(uWindDir.x * cos(ang) - uWindDir.y * sin(ang), uWindDir.x * sin(ang) + uWindDir.y * cos(ang));
      float lambda = 9.0 / pow(1.55, fi);          // 9 m … 1 m
      float k = 6.2831853 / lambda;
      float omega = sqrt(9.81 * k);                // deep-water dispersion
      float steep = 0.09 * sea / (1.0 + 0.25 * fi); // slope amplitude (k·a)
      slope += d * steep * cos(k * dot(d, p) - omega * uTime + fi * 1.7);
    }
    // Fine capillary ripples (noise gradient), drifting downwind.
    vec2 q = p * 1.3 - uWindDir * uTime * 0.6;
    float e = 0.1;
    float n0 = noise(q);
    slope += 0.05 * sea * vec2(noise(q + vec2(e, 0.0)) - n0, noise(q + vec2(0.0, e)) - n0) / e;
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
    float foam = (1.0 - smoothstep(0.05, 0.3, depth)) * smoothstep(0.55, 0.85, patches);
    col = mix(col, vec3(0.78, 0.8, 0.78) * ambient * (0.3 + 0.7 * uDay), foam * 0.35);
    // Shallow water is clear: it fades into the bank instead of ending at a hard edge.
    float alpha = clamp(1.0 - exp(-1.4 * depth) + fresnel * 0.5 + foam * 0.5, 0.0, 0.97);
    gl_FragColor = vec4(col, alpha);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
    #include <fog_fragment>
  }
`;

function Reservoir({ info, lake, place, replay, playhead, showLabels }: { info: TerrainInfo; lake: Flat; place?: DipPlace; replay: Replay; playhead: React.MutableRefObject<Playhead>; showLabels: boolean }) {
  const ripples = useRef<(THREE.Mesh | null)[]>([]);
  const surface = lakeSurfaceY(info, lake);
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
          },
        ]),
        transparent: true,
        fog: true,
      }),
    [lake],
  );
  useFrame(({ clock }) => {
    const frame = replay.frames[Math.floor(playhead.current.position)];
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
    // Is a helicopter filling its bucket here right now?
    const filling = frame.units.find((u) => u.type === "heli" && u.status === "refilling" && Math.hypot(u.x - lake.x, u.y - lake.y) < 200);
    ripples.current.forEach((m, i) => {
      if (!m) return;
      m.visible = !!filling;
      if (!filling) return;
      const k = (clock.elapsedTime * 0.6 + i / 3) % 1;
      m.position.set(toWorldX(info, filling.x) - toWorldX(info, lake.x), 0.3, toWorldZ(info, filling.y) - toWorldZ(info, lake.y));
      m.scale.setScalar(4 + 26 * k);
      (m.material as THREE.MeshBasicMaterial).opacity = 0.5 * (1 - k);
    });
  });
  return (
    <group position={[toWorldX(info, lake.x), surface, toWorldZ(info, lake.y)]}>
      <mesh geometry={geometry} material={water} rotation={[-Math.PI / 2, 0, 0]} />
      {[0, 1, 2].map((i) => (
        <mesh key={i} ref={(m) => (ripples.current[i] = m)} rotation={[-Math.PI / 2, 0, 0]} visible={false}>
          <ringGeometry args={[0.9, 1, 40]} />
          <meshBasicMaterial color="#d8ecff" transparent depthWrite={false} />
        </mesh>
      ))}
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
        <cylinderGeometry args={[1.8, 1.8, 3, 16]} />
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

export default function Logistics({ map, info, replay, playhead, showLabels }: Props) {
  const { heli_base, staging, places } = map.meta;
  // The named place at a lake's position (the map's dip_sites are rounded to 0.1 m, places are not).
  const placeAt = (lake: Flat) => places?.dip_sites?.find((p) => Math.hypot(p.x - lake.x, p.y - lake.y) < 1);
  return (
    <group>
      {info.lakes.map((lake, i) => (
        <Reservoir key={i} info={info} lake={lake} place={placeAt(lake)} replay={replay} playhead={playhead} showLabels={showLabels} />
      ))}
      {heli_base && <Helibase info={info} x={heli_base[0]} y={heli_base[1]} name={places?.helibase?.name} showLabels={showLabels} />}
      {staging && <Staging info={info} x={staging[0]} y={staging[1]} showLabels={showLabels} />}
      <WaterPoints info={info} sites={waterSites(map)} />
    </group>
  );
}
