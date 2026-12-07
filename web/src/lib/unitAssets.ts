// Unit and helibase models from vetted model files (V3b, D192): Polyfork (polyfork.dev), CC BY 4.0, credits and changes
// in web/ASSETS.md. Loaded once per page; every unit shares the geometries.
//
// What is changed here, in code (the files stay as downloaded):
// - Axes: the files face +Z; the viewer's models face −Z (UnitModels.tsx). Each part is turned half a turn and baked.
// - Size (true size, REALISM_BRIEF Part C; 🔴 in docs/knowledge/assumptions.md):
//   helicopter: the airframe ×1.13 = a Bell 212 / Huey II fuselage (12.9 m long, 4.4 m tall; configs/units.yaml says
//   "Huey II / AB 212"); its rotor is a light helicopter's (8 m), so the rotor alone is scaled to the real 14.6 m and the
//   tail rotor to 2.6 m. Crew truck ×1.08 = a 6.6 m army 2½-ton truck. Firefighter as modelled (1.83 m with helmet).
// - Paint: the helicopter's blue-and-white civil scheme → the Lebanese Air Force's two-tone (olive, sand); the hand
//   crews (who ride the army truck) get olive fatigues instead of the tan turnout coat; the water bowser is painted
//   white as the helibase's fuel bowser. Vertex colours only, no textures.
// - Parts: each moving part (rotors, wheels, steering, windsock swivel) is kept apart around its own pivot; everything
//   else is merged into one mesh per model (one draw call). The firefighter's nine skinned parts become one skinned mesh.

import * as THREE from "three";
import { GLTFLoader, type GLTF } from "three/examples/jsm/loaders/GLTFLoader.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

const DIR = `${import.meta.env.BASE_URL}models`;

/** A part about its pivot: geometry in the pivot's frame, pivot position in the model frame (−Z forward, metres). */
export interface Part {
  geometry: THREE.BufferGeometry;
  at: THREE.Vector3;
}

export interface HeliAsset {
  airframe: THREE.BufferGeometry; // origin 2 m above the skids (Units.tsx SKID.heli), nose −Z
  rotor: Part; // spins about Y
  tail: Part; // spins about X
  navLeft: THREE.Vector3; // stabiliser tips (red = left, green = right), anti-collision beacon, tail strobe
  navRight: THREE.Vector3;
  beacon: THREE.Vector3;
  strobe: THREE.Vector3;
  rotorRadius: number;
}

export interface TruckAsset {
  body: THREE.BufferGeometry; // origin on the ground under the truck's centre, nose −Z
  wheels: (Part & { steer: boolean; left: boolean })[];
  wheelR: number;
  wheelbase: number;
  tailgateZ: number; // the back of the load bed (+Z = behind the centre): where the crew gets in and out
  length: number;
}

export interface FigureAsset {
  template: THREE.Object3D; // one merged skinned mesh + its bones; clone with SkeletonUtils.clone
  idle: THREE.AnimationClip;
  walk: THREE.AnimationClip;
}

export interface BaseAsset {
  deck: THREE.BufferGeometry; // landing deck, 1 m wide footprint (scaled per pad), 1 m tall (flattened per use)
  decal: THREE.BufferGeometry; // the full pad marking (four mirrored quarters), 1 m wide
  hangar: THREE.BufferGeometry;
  bowser: THREE.BufferGeometry;
  floodlight: THREE.BufferGeometry;
  sockMast: THREE.BufferGeometry;
  sock: Part; // turns about Y at the top of the mast, points +Z (downwind) at rest before the turn
}

export interface UnitAssets {
  heli: HeliAsset;
  truck: TruckAsset;
  figure: { cd: FigureAsset; army: FigureAsset };
  base: BaseAsset;
}

// 🔴 sizes (assumptions.md): see the header.
const HELI_SCALE = 1.13;
const HELI_ROTOR_D_M = 14.6;
const HELI_TAIL_ROTOR_D_M = 2.6;
const TRUCK_SCALE = 1.08;

const HALF_TURN = new THREE.Matrix4().makeRotationY(Math.PI);

/** A mesh's geometry with `matrix` applied, non-indexed, float colours, only position / normal / colour kept. */
function baked(mesh: THREE.Mesh, matrix: THREE.Matrix4): THREE.BufferGeometry {
  let g = mesh.geometry.clone();
  if (g.index) g = g.toNonIndexed();
  g.applyMatrix4(matrix);
  const out = new THREE.BufferGeometry();
  out.setAttribute("position", g.attributes.position);
  out.setAttribute("normal", g.attributes.normal);
  const c = g.attributes.color;
  const col = new Float32Array(g.attributes.position.count * 3);
  for (let i = 0; i < g.attributes.position.count; i++) {
    col[3 * i] = c ? c.getX(i) : 1;
    col[3 * i + 1] = c ? c.getY(i) : 1;
    col[3 * i + 2] = c ? c.getZ(i) : 1;
  }
  out.setAttribute("color", new THREE.BufferAttribute(col, 3));
  return out;
}

function merged(parts: THREE.BufferGeometry[]): THREE.BufferGeometry {
  return parts.length === 1 ? parts[0] : mergeGeometries(parts)!;
}

function meshesUnder(o: THREE.Object3D): THREE.Mesh[] {
  const out: THREE.Mesh[] = [];
  o.traverse((c) => (c as THREE.Mesh).isMesh && out.push(c as THREE.Mesh));
  return out;
}

/** Recolour vertex colours: each rule tests a colour and gives the new one; the shade (brightness ratio) is kept. */
function recolour(g: THREE.BufferGeometry, rule: (c: THREE.Color) => THREE.Color | null) {
  const a = g.attributes.color as THREE.BufferAttribute;
  const c = new THREE.Color();
  for (let i = 0; i < a.count; i++) {
    c.setRGB(a.getX(i), a.getY(i), a.getZ(i));
    const to = rule(c);
    if (to) a.setXYZ(i, to.r, to.g, to.b);
  }
}
const isBlue = (c: THREE.Color) => c.b > c.r + 0.08 && c.b > c.g; // the civil scheme's two blues
const LAF = { olive: new THREE.Color("#5b6342"), dark: new THREE.Color("#4a3d2c"), sand: new THREE.Color("#c4b48c") };

function helicopter(gltf: GLTF): HeliAsset {
  const s = gltf.scene;
  s.updateMatrixWorld(true);
  // model frame = half turn × scale, the skids (y ≈ 0.05 in the file) 2 m under the origin
  const frame = new THREE.Matrix4().makeTranslation(0, -2, 0).multiply(HALF_TURN).multiply(new THREE.Matrix4().makeScale(HELI_SCALE, HELI_SCALE, HELI_SCALE));
  const rotorNode = s.getObjectByName("rotor-main")!;
  const tailNode = s.getObjectByName("rotor-tail")!;
  const fixed = meshesUnder(s).filter((m) => !isUnder(m, rotorNode) && !isUnder(m, tailNode));
  const airframe = merged(fixed.map((m) => baked(m, frame.clone().multiply(m.matrixWorld))));
  recolour(airframe, (c) => {
    if (isBlue(c)) return (c.r > 0.2 ? LAF.olive : LAF.dark).clone(); // light blue body → olive, dark blue trim → brown
    if (c.r > 0.7 && c.g > 0.7 && c.b > 0.7) return LAF.sand.clone(); // white top → sand
    return null;
  });
  const part = (node: THREE.Object3D, scale: THREE.Vector3): Part => {
    const local = new THREE.Matrix4().copy(node.matrixWorld).invert();
    const geometry = merged(meshesUnder(node).map((m) => baked(m, HALF_TURN.clone().multiply(new THREE.Matrix4().makeScale(scale.x, scale.y, scale.z)).multiply(local.clone().multiply(m.matrixWorld)))));
    return { geometry, at: new THREE.Vector3().setFromMatrixPosition(node.matrixWorld).applyMatrix4(frame) };
  };
  const rotorBox = new THREE.Box3().setFromObject(rotorNode);
  const rotorK = HELI_ROTOR_D_M / (rotorBox.max.x - rotorBox.min.x);
  const tailBox = new THREE.Box3().setFromObject(tailNode);
  const tailK = HELI_TAIL_ROTOR_D_M / (tailBox.max.y - tailBox.min.y);
  // Light positions measured on the file's airframe (scratch profile of its vertices), then put in the model frame.
  const p = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z).applyMatrix4(frame);
  return {
    airframe,
    rotor: part(rotorNode, new THREE.Vector3(rotorK, HELI_SCALE, rotorK)),
    tail: part(tailNode, new THREE.Vector3(HELI_SCALE, tailK, tailK)),
    navLeft: p(1.14, 2.1, -5.25), // the file's +X is the aircraft's left (it faces +Z)
    navRight: p(-1.14, 2.1, -5.25),
    beacon: p(0, 3.33, -1.3),
    strobe: p(0, 3.1, -6.95),
    rotorRadius: HELI_ROTOR_D_M / 2,
  };
}

function isUnder(o: THREE.Object3D, parent: THREE.Object3D): boolean {
  for (let p: THREE.Object3D | null = o; p; p = p.parent) if (p === parent) return true;
  return false;
}

function truck(gltf: GLTF): TruckAsset {
  const s = gltf.scene;
  s.updateMatrixWorld(true);
  const frame = HALF_TURN.clone().multiply(new THREE.Matrix4().makeScale(TRUCK_SCALE, TRUCK_SCALE, TRUCK_SCALE));
  const wheelNodes = ["wheel-fl", "wheel-fr", "wheel-ml", "wheel-mr", "wheel-rl", "wheel-rr"].map((n) => s.getObjectByName(n)!).filter(Boolean);
  const fixed = meshesUnder(s).filter((m) => !wheelNodes.some((w) => isUnder(m, w)));
  const body = merged(fixed.map((m) => baked(m, frame.clone().multiply(m.matrixWorld))));
  const wheels = wheelNodes.map((w) => {
    const local = new THREE.Matrix4().copy(w.matrixWorld).invert();
    const geometry = merged(meshesUnder(w).map((m) => baked(m, frame.clone().multiply(local.clone().multiply(m.matrixWorld)).setPosition(0, 0, 0))));
    return { geometry, at: new THREE.Vector3().setFromMatrixPosition(w.matrixWorld).applyMatrix4(frame), steer: w.name.endsWith("fl") || w.name.endsWith("fr"), left: w.name.endsWith("l") };
  });
  body.computeBoundingBox();
  const box = body.boundingBox!;
  const front = Math.min(...wheels.map((w) => w.at.z));
  const rear = Math.max(...wheels.map((w) => w.at.z));
  return { body, wheels, wheelR: wheels[0].at.y, wheelbase: rear - front, tailgateZ: box.max.z, length: box.max.z - box.min.z };
}

/** The firefighter: the nine skinned parts merged into one skinned mesh on the same bones; `olive` = army fatigues. */
function figure(gltf: GLTF, olive: boolean): FigureAsset {
  const s = gltf.scene;
  const skinned = meshesUnder(s) as THREE.SkinnedMesh[];
  const skeleton = skinned[0].skeleton;
  const parts = skinned.map((m) => {
    let g = m.geometry.clone();
    if (g.index) g = g.toNonIndexed();
    // Joint indices refer to each part's own skin; map them onto the first skin's bone order.
    const remap = m.skeleton.bones.map((b) => skeleton.bones.indexOf(b));
    const j = g.attributes.skinIndex as THREE.BufferAttribute;
    const jf = new Float32Array(j.count * 4);
    for (let i = 0; i < j.count; i++) for (let k = 0; k < 4; k++) jf[4 * i + k] = Math.max(0, remap[j.getComponent(i, k)]);
    const out = baked(m, new THREE.Matrix4()); // the parts carry no node transform (checked: all at the origin)
    out.setAttribute("skinIndex", new THREE.Uint16BufferAttribute(Uint16Array.from(jf), 4));
    const w = g.attributes.skinWeight as THREE.BufferAttribute;
    const wf = new Float32Array(w.count * 4);
    for (let i = 0; i < w.count; i++) for (let k = 0; k < 4; k++) wf[4 * i + k] = w.getComponent(i, k);
    out.setAttribute("skinWeight", new THREE.BufferAttribute(wf, 4));
    if (olive && /coat|bottom|hat/.test(m.name)) {
      const fatigues = new THREE.Color("#5d6645");
      const helmet = new THREE.Color("#4d5638");
      recolour(out, (c) => {
        const lum = (c.r + c.g + c.b) / 3;
        if (/hat/.test(m.name)) return helmet.clone().multiplyScalar(0.6 + lum);
        return lum > 0.45 ? c.clone().multiplyScalar(0.55) : fatigues.clone().multiplyScalar(0.55 + lum * 1.6); // stripes dulled
      });
    } else if (/coat|bottom|hat/.test(m.name)) {
      // Civil Defence engine crews (demo fix 2026-12-07): the file's tan coat was close to skin colour and read as "no
      // uniform"; navy turnout coat and trousers, reflective stripes kept bright, yellow helmet. 🔴 look, not data.
      const navy = new THREE.Color("#263247");
      const helmet = new THREE.Color("#d9a514");
      recolour(out, (c) => {
        const lum = (c.r + c.g + c.b) / 3;
        if (/hat/.test(m.name)) return helmet.clone().multiplyScalar(0.55 + lum * 0.6);
        return lum > 0.6 ? c.clone() : navy.clone().multiplyScalar(0.6 + lum * 1.2); // stripes stay
      });
    }
    return out;
  });
  // The bones hang under the first part ("body"), so it stays and takes the merged geometry; the others go.
  const mesh = skinned[0];
  mesh.geometry = mergeGeometries(parts)!;
  mesh.material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.85 });
  mesh.castShadow = true;
  mesh.frustumCulled = false; // the skinned bounds do not follow the pose
  for (const m of skinned.slice(1)) m.parent?.remove(m);
  // The file faces +Z; the viewer's figures face −Z like every model.
  const template = new THREE.Group();
  s.rotation.y = Math.PI;
  template.add(s);
  const clip = (name: string) => {
    const c = gltf.animations.find((a) => a.name === name)!.clone();
    // Walk in place: the hips may carry the forward motion; the viewer moves the figure along the recorded walk.
    for (const t of c.tracks)
      if (t.name.endsWith(".position")) {
        const v = t.values;
        for (let i = 0; i < v.length; i += 3) {
          v[i] = v[0];
          v[i + 2] = v[2];
        }
      }
    return c;
  };
  return { template, idle: clip("Idle"), walk: clip("Walk") };
}

function base(deckG: GLTF, decalG: GLTF, hangarG: GLTF, bowserG: GLTF, lightG: GLTF, sockG: GLTF): BaseAsset {
  const unit = (g: GLTF, filter?: (m: THREE.Mesh) => boolean): THREE.BufferGeometry => {
    g.scene.updateMatrixWorld(true);
    return merged(meshesUnder(g.scene).filter((m) => !filter || filter(m)).map((m) => baked(m, HALF_TURN.clone().multiply(m.matrixWorld))));
  };
  // Deck: 12 m in the file → 1 m footprint, 3 m tall → 1 m; the pad scales it.
  const deck = unit(deckG).scale(1 / 12, 1 / 3, 1 / 12);
  // The decal is one quarter (its pad centre at the file's +X +Z corner): four mirrored copies make the marking.
  decalG.scene.updateMatrixWorld(true);
  const quarter = merged(meshesUnder(decalG.scene).map((m) => baked(m, m.matrixWorld))).translate(-1, 0, -1);
  const quarters = [
    [1, 1],
    [-1, 1],
    [1, -1],
    [-1, -1],
  ].map(([sx, sz]) => {
    const q = quarter.clone().scale(sx, 1, sz);
    if (sx * sz < 0) flipWinding(q);
    return q;
  });
  const decal = mergeGeometries(quarters)!.scale(0.25, 1, 0.25); // 4 m across → 1 m
  const bowser = unit(bowserG);
  recolour(bowser, (c) => (c.r > 0.5 && c.g > 0.25 && c.g < 0.45 && c.b < 0.15 ? new THREE.Color("#d9d9d4").multiplyScalar(c.r / 0.77) : null)); // yellow → white
  sockG.scene.updateMatrixWorld(true);
  const swivel = sockG.scene.getObjectByName("swivel")!;
  const sockMast = merged(meshesUnder(sockG.scene).filter((m) => !isUnder(m, swivel)).map((m) => baked(m, m.matrixWorld)));
  const local = new THREE.Matrix4().copy(swivel.matrixWorld).invert();
  const sock = { geometry: merged(meshesUnder(swivel).map((m) => baked(m, local.clone().multiply(m.matrixWorld)))), at: new THREE.Vector3().setFromMatrixPosition(swivel.matrixWorld) };
  return { deck, decal, hangar: unit(hangarG), bowser, floodlight: unit(lightG), sockMast, sock };
}

/** Mirroring in one axis turns triangles inside out: swap two corners of each one. */
function flipWinding(g: THREE.BufferGeometry) {
  for (const name of ["position", "normal", "color"]) {
    const a = g.attributes[name] as THREE.BufferAttribute;
    for (let t = 0; t < a.count; t += 3)
      for (let k = 0; k < a.itemSize; k++) {
        const v = a.getComponent(t + 1, k);
        a.setComponent(t + 1, k, a.getComponent(t + 2, k));
        a.setComponent(t + 2, k, v);
      }
  }
}

let pending: Promise<UnitAssets> | null = null;

/** Load every unit and helibase model once per page (later calls share the promise). */
export function loadUnitAssets(): Promise<UnitAssets> {
  if (pending) return pending;
  const loader = new GLTFLoader();
  const get = (f: string) => loader.loadAsync(`${DIR}/${f}.glb`);
  pending = Promise.all(
    ["helicopter-9d1986", "military-cargo-truck-652f66", "firefighter-b13b36", "firefighter-b13b36", "rooftop-helipad-deck-24e53c", "helipad-marking-decal-e697dd", "vehicle-depot-hangar-6adb80", "water-bowser-f6768c", "floodlight-mast-4482be", "windsock-d5df79"].map(get),
  ).then(([h, t, f1, f2, deck, decal, hangar, bowser, light, sock]) => ({
    heli: helicopter(h),
    truck: truck(t),
    figure: { cd: figure(f1, false), army: figure(f2, true) },
    base: base(deck, decal, hangar, bowser, light, sock),
  }));
  return pending;
}

