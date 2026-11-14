// 2D topographic map mode (D130, viewer only): the same terrain meshes drawn as a map seen from straight above.
//
// One shader patch (`topoPatch`) is added to every ground material (the window's terrain and the chunks around it).
// With uMap = 0 it changes nothing; with uMap = 1 each ground pixel is replaced by a map colour:
// - paper, light green where the ground is wooded (its colour is greener than red), blue on water;
// - a fixed hillshade from the north-west (the cartographic convention), from the surface normal, so the map does not
//   change with the time of day;
// - contour lines every CONTOUR_M of elevation and a heavier one every 5th, drawn with screen-space derivatives
//   (fwidth) so they stay one pixel wide at any zoom;
// - a 1 km grid in episode metres (the map files carry no latitude / longitude);
// - the fire: burned ground orange, flaming ground red (the window's terrain only; it has the fire-time texture).
// The renderer's tone mapping is switched off in this mode (Scene.tsx), so the colours below are what the screen shows.

import type * as THREE from "three";

export const CONTOUR_M = 20; // 🔴 map convention for 1:25 000 mountain maps

/** Shared uniforms: Scene.tsx sets them from the terrain info and the Display switch. */
export const TOPO = {
  uMap: { value: 0 },
  uExag: { value: 1 }, // relief exaggeration (world Y = (elevation − min) × exaggeration)
  uMinElev: { value: 0 },
  uHalf: { value: 0 }, // half the window size: world X/Z + uHalf = episode metres
};

const FRAG_HEAD = /* glsl */ `
  uniform float uMap;
  uniform float uExag;
  uniform float uMinElev;
  uniform float uHalf;
  varying vec3 vTopoPos;
  vec3 topoGround = vec3(0.0);
  float topoBurn = 0.0;  // set by the terrain's fire code (Terrain.tsx)
  float topoFlame = 0.0;
  vec4 topoState = vec4(0.0); // the per-cell overlay (wet, firebreak, put-out, colour layers), set by Terrain.tsx
  vec3 topoColor() {
    vec3 p = vTopoPos;
    float h = p.y / uExag + uMinElev;
    vec3 nrm = normalize(cross(dFdx(p), dFdy(p)));
    if (nrm.y < 0.0) nrm = -nrm;
    // Flat ground: dot = 0.673 → 0.97; slopes facing the north-west light are lighter, the others darker.
    float shade = clamp(0.97 + 0.6 * (dot(nrm, normalize(vec3(-0.7, 0.9, -0.7))) - 0.673), 0.6, 1.08);
    float wood = clamp((topoGround.g - topoGround.r) * 10.0, 0.0, 1.0);
    float water = clamp((topoGround.b - max(topoGround.r, topoGround.g)) * 6.0, 0.0, 1.0);
    vec3 col = mix(vec3(0.95, 0.94, 0.9), vec3(0.74, 0.85, 0.68), wood * 0.85);
    col = mix(col, vec3(0.62, 0.78, 0.9), water) * shade;
    float f = h / ${CONTOUR_M.toFixed(1)};
    float minor = 1.0 - smoothstep(0.5, 1.5, abs(fract(f + 0.5) - 0.5) / fwidth(f));
    float F = f / 5.0;
    float major = 1.0 - smoothstep(0.8, 2.0, abs(fract(F + 0.5) - 0.5) / fwidth(F));
    col = mix(col, vec3(0.6, 0.45, 0.32), max(minor * 0.4, major * 0.75) * (1.0 - water));
    vec2 g = (p.xz + uHalf) / 1000.0;
    vec2 gd = abs(fract(g + 0.5) - 0.5) / fwidth(g);
    col = mix(col, vec3(0.4, 0.45, 0.55), (1.0 - smoothstep(0.5, 1.5, min(gd.x, gd.y))) * 0.35);
    col = mix(col, vec3(0.95, 0.55, 0.35), topoBurn * 0.6);
    col = mix(col, vec3(0.86, 0.16, 0.08), topoFlame * 0.85);
    col = mix(col, topoState.rgb, topoState.a);
    return col;
  }
`;

/**
 * Add the map mode to a ground material's shader (call from onBeforeCompile, after any other replacement).
 * The output is written after fog and colour-space conversion, as a display colour.
 */
export function topoPatch(shader: THREE.WebGLProgramParametersWithUniforms) {
  Object.assign(shader.uniforms, TOPO);
  shader.vertexShader = shader.vertexShader
    .replace("#include <common>", "#include <common>\nvarying vec3 vTopoPos;")
    .replace("#include <project_vertex>", "#include <project_vertex>\nvTopoPos = (modelMatrix * vec4(transformed, 1.0)).xyz;");
  shader.fragmentShader = shader.fragmentShader
    .replace("#include <common>", `#include <common>\n${FRAG_HEAD}`)
    .replace("#include <color_fragment>", "#include <color_fragment>\ntopoGround = diffuseColor.rgb;")
    .replace("#include <fog_fragment>", "#include <fog_fragment>\nif (uMap > 0.5) gl_FragColor = vec4(topoColor(), 1.0);");
}
