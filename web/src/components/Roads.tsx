// Roads, tracks and footpaths of the real map (OpenStreetMap, D93) drawn as flat ribbons on the terrain.
//
// One mesh per road class, built once per map. Each polyline is resampled every STEP_M metres so the ribbon follows
// the slope; every vertex sits on the exact height of the terrain mesh (meshGroundY) plus a small lift, and
// polygonOffset pulls it in front of the ground so it never flickers. True size: widths are real road widths
// (lib/roads.ts ROAD_STYLE), so from far away small tracks fade out like they would on a photo.
//
// Surfaces (D127, viewer only): each class has a small procedural texture laid along the road (u across the width,
// v = metres along it / the texture's length in metres), so the markings keep their real size on every road:
// - main road: worn asphalt, solid white edge lines, a dashed centre line (3 m dash every 12 m);
// - village street: patched asphalt and concrete, no markings (as in most Lebanese villages);
// - dirt track: two compacted wheel ruts with a stony, grassy strip between them;
// - footpath: trampled earth.
// Paved roads also get a gravel shoulder: a slightly wider ribbon under them, so the asphalt has an edge.

import { useEffect, useMemo } from "react";
import * as THREE from "three";
import type { MapFile } from "../lib/data";
import { MAJOR, MINOR, PATH, ROAD_STYLE, TRACK, drawnRoads, meshGroundY, type RoadPiece } from "../lib/roads";
import { mulberry32, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";

const STEP_M = 5; // resampling distance along a road (terrain mesh vertices are 10 m apart)
const LIFT_M = 0.25; // above the mesh, before exaggeration; bigger roads a little higher so they cover crossings
const CLASSES = [PATH, TRACK, MINOR, MAJOR];
/** Metres of road one texture repeat covers (🔴 visual: Lebanese practice for the centre dash, ~3 m every 12 m). */
const PERIOD_M: Record<number, number> = { [MAJOR]: 12, [MINOR]: 8, [TRACK]: 6, [PATH]: 4 };
/** Gravel shoulder each side of paved roads (🔴 visual). */
const SHOULDER_M: Record<number, number> = { [MAJOR]: 1.0, [MINOR]: 0.5 };
const GRAVEL = "#8e8576";

/** Polyline resampled to points at most STEP_M apart (keeps every original vertex, so bends stay sharp). */
function resample(p: number[]): number[] {
  const out = [p[0], p[1]];
  for (let k = 2; k < p.length; k += 2) {
    const [x0, y0, x1, y1] = [p[k - 2], p[k - 1], p[k], p[k + 1]];
    const steps = Math.max(1, Math.ceil(Math.hypot(x1 - x0, y1 - y0) / STEP_M));
    for (let s = 1; s <= steps; s++) out.push(x0 + ((x1 - x0) * s) / steps, y0 + ((y1 - y0) * s) / steps);
  }
  return out;
}

/** Triangle strip of one class: left/right edge vertices at ± width/2 around every resampled point, with UVs. */
function ribbon(pieces: RoadPiece[], info: TerrainInfo, width: number, lift: number, period: number): THREE.BufferGeometry {
  const positions: number[] = [];
  const uvs: number[] = [];
  const index: number[] = [];
  const half = width / 2;
  for (const piece of pieces) {
    const p = resample(piece.p);
    const count = p.length / 2;
    const base = positions.length / 3;
    let along = 0; // metres from the start of this piece
    for (let i = 0; i < count; i++) {
      if (i > 0) along += Math.hypot(p[2 * i] - p[2 * i - 2], p[2 * i + 1] - p[2 * i - 1]);
      // Direction = average of the segments before and after (a mitre), so bends have no gaps.
      const a = Math.max(0, i - 1);
      const b = Math.min(count - 1, i + 1);
      let dx = p[2 * b] - p[2 * a];
      let dy = p[2 * b + 1] - p[2 * a + 1];
      const len = Math.hypot(dx, dy) || 1;
      dx /= len;
      dy /= len;
      for (const side of [-1, 1]) {
        const x = p[2 * i] - dy * half * side;
        const y = p[2 * i + 1] + dx * half * side;
        positions.push(toWorldX(info, x), meshGroundY(info, x, y) + lift * info.exaggeration, toWorldZ(info, y));
        uvs.push((side + 1) / 2, along / period);
      }
      if (i > 0) {
        const v = base + 2 * i;
        index.push(v - 2, v, v - 1, v - 1, v, v + 1);
      }
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  g.setIndex(index);
  g.computeVertexNormals();
  return g;
}

/** Surface texture of one class (64 px across the road × 256 px along one PERIOD_M). Colours in sRGB. */
function surfaceTexture(cls: number | "gravel"): THREE.CanvasTexture {
  const W = 64;
  const H = 256;
  const cv = document.createElement("canvas");
  cv.width = W;
  cv.height = H;
  const ctx = cv.getContext("2d")!;
  const rand = mulberry32(typeof cls === "number" ? cls * 97 : 5);
  // The canvas is sRGB: read the style colour back in sRGB (THREE.Color stores linear values).
  const base = new THREE.Color(cls === "gravel" ? GRAVEL : ROAD_STYLE[cls].color).getRGB({ r: 0, g: 0, b: 0 }, THREE.SRGBColorSpace);
  const fill = (c: { r: number; g: number; b: number }, k: number) =>
    `rgb(${Math.min(255, c.r * 255 * k)},${Math.min(255, c.g * 255 * k)},${Math.min(255, c.b * 255 * k)})`;
  ctx.fillStyle = fill(base, 1);
  ctx.fillRect(0, 0, W, H);
  // Grain: many small specks lighter and darker than the base (aggregate in asphalt, pebbles on dirt).
  const specks = cls === "gravel" || cls === TRACK ? 2600 : 1800;
  for (let k = 0; k < specks; k++) {
    ctx.fillStyle = fill(base, 0.75 + rand() * 0.5);
    ctx.fillRect(rand() * W, rand() * H, 1 + rand() * 1.5, 1 + rand() * 1.5);
  }
  const band = (x0: number, x1: number, k: number, alpha: number) => {
    ctx.globalAlpha = alpha;
    ctx.fillStyle = fill(base, k);
    ctx.fillRect(x0 * W, 0, (x1 - x0) * W, H);
    ctx.globalAlpha = 1;
  };
  if (cls === MAJOR) {
    band(0.2, 0.36, 0.85, 0.5); // polished wheel paths, one pair per lane
    band(0.64, 0.8, 0.85, 0.5);
    ctx.fillStyle = "rgba(235,235,228,0.85)";
    ctx.fillRect(2, 0, 2, H); // edge lines (0.2 m at 7 m width ≈ 2 px)
    ctx.fillRect(W - 4, 0, 2, H);
    ctx.fillRect(W / 2 - 1, 0, 2, H * 0.25); // centre dash: 3 m of every 12 m
    for (let k = 0; k < 6; k++) {
      ctx.fillStyle = `rgba(20,20,22,${0.15 + rand() * 0.2})`; // tar-sealed cracks and patches
      ctx.fillRect(rand() * W, rand() * H, 4 + rand() * 12, 1 + rand() * 3);
    }
  } else if (cls === MINOR) {
    for (let k = 0; k < 5; k++) {
      ctx.fillStyle = fill(base, 0.88 + rand() * 0.3); // patched asphalt / poured concrete
      ctx.fillRect(rand() * W * 0.6, rand() * H, 16 + rand() * 30, 20 + rand() * 60);
    }
    band(0.3, 0.7, 0.88, 0.35);
  } else if (cls === TRACK) {
    band(0.16, 0.36, 0.78, 0.7); // wheel ruts
    band(0.64, 0.84, 0.78, 0.7);
    for (let k = 0; k < 220; k++) {
      ctx.fillStyle = `rgba(${90 + rand() * 30},${100 + rand() * 30},${50 + rand() * 20},0.5)`; // dry grass in the middle
      ctx.fillRect(W * (0.4 + rand() * 0.2), rand() * H, 1, 2 + rand() * 3);
    }
  } else if (cls === PATH) {
    band(0.3, 0.7, 0.85, 0.5); // trodden centre
  }
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.anisotropy = 8; // roads are mostly seen at grazing angles
  return tex;
}

export default function Roads({ map, info }: { map: MapFile; info: TerrainInfo }) {
  const layers = useMemo(() => {
    const roads = drawnRoads(map); // OpenStreetMap + the simulator's gap joins (lib/roads.ts)
    const out: { key: string; geometry: THREE.BufferGeometry; texture: THREE.CanvasTexture; offset: number; rough: number }[] = [];
    // Shoulders first (under everything), then the classes from the smallest to the biggest road.
    for (const c of [MINOR, MAJOR]) {
      out.push({
        key: `shoulder${c}`,
        geometry: ribbon(roads.filter((r) => r.c === c), info, ROAD_STYLE[c].width + 2 * SHOULDER_M[c], LIFT_M * 0.9, 4),
        texture: surfaceTexture("gravel"),
        offset: -1,
        rough: 1,
      });
    }
    CLASSES.forEach((c, k) => {
      out.push({
        key: `road${c}`,
        geometry: ribbon(roads.filter((r) => r.c === c), info, ROAD_STYLE[c].width, LIFT_M * (1 + k * 0.2), PERIOD_M[c]),
        texture: surfaceTexture(c),
        offset: -2 - k,
        rough: c === TRACK || c === PATH ? 1 : 0.85,
      });
    });
    return out;
  }, [map, info]);
  useEffect(
    () => () => {
      for (const l of layers) {
        l.geometry.dispose();
        l.texture.dispose();
      }
    },
    [layers],
  );
  if (!map.roads?.length) return null;
  return (
    <group>
      {layers.map(({ key, geometry, texture, offset, rough }) => (
        <mesh key={key} geometry={geometry} receiveShadow renderOrder={1}>
          <meshStandardMaterial
            map={texture}
            roughness={rough}
            side={THREE.DoubleSide}
            polygonOffset
            polygonOffsetFactor={offset}
            polygonOffsetUnits={offset}
          />
        </mesh>
      ))}
    </group>
  );
}
