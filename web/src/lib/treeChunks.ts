// Lossless tree performance (V6): spatial chunks and a far level of detail for the instanced trees.
//
// Measured 2026-11-16 (RTX 4050, High, fire view): the trees were ~95 % of the triangles, drawn twice (camera + the
// sun's shadow map), and each species was ONE instanced mesh over the whole 5.8 km window, so nothing was ever culled.
// 1. Chunks: the instances of a species are split into square chunks of CHUNK_CELLS cells, one InstancedMesh each with
//    its own bounding sphere, so three.js drops the chunks outside the camera (and outside the shadow box) per pass.
//    Same trees, same places, same colours: only what cannot be seen is skipped.
// 2. Far level of detail: a chunk whose nearest point is farther than FAR_TREE_M from the camera draws the same trees
//    with a simpler 3D shape (20-triangle crowns instead of 80, a trunk without branches). At that distance a crown is
//    a few pixels wide; the shape is still 3D, lit and shadowed like the near one.
// `ChunkedInstances` keeps the InstancedMesh calls the vegetation code already uses (setMatrixAt, setColorAt, …), so
// restyling a burned cell is unchanged; only the chunks touched are re-uploaded.

import * as THREE from "three";
import { markShadowsDirty } from "./shadowCache";

export const CHUNK_CELLS = 32; // 960 m chunks: 36 over a 192-cell window 🔴 visual / perf
export const FAR_TREE_M = 1400; // beyond this, the simple 3D shapes (beyond the model-tree radius of every preset) 🔴

/** What the vegetation code calls on an instanced mesh (an InstancedMesh fits it too). */
export interface InstanceSink {
  setMatrixAt(i: number, m: THREE.Matrix4): void;
  setColorAt(i: number, c: THREE.Color): void;
  getMatrixAt(i: number, m: THREE.Matrix4): void;
  getColorAt(i: number, c: THREE.Color): void;
  instanceMatrix: { needsUpdate: boolean };
  instanceColor: { needsUpdate: boolean } | null;
}

interface LodPair {
  near: THREE.BufferGeometry;
  far: THREE.BufferGeometry;
}

/** One instanced mesh per chunk, addressed by the global instance index. */
export class ChunkedInstances implements InstanceSink {
  readonly group = new THREE.Group();
  readonly meshes: THREE.InstancedMesh[] = [];
  private readonly chunkOf: Int32Array;
  private readonly localOf: Int32Array;
  private readonly dirtyM: Uint8Array;
  private readonly dirtyC: Uint8Array;
  readonly instanceMatrix: { needsUpdate: boolean };
  readonly instanceColor: { needsUpdate: boolean };

  /** `cells[i]` = the window cell of instance i (row * n + col). */
  constructor(cells: ArrayLike<number>, n: number, lod: LodPair, material: THREE.Material, opts: { castShadow: boolean; receiveShadow: boolean; renderOrder?: number }) {
    const per = Math.ceil(n / CHUNK_CELLS);
    const chunkAt = (cell: number) => Math.floor(Math.floor(cell / n) / CHUNK_CELLS) * per + Math.floor((cell % n) / CHUNK_CELLS);
    const counts = new Int32Array(per * per);
    for (let i = 0; i < cells.length; i++) counts[chunkAt(cells[i])]++;
    const meshOf = new Int32Array(per * per).fill(-1);
    counts.forEach((count, k) => {
      if (!count) return;
      const mesh = new THREE.InstancedMesh(lod.near, material, count);
      mesh.castShadow = opts.castShadow;
      mesh.receiveShadow = opts.receiveShadow;
      if (opts.renderOrder != null) mesh.renderOrder = opts.renderOrder;
      mesh.userData.lod = lod;
      meshOf[k] = this.meshes.length;
      this.meshes.push(mesh);
      this.group.add(mesh);
    });
    this.chunkOf = new Int32Array(cells.length);
    this.localOf = new Int32Array(cells.length);
    const fill = new Int32Array(this.meshes.length);
    for (let i = 0; i < cells.length; i++) {
      const m = meshOf[chunkAt(cells[i])];
      this.chunkOf[i] = m;
      this.localOf[i] = fill[m]++;
    }
    this.dirtyM = new Uint8Array(this.meshes.length);
    this.dirtyC = new Uint8Array(this.meshes.length);
    const flush = (dirty: Uint8Array, colour: boolean) => {
      dirty.forEach((d, k) => {
        if (!d) return;
        const mesh = this.meshes[k];
        if (colour) {
          if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
        } else mesh.instanceMatrix.needsUpdate = true;
        dirty[k] = 0;
      });
    };
    this.instanceMatrix = {
      get needsUpdate() {
        return false;
      },
      set needsUpdate(v: boolean) {
        if (v) flush(dirtyM, false);
      },
    };
    this.instanceColor = {
      get needsUpdate() {
        return false;
      },
      set needsUpdate(v: boolean) {
        if (v) flush(dirtyC, true);
      },
    };
    const dirtyM = this.dirtyM;
    const dirtyC = this.dirtyC;
  }

  setMatrixAt(i: number, m: THREE.Matrix4) {
    const k = this.chunkOf[i];
    this.meshes[k].setMatrixAt(this.localOf[i], m);
    this.dirtyM[k] = 1;
  }
  setColorAt(i: number, c: THREE.Color) {
    const k = this.chunkOf[i];
    this.meshes[k].setColorAt(this.localOf[i], c);
    this.dirtyC[k] = 1;
  }
  getMatrixAt(i: number, m: THREE.Matrix4) {
    this.meshes[this.chunkOf[i]].getMatrixAt(this.localOf[i], m);
  }
  getColorAt(i: number, c: THREE.Color) {
    this.meshes[this.chunkOf[i]].getColorAt(this.localOf[i], c);
  }
  /** After the first fill (every tree at its place): each chunk's bounding sphere, used for culling from then on. A
   * restyle only hides or recolours trees in place, so the sphere stays a superset. */
  bound() {
    for (const mesh of this.meshes) {
      mesh.boundingSphere = null;
      mesh.computeBoundingSphere();
    }
  }
  dispose() {
    for (const mesh of this.meshes) mesh.dispose();
  }
}

const centre = new THREE.Vector3();

/** Near or far shape for each mesh that carries `userData.lod`, from the distance of its bounding sphere's nearest
 * point to the camera. Cheap: one distance per chunk per frame. */
export function applyTreeLod(meshes: Iterable<THREE.Object3D>, camera: THREE.Camera) {
  for (const obj of meshes) {
    const mesh = obj as THREE.InstancedMesh;
    const lod = mesh.userData?.lod as LodPair | undefined;
    if (!lod || !mesh.boundingSphere) continue;
    centre.copy(mesh.boundingSphere.center).applyMatrix4(mesh.matrixWorld);
    const far = camera.position.distanceTo(centre) - mesh.boundingSphere.radius > FAR_TREE_M;
    const want = far ? lod.far : lod.near;
    if (mesh.geometry !== want) {
      mesh.geometry = want;
      if (mesh.castShadow) markShadowsDirty(); // the cached sun map shows the other shape
    }
  }
}
