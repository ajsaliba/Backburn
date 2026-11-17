// Shadows without redrawing 5 M tree triangles every frame (V6, lossless performance).
//
// 1. The sun's shadow map (2048², same resolution and box as before) is no longer redrawn every frame. Environment
//    redraws it only when something it shows changed: the sun moved by one SUN_STEP_H step, the point looked at
//    moved by SHADOW_SNAP_M (the shadow box follows it in those steps), or a scene part marked it dirty (trees burned
//    or swapped level of detail, a land chunk streamed in, the relief changed). Between those, the cached map is reused:
//    the same shadows, pixel for pixel.
// 2. Units move every frame, so they leave the cached map and get their own small shadow pass (UnitShadows.tsx): a
//    depth picture of the units only, from the sun, every frame, which the terrain shader reads to darken the ground
//    under each unit (unitShadowGlsl). Cheap: a few thousand triangles.

import * as THREE from "three";

export const SUN_STEP_H = 0.05; // the light direction moves in steps of 3 sim-minutes (0.75° of sun) 🔴 visual
export const SHADOW_SNAP_M = 50; // the shadow box follows the point looked at in 50 m steps 🔴

/** Set by any scene part whose shadow-casting objects changed; Environment redraws the map on the next frame. */
export const SHADOWS = { dirty: true };
export const markShadowsDirty = () => {
  SHADOWS.dirty = true;
};

/** The units' own shadow (UnitShadows.tsx writes it every frame; the terrain shader reads it). */
export const UNIT_SHADOW = {
  map: { value: null as THREE.Texture | null },
  matrix: { value: new THREE.Matrix4() }, // world → the units' shadow camera's clip space
  strength: { value: 0 }, // 0 = off (night, 2D map, no units), up to ~0.5 in full sun
  // Where a unit's shadow can be, in the shadow picture's uv (x, y, radius; up to MAX_SPOTS): the terrain reads the
  // shadow picture only inside these spots, so the 99.9 % of the ground no unit shades costs nothing (V6 perf).
  spots: { value: Array.from({ length: 16 }, () => new THREE.Vector3(-1, -1, 0)) },
  count: { value: 0 },
};
export const MAX_SPOTS = 16;
export const UNIT_SHADOW_LAYER = 6; // the units' shadow-casting meshes, for their own pass

/** GLSL for a ground shader that has a world position: how much of the sun a unit hides here (0 … 1), 5-tap PCF. */
export const UNIT_SHADOW_GLSL = /* glsl */ `
  uniform sampler2D uUnitShadowMap;
  uniform mat4 uUnitShadowMatrix;
  uniform float uUnitShadowK;
  uniform vec3 uUnitSpots[16];
  uniform int uUnitSpotCount;
  float unitShadow(vec3 world) {
    if (uUnitShadowK <= 0.0 || uUnitSpotCount == 0) return 0.0;
    vec4 p = uUnitShadowMatrix * vec4(world, 1.0);
    vec3 s = p.xyz / p.w * 0.5 + 0.5;
    if (s.x <= 0.0 || s.y <= 0.0 || s.x >= 1.0 || s.y >= 1.0 || s.z >= 1.0) return 0.0;
    bool near = false;
    for (int k = 0; k < 16; k++) {
      if (k >= uUnitSpotCount) break;
      vec2 dd = s.xy - uUnitSpots[k].xy;
      if (dot(dd, dd) < uUnitSpots[k].z * uUnitSpots[k].z) near = true;
    }
    if (!near) return 0.0;
    float d = 1.5 / 2048.0;
    // 5 taps, written out (a texture read inside a loop draws a driver warning)
    float hit = step(texture2D(uUnitShadowMap, s.xy).r + 0.0008, s.z)
      + step(texture2D(uUnitShadowMap, s.xy + vec2(d, 0.0)).r + 0.0008, s.z)
      + step(texture2D(uUnitShadowMap, s.xy - vec2(d, 0.0)).r + 0.0008, s.z)
      + step(texture2D(uUnitShadowMap, s.xy + vec2(0.0, d)).r + 0.0008, s.z)
      + step(texture2D(uUnitShadowMap, s.xy - vec2(0.0, d)).r + 0.0008, s.z);
    return hit / 5.0 * uUnitShadowK;
  }
`;
