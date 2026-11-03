// Bloom: very bright pixels (flames, embers, emergency lights, lit windows, the sun) bleed a soft
// glow into their surroundings, the way a camera sees fire. Uses the post-processing passes that ship
// with three.js (no extra package):
//   RenderPass (draw the scene into an HDR buffer) → UnrealBloomPass (blur only pixels brighter than
//   THRESHOLD and add them back) → OutputPass (tone mapping + sRGB, what the renderer normally does).
// The scene is drawn into a multisampled buffer (MSAA_SAMPLES): without it, switching the glow on would lose the
// canvas's antialiasing and every rotor blade, power line and tree edge would stair-step (D125).
// useFrame with priority 1 tells React Three Fiber that we do the rendering from now on.

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { EffectComposer } from "three/examples/jsm/postprocessing/EffectComposer.js";
import { OutputPass } from "three/examples/jsm/postprocessing/OutputPass.js";
import { RenderPass } from "three/examples/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/examples/jsm/postprocessing/UnrealBloomPass.js";

const STRENGTH = 0.5;
const RADIUS = 0.35;
const THRESHOLD = 1.0; // linear brightness; ordinary sunlit ground stays below it
const MSAA_SAMPLES = 4;

export default function PostFx() {
  const { gl, scene, camera, size } = useThree();
  const composer = useMemo(() => {
    const target = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: MSAA_SAMPLES }); // resized below
    const c = new EffectComposer(gl, target);
    c.addPass(new RenderPass(scene, camera));
    c.addPass(new UnrealBloomPass(new THREE.Vector2(256, 256), STRENGTH, RADIUS, THRESHOLD));
    c.addPass(new OutputPass());
    return c;
  }, [gl, scene, camera]);

  useEffect(() => {
    composer.setPixelRatio(gl.getPixelRatio());
    composer.setSize(size.width, size.height);
  }, [composer, gl, size]);

  useEffect(() => () => composer.dispose(), [composer]);

  useFrame((_, delta) => composer.render(delta), 1);
  return null;
}
