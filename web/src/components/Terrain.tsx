// Terrain: the DEM as a smooth 3D surface, with a detailed procedural ground texture and the fire
// states painted on top.
//
// Three layers, each with one job:
// 1. Geometry — SUB vertices per 30 m cell, heights from `groundY` (smooth interpolation + micro-relief).
// 2. Ground texture ((8·n)² texels, built once per map, recipe in lib/patch.ts) — land-cover colour with irregular borders,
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

import { type ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { CELL_STATES } from "../contract";
import type { CameraBus } from "../lib/camera";
import { LANDCOVER_NAMES } from "../lib/colors";
import { cellOverlay, LAYERS, wetNote, type RGBA } from "../lib/layers";
import type { MapFile } from "../lib/data";
import type { Replay } from "../lib/replay";
import { NEVER } from "../lib/fireTiming";
import { groundTexture, runAll, TEXELS_PER_CELL, windowPatch } from "../lib/patch";
import { MESH_SUB, ROAD_STYLE, roadNet } from "../lib/roads";
import { elevationAt, groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";
import { groundPatch } from "../lib/groundMaterial";
import { topoPatch } from "../lib/mapMode";
import { DRAW_CHECK_LAYER, SCENE_OVERLAY, SCENE_TERRAIN } from "../lib/probe";

const SUB = MESH_SUB; // mesh vertices per cell (visual smoothness; lib/roads.ts drapes roads on the same grid)
const PICK_RES = 64; // vertices per side of the invisible mouse-picking mesh
const SKIRT_DEPTH = 120; // metres the edge walls reach below the lowest point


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

/** Vertical walls along the four map edges, from the terrain surface down to the base. They only close the gap that
 * shows when the chunk next to the window is still at a coarser level; they carry the edge's own texture point and an
 * upward normal, so they are drawn like the ground beside them and never as a dark slab (V2c). */
function skirt(info: TerrainInfo, res: number): THREE.BufferGeometry {
  const size = info.n * info.cell;
  const bottom = -SKIRT_DEPTH;
  const positions: number[] = [];
  const uvs: number[] = [];
  const normals: number[] = [];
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
      uvs.push(x / size, y / size, x / size, y / size);
      normals.push(0, 1, 0, 0, 1, 0);
    }
    for (let s = 0; s < res - 1; s++) {
      const a = start + 2 * s;
      index.push(a, a + 2, a + 1, a + 1, a + 2, a + 3);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  g.setAttribute("normal", new THREE.Float32BufferAttribute(normals, 3));
  g.setIndex(index);
  return g;
}

/** Slope (rise/run) per cell from the DEM, by central differences. Used to show bare rock on cliffs. */
function cellTexture(n: number): THREE.DataTexture {
  const tex = new THREE.DataTexture(new Uint8Array(n * n * 4), n, n, THREE.RGBAFormat);
  // Linear, but the shader samples it so the blend is only a narrow band at the cell edge (OVERLAY_BAND): a wet patch
  // blends into the ground like before and is no longer half a cell too wide (V2 audit 2026-11-15).
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearFilter;
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export default function Terrain({ map, info, replay, bus, hover, playhead }: Props) {
  const { n } = info;
  const lastVersion = useRef(-1);
  const lastLayers = useRef(-1);
  const material = useRef<THREE.MeshStandardMaterial>(null);
  const { camera, gl } = useThree();

  const geometry = useMemo(() => heightGrid(info, n * SUB + 1), [info, n]);
  const pickGeometry = useMemo(() => heightGrid(info, PICK_RES), [info]);
  const skirtGeometry = useMemo(() => skirt(info, n * SUB + 1), [info, n]);
  const ground = useMemo(() => runAll(groundTexture(windowPatch(map, info), 0, 0, n * info.cell, n * TEXELS_PER_CELL, info)), [map, info, n]);
  const stateTex = useMemo(() => cellTexture(n), [n]);
  const fireTex = useMemo(() => fireTimeTexture(replay, n), [replay, n]);
  const uniforms = useMemo(() => ({ uNow: { value: 0 }, uFlicker: { value: 1 } }), []);
  // What the terrain checks measure (lib/probe.ts): the drawn mesh, not the function it was built from.
  Object.assign(SCENE_TERRAIN, { info, camera, canvas: gl.domElement, roads: roadNet(map), gl, now: uniforms.uNow });

  /** Inject the state overlay into the standard material (see header, layer 3). */
  const onBeforeCompile = useMemo(
    () => (shader: THREE.WebGLProgramParametersWithUniforms) => {
      shader.uniforms.stateMap = { value: stateTex };
      shader.uniforms.fireTime = { value: fireTex };
      shader.uniforms.uNow = uniforms.uNow;
      shader.uniforms.uFlicker = uniforms.uFlicker;
      shader.uniforms.uCells = { value: n };
      shader.uniforms.uDrawCheck = SCENE_TERRAIN.drawCheck;
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <common>", `#include <common>
          uniform sampler2D stateMap;
          uniform sampler2D fireTime;
          uniform float uNow;     // sim minutes since ignition, continuous
          uniform float uFlicker; // ~0.7–1.3, changes every frame
          uniform float uCells;   // cells per side of the window (192)
          const float FRONT_SLACK = 1.5; // minutes 🔴
          const float OVERLAY_BAND = 0.2; // share of a cell, each side of its edge, where overlay colours blend 🔴
          uniform float uDrawCheck; // 1 = draw check (lib/probe.ts drawCheck): output what was decided, as flat colours
          float dcReached = 0.0;
          vec4 dcState = vec4(0.0);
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
          // ---- the front: smooth and ragged (bilinear ignition time + noise), so it creeps between cells instead of
          // popping 30 m squares (V5; per-cell squares were tried 2026-11-15 and rejected by Charbel: they looked wrong).
          vec4 ft = texture2D(fireTime, vMapUv);           // bilinear: ignite, leave, burns, flaming minutes
          // The blend may move a point's times at most FRONT_SLACK minutes from its own cell's recorded minutes, so the
          // front stays smooth but never shows a burning cell unburned (or the reverse) for long (V2 audit 2026-11-15).
          vec4 own = texelFetch(fireTime, ivec2(clamp(floor(vMapUv * uCells), vec2(0.0), vec2(uCells - 1.0))), 0);
          if (own.b > 0.5) {
            ft.r = clamp(ft.r, own.r - FRONT_SLACK, own.r + FRONT_SLACK);
            ft.g = clamp(ft.g, own.g - FRONT_SLACK, own.g + FRONT_SLACK);
          }
          float wobble = (fNoise(vMapUv * 640.0) - 0.5) * 1.6 + (fNoise(vMapUv * 160.0) - 0.5) * 1.2; // minutes
          float since = uNow - ft.r + wobble;               // minutes since the front passed this point
          float reached = smoothstep(-0.15, 0.15, since) * smoothstep(0.35, 0.6, ft.b);
          dcReached = reached;
          if (reached > 0.0) {
            float flaming = 1.0 - smoothstep(ft.a - 1.0, ft.a + 1.0, since);              // inside the flaming time
            // ±3 min of noise on the burn-out time hides the cell grid between smouldering and burned-out ground.
            float burning = 1.0 - smoothstep(ft.g - 1.0, ft.g + 0.5, uNow + wobble * 0.5); // not out yet (noise hides the grid)
            topoBurn = reached; // 2D map mode (lib/mapMode.ts)
            topoFlame = reached * flaming * burning;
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
            // Glow only while the cell is BURNING (a cell put out while flaming stops glowing at once).
            vec3 flame = vec3(1.0, 0.3, 0.04) * (0.5 + 0.7 * patchy) * flaming * burning;
            vec3 front = vec3(1.0, 0.72, 0.28) * 1.3 * rim * (0.4 + 0.9 * patchy) * burning;
            // Embers: sparse small glowing specks on smouldering ground, not orange blotches.
            vec3 embers = vec3(0.85, 0.2, 0.03) * smoothstep(0.8, 0.95, fine) * (1.0 - flaming) * burning * 0.8;
            // No glow at all on a cell that never burns (a wet patch that held, an unburned island): its char edge may blend.
            fireGlow = (flame * 0.75 + front + embers) * reached * uFlicker * step(0.5, own.b);
          }
          // ---- water and firebreaks (layer 4)
          // Overlay blended only within OVERLAY_BAND of a cell edge: move the sample towards the cell centre so the bilinear
          // blend between two cells happens over a narrow band instead of from centre to centre.
          vec2 cellPos = vMapUv * uCells;
          vec2 cellMid = floor(cellPos) + 0.5;
          vec2 cellOff = cellPos - cellMid;                                   // −0.5 … 0.5 inside the cell
          vec2 bandOff = sign(cellOff) * max(abs(cellOff) - (0.5 - OVERLAY_BAND), 0.0) * (0.5 / OVERLAY_BAND);
          vec2 bandUv = (cellMid + bandOff) / uCells;
          vec4 fireState = texture2D(stateMap, bandUv);
          topoState = fireState; // 2D map mode draws the same overlay
          dcState = fireState;
          diffuseColor.rgb = mix(diffuseColor.rgb, fireState.rgb * grain, fireState.a);`)
        .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
          totalEmissiveRadiance += fireGlow;`)
        .replace("#include <dithering_fragment>", `#include <dithering_fragment>
          // Draw check: R = burn drawn here (reached), G = fire glow drawn here, B = the overlay's alpha (wet + time
          // left, put-out, firebreak are told apart by it). Nothing else, so a pixel read back is the shader's decision.
          if (uDrawCheck > 0.5) gl_FragColor = vec4(step(0.5, dcReached), step(0.002, dot(fireGlow, vec3(1.0))), dcState.a, 1.0);`);
      groundPatch(shader, ground.userData.control); // the materials' grain, under the fire (lib/groundMaterial.ts)
      topoPatch(shader); // 2D map mode (D130)
    },
    [stateTex, fireTex, uniforms, ground, n],
  );

  // The per-cell overlay (wet, firebreak, put-out, or a colour layer): the colours come from lib/layers.ts.
  const rgba = useMemo<RGBA>(() => [0, 0, 0, 0], []);
  const paint = () => {
    const color = stateTex.image.data as Uint8Array;
    for (let i = 0; i < n * n; i++) color.set(cellOverlay(replay, i, rgba), 4 * i);
    stateTex.needsUpdate = true;
    SCENE_OVERLAY.data = color; // the truth check reads what was uploaded (lib/probe.ts)
  };

  useFrame(({ clock }) => {
    if (replay.version !== lastVersion.current || LAYERS.version !== lastLayers.current) {
      paint();
      lastVersion.current = replay.version;
      lastLayers.current = LAYERS.version;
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
    const roads = roadNet(map);
    const lc = (roads.onRoad(x, y) ? `${ROAD_STYLE[roads.cellClass[i]]?.name ?? "road"} · ` : "") + (LANDCOVER_NAMES[map.layers.landcover[i]] ?? "?");
    // Slope and the way it faces (aspect = downhill direction, compass bearing; episode +y is south), D128.
    const d = 10;
    const gx = (elevationAt(info, x + d, y) - elevationAt(info, x - d, y)) / (2 * d);
    const gy = (elevationAt(info, x, y + d) - elevationAt(info, x, y - d)) / (2 * d);
    const slope = Math.round((Math.atan(Math.hypot(gx, gy)) * 180) / Math.PI);
    const bearing = ((Math.atan2(-gx, gy) * 180) / Math.PI + 360) % 360;
    const facing = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(bearing / 45) % 8];
    hover.current.textContent =
      `cell (${r}, ${c}) · ${Math.round(elevationAt(info, x, y))} m · ${slope}° slope${slope >= 3 ? ` · ${facing}-facing` : ""} · ${lc} · ` +
      `${replay.putOut(i) ? "put out by water" : replay.smouldering(i) ? "smouldering" : CELL_STATES[replay.state[i]].toLowerCase()}${wetNote(replay, i)} · value ${Number(map.layers.value[i].toFixed(1))}`;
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
      <mesh geometry={geometry} receiveShadow ref={(m) => { SCENE_TERRAIN.mesh = m; m?.layers.enable(DRAW_CHECK_LAYER); }}>
        <meshStandardMaterial
          ref={material}
          map={ground}
          emissive="#000000"
          roughness={0.97}
          metalness={0}
          side={THREE.DoubleSide}
          onBeforeCompile={onBeforeCompile}
          customProgramCacheKey={() => "terrain-with-fire-time-ground"}
        />
      </mesh>
      <mesh geometry={skirtGeometry} ref={(m) => m && material.current && (m.material = material.current)} />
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
