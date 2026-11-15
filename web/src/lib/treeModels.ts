// Tree and bush models for the near level of detail (viewer batch V2, D180). Free low-poly models from Polyfork
// (polyfork.dev, CC BY 4.0, credits in web/ASSETS.md), stored in web/public/models/. Each is one vertex-coloured mesh
// of 260–690 triangles (the pine is 7 small meshes, merged here).
//
// Why split: the scene must show a tree's stages (D176 / VIEWER_PLAN V2): green → burning crown → bare charred trunk.
// A model is one mesh, so its triangles are split here by vertex colour into a crown (green) and a trunk (brown) part,
// and each part gets its own instanced mesh. The burned stage uses the "dead tree" model, coloured black.
//
// Sizes: each model is rescaled to the size of the simple shape it replaces (Vegetation.tsx), so the near and far
// levels of detail show the same tree at the same size (true size, REALISM_BRIEF Part C).

import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

export interface TreeModels {
  pineCrown: THREE.BufferGeometry;
  pineTrunk: THREE.BufferGeometry;
  oakCrown: THREE.BufferGeometry;
  oakTrunk: THREE.BufferGeometry;
  shrub: THREE.BufferGeometry;
  snag: THREE.BufferGeometry; // a burned tree: trunk and bare branches
}

const DIR = `${import.meta.env.BASE_URL}models`;
// [file, target height m, target width m] — the size of the far shape it replaces (🔴 visual, Vegetation.tsx).
const FILES = {
  pine: ["sculpted-pine-e45d4f.glb", 10, 9], // flat foliage pads: closer to the stone / Aleppo pine than a fir
  oak: ["oak-tree-50ee7c.glb", 7.4, 6.2], // a round, clustered crown: the evergreen (kermes / holm) oak
  shrub: ["bush-8bb596.glb", 1.5, 3.2],
  snag: ["dead-tree-6795fa.glb", 7.5, 4.4],
} as const;

/** The one mesh of a model file, with its node transform applied, rescaled to (height, width), base at y = 0. */
async function meshOf(loader: GLTFLoader, file: string, height: number, width: number): Promise<THREE.BufferGeometry> {
  const gltf = await loader.loadAsync(`${DIR}/${file}`);
  const parts: THREE.BufferGeometry[] = [];
  gltf.scene.updateMatrixWorld(true);
  gltf.scene.traverse((o) => {
    const mesh = o as THREE.Mesh;
    if (mesh.isMesh) parts.push(mesh.geometry.clone().applyMatrix4(mesh.matrixWorld));
  });
  const g = parts.length === 1 ? parts[0] : mergeGeometries(parts)!;
  g.computeBoundingBox();
  const box = g.boundingBox!;
  const size = box.getSize(new THREE.Vector3());
  const k = width / Math.max(size.x, size.z);
  g.translate(-(box.min.x + box.max.x) / 2, -box.min.y, -(box.min.z + box.max.z) / 2);
  g.scale(k, height / size.y, k);
  return g;
}

/** The triangles whose vertex colour is mostly green (crown) or not (trunk, branches). */
function splitByColour(g: THREE.BufferGeometry): { crown: THREE.BufferGeometry; trunk: THREE.BufferGeometry } {
  const flat = g.index ? g.toNonIndexed() : g;
  const pos = flat.attributes.position as THREE.BufferAttribute;
  const nor = flat.attributes.normal as THREE.BufferAttribute;
  const col = flat.attributes.color as THREE.BufferAttribute;
  const out = { crown: { p: [] as number[], n: [] as number[], c: [] as number[] }, trunk: { p: [] as number[], n: [] as number[], c: [] as number[] } };
  for (let t = 0; t < pos.count; t += 3) {
    let green = 0;
    for (let k = 0; k < 3; k++) green += col.getY(t + k) - col.getX(t + k); // green above red = foliage
    const into = green > 0 ? out.crown : out.trunk;
    for (let k = 0; k < 3; k++) {
      into.p.push(pos.getX(t + k), pos.getY(t + k), pos.getZ(t + k));
      into.n.push(nor.getX(t + k), nor.getY(t + k), nor.getZ(t + k));
      into.c.push(col.getX(t + k), col.getY(t + k), col.getZ(t + k));
    }
  }
  const build = (d: { p: number[]; n: number[]; c: number[] }) => {
    const b = new THREE.BufferGeometry();
    b.setAttribute("position", new THREE.Float32BufferAttribute(d.p, 3));
    b.setAttribute("normal", new THREE.Float32BufferAttribute(d.n, 3));
    b.setAttribute("color", new THREE.Float32BufferAttribute(d.c, 3));
    return b;
  };
  return { crown: build(out.crown), trunk: build(out.trunk) };
}

/** The site models (V2c, Polyfork, CC BY 4.0, see web/ASSETS.md): one merged, vertex-coloured mesh each, base at
 * y = 0. [file, height m, width m] 🔴 sizes: real ones for a hydrant (0.9 m), a 10 m weather mast, an 11 m water
 * tower, a two-bay station 14 m wide; the helipad deck is flattened to a 0.5 m slab. */
const SITE_FILES = {
  station: ["fire-station-e2b756.glb", 9, 14],
  hydrant: ["fire-hydrant-b68b17.glb", 0.9, 0.55],
  tower: ["water-tower-on-a-dbc730.glb", 11, 3],
  mast: ["weather-mast-7d088f.glb", 10, 2.4],
  deck: ["rooftop-helipad-deck-24e53c.glb", 0.5, 18],
} as const;
export type SiteModels = Record<keyof typeof SITE_FILES, THREE.BufferGeometry>;
let pendingSites: Promise<SiteModels> | null = null;

/** Load the five site models once per page. */
export function loadSiteModels(): Promise<SiteModels> {
  if (pendingSites) return pendingSites;
  const loader = new GLTFLoader();
  const names = Object.keys(SITE_FILES) as (keyof typeof SITE_FILES)[];
  pendingSites = Promise.all(names.map((n) => meshOf(loader, SITE_FILES[n][0], SITE_FILES[n][1], SITE_FILES[n][2]))).then((list) => Object.fromEntries(names.map((n, i) => [n, list[i]])) as SiteModels);
  return pendingSites;
}

let pending: Promise<TreeModels> | null = null;

/** Load the four models once per page (later calls share the same promise). */
export function loadTreeModels(): Promise<TreeModels> {
  if (pending) return pending;
  const loader = new GLTFLoader();
  pending = Promise.all([
    meshOf(loader, ...FILES.pine),
    meshOf(loader, ...FILES.oak),
    meshOf(loader, ...FILES.shrub),
    meshOf(loader, ...FILES.snag),
  ]).then(([pine, oak, shrub, snag]) => {
    const p = splitByColour(pine);
    const o = splitByColour(oak);
    return { pineCrown: p.crown, pineTrunk: p.trunk, oakCrown: o.crown, oakTrunk: o.trunk, shrub, snag };
  });
  return pending;
}
