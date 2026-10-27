// The current sky, shared by everything that reflects or is lit by it (water surfaces, water particles).
// Environment.tsx writes it every frame from the sim clock; readers use it in their own useFrame (one frame of
// lag at most, invisible). Colours are linear (three.js colour management), directions in world space.

import * as THREE from "three";

export const SKY = {
  sunDir: new THREE.Vector3(0.3, 0.8, 0.4).normalize(), // towards the sun
  sunColor: new THREE.Color("#fff4e2"),
  sunIntensity: 2, // the directional light's intensity
  horizon: new THREE.Color("#c3d3e0"),
  zenith: new THREE.Color("#5f8fc4"),
  day: 1, // 0 night … 1 full day
};
