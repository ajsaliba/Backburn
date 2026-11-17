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
import { useEffect, useMemo, useRef } from "react";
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
import { markShadowsDirty, UNIT_SHADOW, UNIT_SHADOW_GLSL } from "../lib/shadowCache";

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
  // Linear, but the shader samples it so the blend is only a narrow band at the cell edge (D195 smoothCover): a wet patch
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
  // V6 (episode mix fix): three.js compiles this material once and keeps the uniform OBJECTS it saw then (onBeforeCompile
  // is not called again for the same program key). So every per-episode texture lives in a stable box whose value is
  // swapped here: a new episode, a new live batch or a new map is always what is drawn, never the first one's fire.
  const uniforms = useMemo(
    () => ({ uNow: { value: 0 }, uFlicker: { value: 1 }, uTime: { value: 0 }, stateMap: { value: null as THREE.Texture | null }, fireTime: { value: null as THREE.Texture | null }, uCells: { value: 0 }, groundControl: { value: null as THREE.Texture | null } }),
    [],
  );
  uniforms.stateMap.value = stateTex;
  uniforms.fireTime.value = fireTex;
  uniforms.uCells.value = n;
  uniforms.groundControl.value = ground.userData.control as THREE.Texture;
  // The replaced textures are freed on the GPU (a live run rebuilds the fire time every batch).
  useEffect(() => () => fireTex.dispose(), [fireTex]);
  useEffect(() => () => stateTex.dispose(), [stateTex]);
  useEffect(() => () => ground.dispose(), [ground]);
  useEffect(() => {
    markShadowsDirty(); // a new relief casts new shadows (lib/shadowCache.ts)
    return () => geometry.dispose();
  }, [geometry]);
  useEffect(() => () => pickGeometry.dispose(), [pickGeometry]);
  useEffect(() => () => skirtGeometry.dispose(), [skirtGeometry]);
  // What the terrain checks measure (lib/probe.ts): the drawn mesh, not the function it was built from.
  Object.assign(SCENE_TERRAIN, { info, camera, canvas: gl.domElement, roads: roadNet(map), gl, now: uniforms.uNow });

  /** Inject the state overlay into the standard material (see header, layer 3). */
  const onBeforeCompile = useMemo(
    () => (shader: THREE.WebGLProgramParametersWithUniforms) => {
      shader.uniforms.stateMap = uniforms.stateMap;
      shader.uniforms.fireTime = uniforms.fireTime;
      shader.uniforms.uNow = uniforms.uNow;
      shader.uniforms.uFlicker = uniforms.uFlicker;
      shader.uniforms.uTime = uniforms.uTime;
      shader.uniforms.uCells = uniforms.uCells;
      shader.uniforms.uDrawCheck = SCENE_TERRAIN.drawCheck;
      shader.uniforms.uUnitShadowMap = UNIT_SHADOW.map;
      shader.uniforms.uUnitShadowMatrix = UNIT_SHADOW.matrix;
      shader.uniforms.uUnitShadowK = UNIT_SHADOW.strength;
      shader.uniforms.uUnitSpots = UNIT_SHADOW.spots;
      shader.uniforms.uUnitSpotCount = UNIT_SHADOW.count;
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <common>", `#include <common>
          ${UNIT_SHADOW_GLSL}
          uniform sampler2D stateMap;
          uniform sampler2D fireTime;
          uniform float uNow;     // sim minutes since ignition, continuous
          uniform float uFlicker; // ~0.7–1.3, changes every frame
          uniform float uTime;    // real seconds: the fire ring churns even when paused
          // Anti-aliased threshold: a 1-pixel soft edge at any zoom (fwidth), never narrower than soft, never wider than 4 × soft (a
          // jump in x, e.g. at a cell's core edge, must not smear the edge into the core).
          float aaStep(float edge, float x, float soft) { float w = clamp(fwidth(x) * 0.75, soft, soft * 4.0); return smoothstep(edge - w, edge + w, x); }
          uniform float uCells;   // cells per side of the window (192)
          const float FRONT_SLACK = 1.5; // minutes 🔴
          uniform float uDrawCheck; // 1 = draw check (lib/probe.ts drawCheck): output what was decided, as flat colours
          float dcReached = 0.0;
          vec4 dcState = vec4(0.0);
          float fHash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
          float fNoise(vec2 p) {
            vec2 i = floor(p), f = fract(p);
            f = f * f * (3.0 - 2.0 * f);
            return mix(mix(fHash(i), fHash(i + vec2(1.0, 0.0)), f.x), mix(fHash(i + vec2(0.0, 1.0)), fHash(i + vec2(1.0, 1.0)), f.x), f.y);
          }
          vec3 fireGlow = vec3(0.0);
          // ---- smooth cell shapes (V4, D195). A per-cell yes/no (burns, burning now, flaming now, overlay present) is
          // turned into a smooth field with the quadratic B-spline over the 3x3 cells around (the same smoothing as a
          // fluid surface), then cut at 0.5 with an anti-aliased edge: straight runs of cells give straight, soft edges,
          // staircases become curves, a lone cell a round blob. In a cell's core (|offset| < 0.2 of a cell) the cell's own
          // answer is used, so what the episode records is always what is drawn there (truth and draw checks).
          float qbs(float t) { t = abs(t); return t < 0.5 ? 0.75 - t * t : (t < 1.5 ? 0.5 * (1.5 - t) * (1.5 - t) : 0.0); }
          float cellPred(int mode, ivec2 c) {
            ivec2 cc = clamp(c, ivec2(0), ivec2(int(uCells) - 1));
            if (mode == 3) return step(0.004, texelFetch(stateMap, cc, 0).a);
            vec4 f = texelFetch(fireTime, cc, 0);
            float burns = step(0.5, f.b);
            if (mode == 0) return burns;
            float lit = burns * step(f.r, uNow) * (1.0 - step(f.g, uNow));
            if (mode == 1) return lit;
            return lit * step(uNow - f.r, f.a);
          }
          // Domain warp: the smooth field is looked up at a point pushed sideways by noise (warp, ≈2-cell wavelength,
          // up to ~0.3 of a cell), so a straight run of cells gets a wavy, natural edge. Inside a cell's core (|offset| <
          // 0.2, the unwarped point) the cell's own answer is used, with a sharp handover, so the warp has the rest of
          // the cell to play with while the core still shows exactly the recorded state.
          float smoothCover(int mode, vec2 cp, vec2 warp, float noise) {
            vec2 cell0 = floor(cp);
            vec2 off0 = cp - cell0 - 0.5;
            vec2 wp = cp + warp;
            vec2 cell = floor(wp);
            vec2 off = wp - cell - 0.5;
            float sum = 0.0;
            for (int j = -1; j <= 1; j++) {
              for (int i = -1; i <= 1; i++) sum += cellPred(mode, ivec2(cell) + ivec2(i, j)) * qbs(off.x - float(i)) * qbs(off.y - float(j));
            }
            float edge = smoothstep(0.17, 0.23, max(abs(off0.x), abs(off0.y)));
            return aaStep(0.5, mix(cellPred(mode, ivec2(cell0)), sum + noise, edge), 0.02);
          }`)
        .replace("#include <map_fragment>", `#include <map_fragment>
          // Keep the ground's grain under any overlay, so ash and wet soil still look textured.
          float grain = clamp(sqrt(dot(diffuseColor.rgb, vec3(0.333)) / 0.15), 0.6, 1.4);
          // ---- continuous fire (layer 3)
          // ---- the front: smooth and ragged (bilinear ignition time + noise), so it creeps between cells instead of
          // popping 30 m squares (V5; per-cell squares were tried 2026-11-15 and rejected by Charbel: they looked wrong).
          vec4 ft = texture2D(fireTime, vMapUv);           // bilinear: ignite, leave, burns, flaming minutes
          vec2 cpF = vMapUv * uCells;
          vec2 cellWarp = (vec2(fNoise(cpF * 0.47 + 3.7), fNoise(cpF * 0.47 + 61.0)) - 0.5) * 0.5
                        + (vec2(fNoise(cpF * 2.1 + 9.0), fNoise(cpF * 2.1 + 33.0)) - 0.5) * 0.12;
          // Colour only (never checked against the cells): looked up with twice the warp, so no cell row shows in it.
          vec4 ftRaw = texture2D(fireTime, (cpF + cellWarp * 2.0) / uCells);
          // The blend may move a point's times at most FRONT_SLACK minutes from its own cell's recorded minutes, so the
          // front stays smooth but never shows a burning cell unburned (or the reverse) for long (V2 audit 2026-11-15).
          vec4 own = texelFetch(fireTime, ivec2(clamp(floor(vMapUv * uCells), vec2(0.0), vec2(uCells - 1.0))), 0);
          if (own.b > 0.5) {
            ft.r = clamp(ft.r, own.r - FRONT_SLACK, own.r + FRONT_SLACK);
            ft.g = clamp(ft.g, own.g - FRONT_SLACK, own.g + FRONT_SLACK);
          }
          float wobble = (fNoise(vMapUv * 640.0) - 0.5) * 1.6 + (fNoise(vMapUv * 160.0) - 0.5) * 1.2; // minutes
          float since = uNow - ft.r + wobble;               // minutes since the front passed this point
          // The outline of the burned area: the bilinear "burns" flag cut at 0.5 by a noise-warped threshold (±0.12, so
          // a cell's core keeps its own answer), anti-aliased; the front itself is the ignition-time edge.
          float outlineN = (fNoise(vMapUv * uCells * 1.6 + 21.0) - 0.5) * 0.15 + (fNoise(vMapUv * uCells * 4.7 + 2.0) - 0.5) * 0.07 + (fNoise(vMapUv * uCells * 13.0) - 0.5) * 0.03;
          // The time front: in a cell's core the clamped time above (exact to the record), in its edge band the smooth,
          // warped ignition time of the neighbourhood, so the front creeps across cell borders as one organic line.
          vec2 offF = cpF - floor(cpF) - 0.5;
          float edgeF = smoothstep(0.17, 0.23, max(abs(offF.x), abs(offF.y)));
          float sinceEdge = uNow - texture2D(fireTime, (cpF + cellWarp) / uCells).r + wobble;
          since = mix(since, sinceEdge, edgeF);
          float reached = aaStep(0.0, since, 0.12) * smoothCover(0, cpF, cellWarp, outlineN);
          // Smooth zones of the cells burning and flaming now (computed here: derivatives need uniform control flow).
          float zoneN = (fNoise(cpF * 1.7) - 0.5) * 0.3 + (fNoise(cpF * 5.1 + 4.0) - 0.5) * 0.12;
          float burnZone = smoothCover(1, cpF, cellWarp, zoneN);
          dcReached = reached;
          if (reached > 0.0) {
            float flaming = 1.0 - smoothstep(ft.a - 1.0, ft.a + 1.0, since);              // inside the flaming time
            // ±3 min of noise on the burn-out time hides the cell grid between smouldering and burned-out ground.
            float burning = 1.0 - smoothstep(ft.g - 1.0, ft.g + 0.5, uNow + wobble * 0.5); // not out yet (noise hides the grid)
            topoBurn = reached; // 2D map mode (lib/mapMode.ts)
            topoFlame = reached * flaming * burning;
            // V4 (D195) burned ground. The COLOUR comes from smooth fields cut by noise, never from a cell's own
            // times, so no square shows; WHETHER a point is burned or glows stays exact per cell (reached, flaming,
            // burning above), so the truth and draw checks hold.
            // Still burning (smouldering) ground: the burning flags of the four nearest cells, interpolated, cut at 0.5
            // by a noise-warped threshold = an organic smouldering zone behind the front.
            float smoulderZone = burnZone;
            // Ash age from the smooth (unclamped) ignition time: fresh black char greys over ~2.5 h, in large soft patches.
            float n1 = fNoise(vMapUv * 110.0);
            float n2 = fNoise(vMapUv * 620.0 + 5.0);
            float n3 = fNoise(vMapUv * 2600.0 + 11.0);
            float ashAge = clamp((uNow - ftRaw.r) / 150.0, 0.0, 1.0);
            float heavy = smoothstep(4.0, 16.0, ftRaw.a);   // flaming minutes: grass 2, shrub 8, forest 20 → fuel load
            vec3 charCol = vec3(0.028, 0.025, 0.023);
            vec3 greyAsh = vec3(0.24, 0.235, 0.225);
            vec3 whiteAsh = vec3(0.58, 0.57, 0.545);
            // Grey ash creeps in patchily; white ash only where shrubs and trees burned down (heavy fuel), as speckled heaps.
            float greyShare = ashAge * smoothstep(0.2, 0.8, 0.6 * n1 + 0.4 * n2);
            vec3 ashCol = mix(charCol, greyAsh, greyShare);
            ashCol = mix(ashCol, whiteAsh, heavy * ashAge * smoothstep(0.6, 0.85, 0.5 * n2 + 0.5 * n3));
            // Grass fires leave a thin black film: the ground's own grain shows through more than under forest ash.
            float film = mix(0.82, 0.96, heavy);
            vec3 smoulderCol = vec3(0.022, 0.018, 0.016) + vec3(0.05, 0.012, 0.0) * smoothstep(0.55, 0.9, n2) * smoulderZone;
            vec3 burnCol = mix(ashCol, smoulderCol, smoulderZone);
            diffuseColor.rgb = mix(diffuseColor.rgb, burnCol * mix(1.0, grain, 0.85), reached * film);
            // ---- the heat band (V4, D195): behind the front the ground glows yellow-orange, cools through orange-red and
            // deep red to black char, then greys to ash. Its age is the smooth, warped "minutes since the front passed";
            // it cools over a time set by the fuel (grass ~2 min of flame, forest ~20), and turbulent noise drifting in
            // real time makes it flicker and crawl. Only on cells still BURNING (burnZone keeps each cell's core exact).
            vec2 drift = vec2(uTime * 0.9, -uTime * 0.6);
            float patchy = fNoise(vMapUv * 900.0 + drift) * 0.65 + fNoise(vMapUv * 2300.0 - drift * 2.3) * 0.35; // churns in real time
            float crawl = fNoise(vMapUv * 380.0 - drift * 0.7) * 0.6 + fNoise(vMapUv * 1500.0 + drift * 1.7) * 0.4;
            float sinceRaw = max(uNow - ftRaw.r + wobble, 0.0);
            float tau = 1.5 + 0.35 * ftRaw.a;                         // cooling time (min) by fuel load
            float heat = exp(-sinceRaw / tau) * (0.45 + 0.6 * crawl);
            vec3 heatCol = mix(vec3(0.35, 0.03, 0.005), vec3(0.95, 0.22, 0.03), smoothstep(0.12, 0.45, heat));
            heatCol = mix(heatCol, vec3(1.0, 0.55, 0.12), smoothstep(0.45, 0.85, heat));
            heatCol = mix(heatCol, vec3(1.0, 0.82, 0.45), smoothstep(0.85, 1.2, heat));
            vec3 band = heatCol * smoothstep(0.04, 0.3, heat) * 0.95 * burnZone;
            // Hot ground is not black yet: under the glow it is dark red-brown, not char.
            diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.12, 0.035, 0.015) * grain, reached * burnZone * smoothstep(0.1, 0.5, heat) * 0.7);
            float fine = fNoise(vMapUv * 2200.0 + uNow * 0.11);
            float rim = (1.0 - smoothstep(0.0, 0.8, since)) * smoothstep(-0.05, 0.12, since); // the advancing front line, a thin ring
            vec3 front = vec3(1.0, 0.6, 0.18) * 1.2 * rim * (0.35 + 0.9 * patchy) * burnZone;
            // Embers: small specks in sparse clusters on smouldering ground (after the band), each breathing.
            float cluster = smoothstep(0.5, 0.78, fNoise(vMapUv * 260.0 + 2.0));
            float breathe = 0.55 + 0.45 * sin(uTime * 2.3 + n3 * 40.0);
            vec3 embers = vec3(0.95, 0.2, 0.02) * smoothstep(0.84, 0.97, fine) * cluster * breathe * (1.0 - smoothstep(0.1, 0.4, heat)) * burnZone;
            // No glow at all on a cell that never burns (a wet patch that held, an unburned island): its char edge may blend.
            fireGlow = (band + front + embers) * reached * uFlicker;
          }
          // ---- water and firebreaks (layer 4), V4 (D195): organic patches, never 30 m squares.
          // Coverage = is there an overlay at the four nearest cell centres, interpolated (bilinear), then cut at 0.5 with
          // a noise-warped threshold: a lone cell becomes a ragged round blob, neighbouring cells merge into one patch with
          // a natural outline. The colour is the cell's own (or, just outside it, the nearest covered neighbour's). A cell's
          // core always keeps its own class (coverage there stays on its side of 0.5 ± OVERLAY_NOISE): the draw check holds.
          vec2 gp = vMapUv * uCells - 0.5;
          vec2 g0 = floor(gp);
          vec2 fr = gp - g0;
          ivec2 hiC = ivec2(int(uCells) - 1);
          vec4 t00 = texelFetch(stateMap, clamp(ivec2(g0), ivec2(0), hiC), 0);
          vec4 t10 = texelFetch(stateMap, clamp(ivec2(g0) + ivec2(1, 0), ivec2(0), hiC), 0);
          vec4 t01 = texelFetch(stateMap, clamp(ivec2(g0) + ivec2(0, 1), ivec2(0), hiC), 0);
          vec4 t11 = texelFetch(stateMap, clamp(ivec2(g0) + ivec2(1, 1), ivec2(0), hiC), 0);
          vec4 w4 = vec4((1.0 - fr.x) * (1.0 - fr.y), fr.x * (1.0 - fr.y), (1.0 - fr.x) * fr.y, fr.x * fr.y);
          vec4 p4 = step(vec4(0.004), vec4(t00.a, t10.a, t01.a, t11.a));
          float cover = dot(w4, p4);
          vec2 np = vMapUv * uCells;
          float edgeNoise = (fNoise(np * 2.3) - 0.5) * 0.15 + (fNoise(np * 6.7 + 9.1) - 0.5) * 0.07 + (fNoise(np * 19.0 + 3.3) - 0.5) * 0.03;
          float mask = smoothCover(3, np, cellWarp, edgeNoise);
          vec4 ownS = texelFetch(stateMap, clamp(ivec2(floor(np)), ivec2(0), hiC), 0);
          vec4 pick = ownS;
          if (ownS.a < 0.004) {
            vec4 wp = w4 * p4;
            pick = t00;
            float best = wp.x;
            if (wp.y > best) { best = wp.y; pick = t10; }
            if (wp.z > best) { best = wp.z; pick = t01; }
            if (wp.w > best) { pick = t11; }
          }
          vec4 fireState = vec4(pick.rgb, pick.a * mask);
          topoState = fireState; // 2D map mode draws the same overlay
          dcState = ownS * step(0.5, mask);
          // In 3D the scraped cells are only a faint trampled halo: the line itself is FireLines' 1–3 m strip (a real
          // hand line, not a 30 m square of bare soil). Wet ground darkens the soil, with a little of the layer's tint.
          float isBreak = 1.0 - step(0.004, abs(pick.a - 235.0 / 255.0));
          float isWet = step(pick.a, 0.72);
          vec3 wetGround = diffuseColor.rgb * 0.62 + pick.rgb * 0.03;
          vec3 overlayCol = mix(pick.rgb * grain, wetGround, isWet);
          float overlayA = fireState.a * mix(1.0, 0.38, isBreak) * mix(1.0, 1.15, isWet);
          diffuseColor.rgb = mix(diffuseColor.rgb, overlayCol, clamp(overlayA, 0.0, 1.0));
          // Quenched (V4): water kills the glow where a wet patch meets hot ground, and leaves a cold, dark wet edge.
          fireGlow *= 1.0 - mask * isWet;
          // V6: the units' own shadow (lib/shadowCache.ts), drawn every frame while the sun's map is cached.
          diffuseColor.rgb *= 1.0 - unitShadow(vGroundPos);`)
        .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
          totalEmissiveRadiance += fireGlow;`)
        .replace("#include <dithering_fragment>", `#include <dithering_fragment>
          // Draw check: R = burn drawn here (reached), G = fire glow drawn here, B = the overlay's alpha (wet + time
          // left, put-out, firebreak are told apart by it). Nothing else, so a pixel read back is the shader's decision.
          if (uDrawCheck > 0.5) gl_FragColor = vec4(step(0.5, dcReached), step(0.002, dot(fireGlow, vec3(1.0))), dcState.a, 1.0);`);
      groundPatch(shader, ground.userData.control); // the materials' grain, under the fire (lib/groundMaterial.ts)
      shader.uniforms.groundControl = uniforms.groundControl; // the box above, so a new map's control map is used
      topoPatch(shader); // 2D map mode (D130)
    },
    [uniforms],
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
    uniforms.uTime.value = t;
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
        onClick={(e) => {
          // Live setup (D197): a click (not a drag) places the ignition.
          if (!bus.pick || e.delta > 4) return;
          e.stopPropagation();
          bus.pick(e.point.x + info.half, e.point.z + info.half);
          bus.mark = e.point.clone();
        }}
      >
        <meshBasicMaterial visible={false} />
      </mesh>
    </group>
  );
}
