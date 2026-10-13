// Terrain: the DEM as a smooth 3D surface, with a detailed procedural ground texture and the fire
// states painted on top.
//
// Three layers, each with one job:
// 1. Geometry — SUB vertices per 30 m cell, heights from `groundY` (smooth interpolation + micro-relief).
// 2. Ground texture (DETAIL² texels, built once per map) — land-cover colour with irregular borders,
//    fractal mottling, bare rock on steep slopes and darker undergrowth in forests. Never changes.
// 3. State texture (128², one texel per cell) — BURNED / WET / FIREBREAK / BURNING colours with an
//    alpha that says how strongly to cover the ground. A few lines of GLSL added to the standard
//    material (onBeforeCompile) mix it over layer 2, keeping the ground's grain so burned slopes look
//    like ash, not flat paint. BURNING cells also go into the emissive map, so they glow and flicker.
// Only the small state texture is re-uploaded when the replay changes (replay.version).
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
import { elevationAt, groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";

const SUB = 3; // mesh vertices per cell (visual smoothness)
const DETAIL = 1024; // ground texture size (8 texels per cell)
const PICK_RES = 64; // vertices per side of the invisible mouse-picking mesh
const SKIRT_DEPTH = 120; // metres the earth walls reach below the lowest point
const ROCK_RGB = [138, 128, 116];
const SOIL = "#4a3b2c";

/** How strongly each state covers the ground texture (0 = invisible, 255 = opaque). */
const STATE_ALPHA: Record<string, number> = { BURNING: 230, BURNED: 245, WET: 150, FIREBREAK: 235 };

interface Props {
  map: MapFile;
  info: TerrainInfo;
  replay: Replay;
  bus: CameraBus;
  hover: React.RefObject<HTMLDivElement>;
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

export default function Terrain({ map, info, replay, bus, hover }: Props) {
  const { n } = info;
  const lastVersion = useRef(-1);
  const material = useRef<THREE.MeshStandardMaterial>(null);

  const geometry = useMemo(() => heightGrid(info, n * SUB + 1), [info, n]);
  const pickGeometry = useMemo(() => heightGrid(info, PICK_RES), [info]);
  const skirtGeometry = useMemo(() => skirt(info, n * SUB + 1), [info, n]);
  const ground = useMemo(() => groundTexture(map, info), [map, info]);
  const [stateTex, glowTex] = useMemo(() => [cellTexture(n), cellTexture(n)], [n]);

  /** Inject the state overlay into the standard material (see header, layer 3). */
  const onBeforeCompile = useMemo(
    () => (shader: THREE.WebGLProgramParametersWithUniforms) => {
      shader.uniforms.stateMap = { value: stateTex };
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <common>", "#include <common>\nuniform sampler2D stateMap;")
        .replace(
          "#include <map_fragment>",
          `#include <map_fragment>
          vec4 fireState = texture2D(stateMap, vMapUv);
          // Keep the ground's grain under the state colour, so ash and wet soil still look textured.
          float grain = clamp(sqrt(dot(diffuseColor.rgb, vec3(0.333)) / 0.15), 0.6, 1.4);
          diffuseColor.rgb = mix(diffuseColor.rgb, fireState.rgb * grain, fireState.a);`,
        )
        .replace(
          "#include <emissivemap_fragment>",
          `#include <emissivemap_fragment>
          // Embers glow unevenly: a random brightness per ~7 m patch.
          float ember = fract(sin(dot(floor(vMapUv * 512.0), vec2(12.9898, 78.233))) * 43758.5453);
          totalEmissiveRadiance *= 0.4 + 1.2 * ember;`,
        );
    },
    [stateTex],
  );

  const paint = () => {
    const color = stateTex.image.data as Uint8Array;
    const glow = glowTex.image.data as Uint8Array;
    for (let i = 0; i < n * n; i++) {
      const name = CELL_STATES[replay.state[i]];
      const rgb = STATE_RGB[name];
      color[4 * i] = rgb ? rgb[0] : 0;
      color[4 * i + 1] = rgb ? rgb[1] : 0;
      color[4 * i + 2] = rgb ? rgb[2] : 0;
      color[4 * i + 3] = rgb ? (STATE_ALPHA[name] ?? 255) : 0;
      const burning = name === "BURNING";
      glow[4 * i] = burning ? 255 : 0;
      glow[4 * i + 1] = burning ? 90 : 0;
      glow[4 * i + 2] = burning ? 15 : 0;
      glow[4 * i + 3] = 255;
    }
    stateTex.needsUpdate = true;
    glowTex.needsUpdate = true;
  };

  useFrame(({ clock }) => {
    if (replay.version !== lastVersion.current) {
      paint();
      lastVersion.current = replay.version;
    }
    if (material.current) {
      const t = clock.elapsedTime;
      material.current.emissiveIntensity = 1.4 + 0.45 * Math.sin(t * 11) + 0.3 * Math.sin(t * 23.7);
    }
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
      `${CELL_STATES[replay.state[i]].toLowerCase()} · value ${map.layers.value[i]}`;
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
          emissiveMap={glowTex}
          emissive="#ffffff"
          roughness={0.97}
          metalness={0}
          onBeforeCompile={onBeforeCompile}
          customProgramCacheKey={() => "terrain-with-fire-state"}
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
