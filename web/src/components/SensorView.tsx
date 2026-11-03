// The followed aircraft's camera, picture-in-picture (D129, viewer only): what an EO/IR sensor under a helicopter
// (or a drone's gimbal) would see, aimed at the centre of the sector the unit was ordered to (recorded `order`).
//
// How it is drawn, cheaply: every SENSOR_EVERY-th frame the scene is rendered once more from the sensor camera into a
// small off-screen picture (a render target, half floats so flames stay brighter than 1); every frame that picture is
// pasted into a corner of the canvas (PIP) by a one-quad scene. The shadow map is not redrawn for it. Map symbols are on
// SYMBOL_LAYER, which the sensor camera does not see.
// - EO (day camera): the picture as it is, tone mapped like the main view.
// - IR (thermal, "ironbow" palette, black → purple → magenta → orange → yellow → white): brightness stands for heat,
//   so flames and embers are white-hot and the sunlit ground warm. 🔴 This is an approximation from the visible
//   picture, not a heat model: smouldering ground, dark in the visible picture, shows cool.
// useFrame priority 2 = after the main render (PostFx renders at 1). With no PostFx, a priority > 0 hook stops React
// Three Fiber's own render, so this component then renders the main view itself first.

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { PIP, SELECTED, SYMBOL_LAYER, type SensorMode } from "../lib/selection";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { CameraBus } from "../lib/camera";

const SENSOR_EVERY = 4; // frames between two sensor renders (≈ 15 Hz at 60 FPS; each one draws the whole scene again)
const FOV_DEG = 28; // 🔴 medium zoom of a gimbal camera
const FAR_M = 7000; // the sensor sees 7 km: farther terrain chunks are culled (cost)
const PIXELS = 1.5; // render-target pixels per CSS pixel of the picture

const BLIT_FRAG = /* glsl */ `
  uniform sampler2D tSrc;
  uniform float uIR;
  varying vec2 vUv;
  vec3 ironbow(float t) {
    t = clamp(t, 0.0, 1.0);
    vec3 c0 = vec3(0.0, 0.0, 0.04), c1 = vec3(0.17, 0.02, 0.42), c2 = vec3(0.6, 0.05, 0.55);
    vec3 c3 = vec3(0.93, 0.34, 0.08), c4 = vec3(1.0, 0.8, 0.2), c5 = vec3(1.0, 1.0, 0.92);
    if (t < 0.2) return mix(c0, c1, t / 0.2);
    if (t < 0.45) return mix(c1, c2, (t - 0.2) / 0.25);
    if (t < 0.7) return mix(c2, c3, (t - 0.45) / 0.25);
    if (t < 0.9) return mix(c3, c4, (t - 0.7) / 0.2);
    return mix(c4, c5, (t - 0.9) / 0.1);
  }
  void main() {
    vec3 c = texture2D(tSrc, vUv).rgb;
    if (uIR > 0.5) {
      float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
      // Ordinary ground (linear brightness < 0.6) spans the cool part; anything brighter (fire) the hot part.
      float t = l < 0.6 ? l / 0.6 * 0.42 : 0.42 + (1.0 - exp(-(l - 0.6) * 0.9)) * 0.58;
      gl_FragColor = vec4(ironbow(t), 1.0); // the palette is already a display colour
    } else {
      gl_FragColor = vec4(c, 1.0);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }
  }
`;

export default function SensorView({ bus, info, mode, postFx }: { bus: CameraBus; info: TerrainInfo; mode: SensorMode; postFx: boolean }) {
  const { gl, scene, camera, size, raycaster } = useThree();
  const kit = useMemo(() => {
    const target = new THREE.WebGLRenderTarget(PIP.width * PIXELS, PIP.height * PIXELS, { type: THREE.HalfFloatType, samples: 2 });
    const eye = new THREE.PerspectiveCamera(FOV_DEG, PIP.width / PIP.height, 2, FAR_M);
    eye.layers.set(0); // terrain, trees, units, fire — no map symbols
    const quad = new THREE.Mesh(
      new THREE.PlaneGeometry(2, 2),
      new THREE.ShaderMaterial({
        uniforms: { tSrc: { value: target.texture }, uIR: { value: 0 } },
        vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }",
        fragmentShader: BLIT_FRAG,
        depthTest: false,
        depthWrite: false,
      }),
    );
    quad.frustumCulled = false;
    const blit = new THREE.Scene();
    blit.add(quad);
    return { target, eye, quad, blit, look: new THREE.Vector3(), frame: 0 };
  }, []);
  useEffect(
    () => () => {
      kit.target.dispose();
      kit.quad.geometry.dispose();
      (kit.quad.material as THREE.Material).dispose();
    },
    [kit],
  );
  // The main camera sees the map symbols too.
  useEffect(() => {
    camera.layers.enable(SYMBOL_LAYER);
    raycaster.layers.enable(SYMBOL_LAYER); // unit icons stay clickable
  }, [camera, raycaster]);

  useFrame(() => {
    if (!postFx) gl.render(scene, camera); // priority > 0 switched R3F's own render off
    const unit = bus.follow;
    const aircraft = SELECTED.id !== "" && (SELECTED.type === "heli" || SELECTED.type === "drone");
    if (mode === "off" || !unit || !aircraft) return;
    const { eye, look, target } = kit;
    // The sensor hangs under the fuselage and looks at the ordered sector's centre (or straight ahead and down
    // when it is right below: a gimbal does not look up).
    eye.position.copy(unit.position);
    eye.position.y -= SELECTED.type === "heli" ? 1.5 : 0.3;
    look.set(toWorldX(info, SELECTED.targetX), groundY(info, SELECTED.targetX, SELECTED.targetY), toWorldZ(info, SELECTED.targetY));
    if (look.distanceTo(eye.position) < 30) look.y -= 50;
    eye.lookAt(look);
    if (kit.frame++ % SENSOR_EVERY === 0) {
      const autoShadows = gl.shadowMap.autoUpdate;
      gl.shadowMap.autoUpdate = false;
      unit.visible = false; // the camera does not film its own fuselage and bucket line
      gl.setRenderTarget(target);
      gl.clear();
      gl.render(scene, eye);
      gl.setRenderTarget(null);
      unit.visible = true;
      gl.shadowMap.autoUpdate = autoShadows;
    }
    // Paste the picture into its corner (logical pixels; three applies the pixel ratio; y from the bottom).
    (kit.quad.material as THREE.ShaderMaterial).uniforms.uIR.value = mode === "ir" ? 1 : 0;
    const x = size.width - PIP.right - PIP.width;
    const y = size.height - PIP.top - PIP.height;
    const autoClear = gl.autoClear;
    gl.autoClear = false;
    gl.setViewport(x, y, PIP.width, PIP.height);
    gl.setScissor(x, y, PIP.width, PIP.height);
    gl.setScissorTest(true);
    gl.render(kit.blit, eye);
    gl.setScissorTest(false);
    gl.setViewport(0, 0, size.width, size.height);
    gl.autoClear = autoClear;
  }, 2);
  return null;
}
