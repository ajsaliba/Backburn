// The units' own shadow pass (V6, lib/shadowCache.ts): the sun's cached shadow map holds the terrain, trees and
// buildings; the units move every frame, so their shadow-casting meshes are taken out of it and drawn here instead, as
// a depth picture from the sun over the area looked at, every frame. The terrain shader darkens the ground where a unit
// hides the sun (UNIT_SHADOW_GLSL). Only a few thousand triangles, so the cached map's saving stays.

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import type { CameraBus } from "../lib/camera";
import { SKY } from "../lib/sky";
import { MAX_SPOTS, UNIT_SHADOW, UNIT_SHADOW_LAYER } from "../lib/shadowCache";

const SIZE = 2048; // texels per side
const HALF_M = 1100; // half the side of the area covered (m): 1.1 m per texel 🔴 visual
const SCAN_FRAMES = 30; // look for new unit meshes (a bucket hooked on) this often
const SPOT_M = 30; // a unit's shadow lies within this distance of its own point in the sun's view (rotor, truck, bucket) 🔴

export default function UnitShadows({ bus, enabled }: { bus: CameraBus; enabled: boolean }) {
  const { gl, scene, controls } = useThree();
  const target = useMemo(() => {
    const t = new THREE.WebGLRenderTarget(SIZE, SIZE, { depthBuffer: true });
    t.depthTexture = new THREE.DepthTexture(SIZE, SIZE);
    t.depthTexture.type = THREE.UnsignedIntType;
    return t;
  }, []);
  const cam = useMemo(() => {
    const c = new THREE.OrthographicCamera(-HALF_M, HALF_M, HALF_M, -HALF_M, 10, 9000);
    c.layers.set(UNIT_SHADOW_LAYER);
    return c;
  }, []);
  const depth = useMemo(() => new THREE.MeshDepthMaterial(), []);
  const focus = useMemo(() => new THREE.Vector3(), []);
  const at = useMemo(() => new THREE.Vector3(), []);
  useEffect(
    () => () => {
      target.dispose();
      depth.dispose();
      UNIT_SHADOW.map.value = null;
      UNIT_SHADOW.strength.value = 0;
    },
    [target, depth],
  );
  let frame = 0;

  useFrame(() => {
    UNIT_SHADOW.map.value = target.depthTexture;
    if (!enabled || SKY.sunDir.y <= 0.02) {
      UNIT_SHADOW.strength.value = 0;
      return;
    }
    // Every unit mesh that casts a shadow moves to this pass (once), so the cached sun map never shows a stale unit.
    if (frame++ % SCAN_FRAMES === 0) {
      bus.units.forEach((unit) =>
        unit.traverse((o) => {
          const mesh = o as THREE.Mesh;
          if (!mesh.isMesh || !mesh.castShadow) return;
          mesh.castShadow = false;
          mesh.layers.enable(UNIT_SHADOW_LAYER);
        }),
      );
    }
    const t = (controls as unknown as { target?: THREE.Vector3 } | null)?.target;
    if (t) focus.copy(t);
    cam.position.copy(SKY.sunDir).multiplyScalar(3000).add(focus);
    cam.lookAt(focus);
    cam.updateMatrixWorld();
    UNIT_SHADOW.matrix.value.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse);
    UNIT_SHADOW.strength.value = 0.5 * THREE.MathUtils.clamp(SKY.day * 1.5, 0, 1);
    // Each unit's spot: the sun's view looks along the sun, so a unit and its shadow share one point of the picture.
    let n = 0;
    bus.units.forEach((unit) => {
      if (n >= MAX_SPOTS || !unit.visible) return;
      unit.getWorldPosition(at).applyMatrix4(UNIT_SHADOW.matrix.value);
      const u = at.x * 0.5 + 0.5;
      const v = at.y * 0.5 + 0.5;
      if (u < 0 || v < 0 || u > 1 || v > 1) return;
      UNIT_SHADOW.spots.value[n++].set(u, v, SPOT_M / (2 * HALF_M));
    });
    UNIT_SHADOW.count.value = n;
    if (n === 0) return; // no unit in the area: nothing to draw
    const before = gl.getRenderTarget();
    const override = scene.overrideMaterial;
    const fog = scene.fog;
    const background = scene.background;
    scene.overrideMaterial = depth;
    scene.fog = null;
    scene.background = null;
    // This pass has no lights, so it must not use up a pending redraw of the sun's shadow map (lib/shadowCache.ts).
    const pending = gl.shadowMap.needsUpdate;
    gl.shadowMap.needsUpdate = false;
    gl.setRenderTarget(target);
    gl.clear(true, true, false);
    gl.render(scene, cam);
    gl.setRenderTarget(before);
    gl.shadowMap.needsUpdate = pending;
    scene.overrideMaterial = override;
    scene.fog = fog;
    scene.background = background;
  });
  return null;
}
