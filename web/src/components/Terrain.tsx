// Terrain: the DEM as a smooth 3D surface, with a detailed procedural ground texture and the fire
// states painted on top.
//
// Three layers, each with one job:
// 1. Geometry — SUB vertices per 30 m cell, heights from `groundY` (smooth interpolation + micro-relief).
// 2. Ground texture (DETAIL² texels, built once per map) — land-cover colour with irregular borders,
//    fractal mottling, bare rock on steep slopes and darker undergrowth in forests. Never changes.
// 3. Continuous fire (VIEWER_BRIEF V5): a 128² half-float "fire time" texture, built once per episode from the
//    1-minute frames — R = minute the cell ignited, G = minute it stopped burning, B = 1 if it ever burns,
//    A = its flaming minutes. Sampled BILINEARLY, so between cell centres the times blend; the shader compares
//    them with the current, continuous sim time (uNow), plus a little noise, so the front is a smooth ragged line
//    that moves between cells instead of popping square by square. Three looks: flaming (bright glow, a yellow
//    rim at the very front), smouldering (dark, scattered embers) and burned (char fading to grey ash).
//    Cells that never burn get a time just after their burned neighbours, so the burn stops at the cell edge.
// 4. State texture (128², one texel per cell) — only WET and FIREBREAK now, mixed over the ground keeping its grain.
// Only the small state texture is re-uploaded when the replay changes (replay.version); uNow moves every frame.
//
// Also here: earth "skirt" walls around the tile, and an invisible low-poly copy of the terrain that
// receives the mouse (hover readout, double-click to fly) — ray-casting the full mesh would be too slow.

import { type ThreeEvent, useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { CELL_STATES } from "../contract";
import type { CameraBus } from "../lib/camera";
import { LANDCOVER_NAMES, LANDCOVER_RGB, STATE_RGB } from "../lib/colors";
import type { MapFile } from "../lib/data";
import { fbm, hash2 } from "../lib/noise";
import type { Replay } from "../lib/replay";
import { NEVER } from "../lib/fireTiming";
import { elevationAt, groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

const SUB = 3; // mesh vertices per cell (visual smoothness)
const DETAIL = 1024; // ground texture size (8 texels per cell)
const PICK_RES = 64; // vertices per side of the invisible mouse-picking mesh
const SKIRT_DEPTH = 120; // metres the earth walls reach below the lowest point
const ROCK_RGB = [138, 128, 116];
const SOIL = "#4a3b2c";

/** How strongly each state covers the ground texture (0 = invisible, 255 = opaque). */
const STATE_ALPHA: Record<string, number> = { WET: 150, FIREBREAK: 235 }; // BURNING/BURNED: the fire-time shader

interface Props {
  map: MapFile;
  info: TerrainInfo;
  replay: Replay;
  bus: CameraBus;
  hover: React.RefObject<HTMLDivElement>;
  playhead: React.MutableRefObject<Playhead>;
}

/** The fire-time texture of layer 3 (see header). Half floats: exact for whole minutes up to 2048, enough here. */
function fireTimeTexture(replay: Replay, n: number): THREE.DataTexture {
  const data = new Uint16Array(n * n * 4);
  const h = THREE.DataUtils.toHalfFloat;
  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      const i = r * n + c;
      let ignite = replay.igniteT[i];
      let leave = replay.leaveT[i];
      const burns = ignite >= 0;
      if (!burns) {
        // Never burns: one minute after its latest-burning neighbour, so the interpolated front stops at the edge.
        let latest = -1;
        for (let dr = -1; dr <= 1; dr++) {
          for (let dc = -1; dc <= 1; dc++) {
            const rr = r + dr;
            const cc = c + dc;
            if (rr < 0 || cc < 0 || rr >= n || cc >= n) continue;
            latest = Math.max(latest, replay.igniteT[rr * n + cc]);
          }
        }
        ignite = latest >= 0 ? latest + 1 : NEVER;
        leave = NEVER;
      }
      data[4 * i] = h(ignite);
      data[4 * i + 1] = h(Math.min(leave, NEVER));
      data[4 * i + 2] = h(burns ? 1 : 0);
      data[4 * i + 3] = h(replay.flameMin[i]);
    }
  }
  const tex = new THREE.DataTexture(data, n, n, THREE.RGBAFormat, THREE.HalfFloatType);
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearFilter;
  tex.needsUpdate = true;
  return tex;
}

/** Grid mesh covering the whole map, `res` vertices per side, heights from groundY. */
function heightGrid(info: TerrainInfo, res: number): THREE.BufferGeometry {
  const size = info.n * info.cell;
  const positions = new Float32Array(res * res * 3);
  const uvs = new Float32Array(res * res * 2);
  for (let r = 0; r < res; r++) {
    for (let c = 0; c < res; c++) {
      const i = r * res + c;
      const x = (c / (res - 1)) * size;
      const y = (r / (res - 1)) * size;
      positions[3 * i] = toWorldX(info, x);
      positions[3 * i + 1] = groundY(info, x, y);
      positions[3 * i + 2] = toWorldZ(info, y);
      uvs[2 * i] = x / size;
      uvs[2 * i + 1] = y / size; // texture row = map row (DataTextures are not flipped)
    }
  }
  const index = new Uint32Array((res - 1) * (res - 1) * 6);
  let k = 0;
  for (let r = 0; r < res - 1; r++) {
    for (let c = 0; c < res - 1; c++) {
      const a = r * res + c;
      index.set([a, a + res, a + 1, a + 1, a + res, a + res + 1], k);
      k += 6;
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  g.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
  g.setIndex(new THREE.BufferAttribute(index, 1));
  g.computeVertexNormals();
  return g;
}

/** Vertical earth walls along the four map edges, from the terrain surface down to the base. */
function skirt(info: TerrainInfo, res: number): THREE.BufferGeometry {
  const size = info.n * info.cell;
  const bottom = -SKIRT_DEPTH;
  const positions: number[] = [];
  const index: number[] = [];
  // Each edge: walk along it, emit a top vertex (on the ground) and a bottom vertex per step.
  const edges: [number, number, number, number][] = [
    [0, 0, 1, 0], // north edge, west → east
    [size, 0, 0, 1], // east edge, north → south
    [size, size, -1, 0], // south edge, east → west
    [0, size, 0, -1], // west edge, south → north
  ];
  for (const [x0, y0, dx, dy] of edges) {
    const start = positions.length / 3;
    for (let s = 0; s < res; s++) {
      const x = x0 + (dx * s * size) / (res - 1);
      const y = y0 + (dy * s * size) / (res - 1);
      positions.push(toWorldX(info, x), groundY(info, x, y), toWorldZ(info, y));
      positions.push(toWorldX(info, x), bottom, toWorldZ(info, y));
    }
    for (let s = 0; s < res - 1; s++) {
      const a = start + 2 * s;
      index.push(a, a + 2, a + 1, a + 1, a + 2, a + 3);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  g.setIndex(index);
  g.computeVertexNormals();
  return g;
}

/** Slope (rise/run) per cell from the DEM, by central differences. Used to show bare rock on cliffs. */
function cellSlopes(info: TerrainInfo): Float32Array {
  const { n, cell, heights } = info;
  const out = new Float32Array(n * n);
  const h = (r: number, c: number) => heights[Math.min(Math.max(r, 0), n - 1) * n + Math.min(Math.max(c, 0), n - 1)];
  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      const gx = (h(r, c + 1) - h(r, c - 1)) / (2 * cell);
      const gy = (h(r + 1, c) - h(r - 1, c)) / (2 * cell);
      out[r * n + c] = Math.hypot(gx, gy);
    }
  }
  return out;
}

/** The static ground texture (see header, layer 2). Built once per map, ~0.2 s. */
function groundTexture(map: MapFile, info: TerrainInfo): THREE.DataTexture {
  const { n, cell } = info;
  const size = n * cell;
  const slopes = cellSlopes(info);
  const data = new Uint8Array(DETAIL * DETAIL * 4);
  for (let ty = 0; ty < DETAIL; ty++) {
    for (let tx = 0; tx < DETAIL; tx++) {
      const x = ((tx + 0.5) / DETAIL) * size;
      const y = ((ty + 0.5) / DETAIL) * size;
      // Shift the lookup by noise so land-cover borders are irregular instead of 30 m squares.
      const jx = x + (fbm(x / 45, y / 45, 2) - 0.5) * 40;
      const jy = y + (fbm(x / 45 + 50, y / 45 + 50, 2) - 0.5) * 40;
      const c = Math.min(n - 1, Math.max(0, Math.floor(jx / cell)));
      const r = Math.min(n - 1, Math.max(0, Math.floor(jy / cell)));
      const cellIdx = r * n + c;
      const lc = map.layers.landcover[cellIdx];
      const base = LANDCOVER_RGB[lc] ?? [150, 140, 120];
      // Large patches (±18 %) + fine grain (±8 %) of brightness.
      const patches = 0.82 + 0.36 * fbm(x / 90, y / 90, 3);
      const grain = 0.92 + 0.16 * hash2(tx, ty);
      let shade = patches * grain;
      if (lc === 10) shade *= 0.78 + 0.2 * fbm(x / 8, y / 8, 2); // dappled forest floor
      // Steep slopes show bare limestone (Mount Lebanon is mostly karst).
      const rock = Math.min(1, Math.max(0, (slopes[cellIdx] - 0.45) / 0.5)) * (0.6 + 0.4 * fbm(x / 20, y / 20, 2));
      const i = 4 * (ty * DETAIL + tx);
      for (let k = 0; k < 3; k++) {
        const v = base[k] * shade * (1 - rock) + ROCK_RGB[k] * grain * rock;
        data[i + k] = Math.min(255, v);
      }
      data[i + 3] = 255;
    }
  }
  const tex = new THREE.DataTexture(data, DETAIL, DETAIL, THREE.RGBAFormat);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.anisotropy = 8;
  tex.needsUpdate = true;
  return tex;
}

function cellTexture(n: number): THREE.DataTexture {
  const tex = new THREE.DataTexture(new Uint8Array(n * n * 4), n, n, THREE.RGBAFormat);
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearFilter;
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export default function Terrain({ map, info, replay, bus, hover, playhead }: Props) {
  const { n } = info;
  const lastVersion = useRef(-1);
  const material = useRef<THREE.MeshStandardMaterial>(null);

  const geometry = useMemo(() => heightGrid(info, n * SUB + 1), [info, n]);
  const pickGeometry = useMemo(() => heightGrid(info, PICK_RES), [info]);
  const skirtGeometry = useMemo(() => skirt(info, n * SUB + 1), [info, n]);
  const ground = useMemo(() => groundTexture(map, info), [map, info]);
  const stateTex = useMemo(() => cellTexture(n), [n]);
  const fireTex = useMemo(() => fireTimeTexture(replay, n), [replay, n]);
  const uniforms = useMemo(() => ({ uNow: { value: 0 }, uFlicker: { value: 1 } }), []);

  /** Inject the state overlay into the standard material (see header, layer 3). */
  const onBeforeCompile = useMemo(
    () => (shader: THREE.WebGLProgramParametersWithUniforms) => {
      shader.uniforms.stateMap = { value: stateTex };
      shader.uniforms.fireTime = { value: fireTex };
      shader.uniforms.uNow = uniforms.uNow;
      shader.uniforms.uFlicker = uniforms.uFlicker;
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <common>", `#include <common>
          uniform sampler2D stateMap;
          uniform sampler2D fireTime;
          uniform float uNow;     // sim minutes since ignition, continuous
          uniform float uFlicker; // ~0.7–1.3, changes every frame
          float fHash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
          float fNoise(vec2 p) {
            vec2 i = floor(p), f = fract(p);
            f = f * f * (3.0 - 2.0 * f);
            return mix(mix(fHash(i), fHash(i + vec2(1.0, 0.0)), f.x), mix(fHash(i + vec2(0.0, 1.0)), fHash(i + vec2(1.0, 1.0)), f.x), f.y);
          }
          vec3 fireGlow = vec3(0.0);`)
        .replace("#include <map_fragment>", `#include <map_fragment>
          // Keep the ground's grain under any overlay, so ash and wet soil still look textured.
          float grain = clamp(sqrt(dot(diffuseColor.rgb, vec3(0.333)) / 0.15), 0.6, 1.4);
          // ---- continuous fire (layer 3)
          vec4 ft = texture2D(fireTime, vMapUv);           // bilinear: ignite, leave, burns, flaming minutes
          float wobble = (fNoise(vMapUv * 640.0) - 0.5) * 1.6 + (fNoise(vMapUv * 160.0) - 0.5) * 1.2; // minutes
          float since = uNow - ft.r + wobble;               // minutes since the front passed this point
          float reached = smoothstep(-0.15, 0.15, since) * smoothstep(0.35, 0.6, ft.b);
          if (reached > 0.0) {
            float flaming = 1.0 - smoothstep(ft.a - 1.0, ft.a + 1.0, since);              // inside the flaming time
            // ±3 min of noise on the burn-out time hides the cell grid between smouldering and burned-out ground.
            float burning = 1.0 - smoothstep(ft.g - 1.5, ft.g + 1.5, uNow + wobble * 2.0); // not out yet
            // Ash: one slow fade (2 h) and large soft patches, so neighbouring cells that went out a few minutes
            // apart don't show as squares of different grey.
            float ashAge = clamp((uNow - ft.r) / 120.0, 0.0, 1.0);
            vec3 charCol = vec3(0.045, 0.04, 0.036);
            vec3 ashCol = mix(charCol, vec3(0.22, 0.21, 0.2), ashAge * (0.35 + 0.65 * fNoise(vMapUv * 90.0)));
            vec3 burnCol = mix(ashCol, vec3(0.09, 0.04, 0.02), burning);
            diffuseColor.rgb = mix(diffuseColor.rgb, burnCol * grain, reached * 0.95);
            float patchy = fNoise(vMapUv * 900.0 + uNow * 0.05);
            float fine = fNoise(vMapUv * 2200.0 + uNow * 0.11);
            float rim = 1.0 - smoothstep(0.0, 0.8, since);                                  // the advancing front line
            vec3 flame = vec3(1.0, 0.3, 0.04) * (0.5 + 0.7 * patchy) * flaming;
            vec3 front = vec3(1.0, 0.72, 0.28) * 1.3 * rim * (0.4 + 0.9 * patchy);
            // Embers: sparse small glowing specks on smouldering ground, not orange blotches.
            vec3 embers = vec3(0.85, 0.2, 0.03) * smoothstep(0.8, 0.95, fine) * (1.0 - flaming) * burning * 0.8;
            fireGlow = (flame * 0.75 + front + embers) * reached * uFlicker;
          }
          // ---- water and firebreaks (layer 4)
          vec4 fireState = texture2D(stateMap, vMapUv);
          diffuseColor.rgb = mix(diffuseColor.rgb, fireState.rgb * grain, fireState.a);`)
        .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
          totalEmissiveRadiance += fireGlow;`);
    },
    [stateTex, fireTex, uniforms],
  );

  const paint = () => {
    const color = stateTex.image.data as Uint8Array;
    for (let i = 0; i < n * n; i++) {
      const name = CELL_STATES[replay.state[i]];
      const rgb = STATE_RGB[name];
      color[4 * i] = rgb ? rgb[0] : 0;
      color[4 * i + 1] = rgb ? rgb[1] : 0;
      color[4 * i + 2] = rgb ? rgb[2] : 0;
      color[4 * i + 3] = rgb ? (STATE_ALPHA[name] ?? 0) : 0;
    }
    stateTex.needsUpdate = true;
  };

  useFrame(({ clock }) => {
    if (replay.version !== lastVersion.current) {
      paint();
      lastVersion.current = replay.version;
    }
    const t = clock.elapsedTime;
    uniforms.uNow.value = replay.timeAt(playhead.current.position);
    uniforms.uFlicker.value = 1 + 0.2 * Math.sin(t * 11) + 0.12 * Math.sin(t * 23.7);
  });

  /** Hover readout: what is under the mouse cursor (written straight into the DOM, no React render). */
  const onMove = (e: ThreeEvent<PointerEvent>) => {
    if (!hover.current) return;
    const x = e.point.x + info.half;
    const y = e.point.z + info.half;
    const c = Math.floor(x / info.cell);
    const r = Math.floor(y / info.cell);
    if (r < 0 || c < 0 || r >= n || c >= n) return;
    const i = r * n + c;
    const lc = LANDCOVER_NAMES[map.layers.landcover[i]] ?? "?";
    hover.current.textContent =
      `cell (${r}, ${c}) · ${Math.round(elevationAt(info, x, y))} m · ${lc} · ` +
      `${replay.smouldering(i) ? "smouldering" : CELL_STATES[replay.state[i]].toLowerCase()} · value ${map.layers.value[i]}`;
  };

  /** Double-click: fly the camera to the clicked point and zoom in. */
  const onDoubleClick = (e: ThreeEvent<MouseEvent>) => {
    e.stopPropagation();
    const distance = e.camera.position.distanceTo(e.point);
    bus.follow = null;
    bus.goal = { target: e.point.clone(), distance: Math.max(120, distance * 0.4) };
  };

  return (
    <group>
      <mesh geometry={geometry} receiveShadow>
        <meshStandardMaterial
          ref={material}
          map={ground}
          emissive="#000000"
          roughness={0.97}
          metalness={0}
          onBeforeCompile={onBeforeCompile}
          customProgramCacheKey={() => "terrain-with-fire-time"}
        />
      </mesh>
      <mesh geometry={skirtGeometry}>
        <meshStandardMaterial color={SOIL} roughness={1} side={THREE.DoubleSide} />
      </mesh>
      <mesh
        geometry={pickGeometry}
        onPointerMove={onMove}
        onPointerOut={() => hover.current && (hover.current.textContent = "")}
        onDoubleClick={onDoubleClick}
      >
        <meshBasicMaterial visible={false} />
      </mesh>
    </group>
  );
}
