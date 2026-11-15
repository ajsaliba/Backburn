// The ground's material detail (viewer batch V2c, D180): five tiling PBR ground textures (Poly Haven, CC0: dry grass,
// pine litter, red soil, stony ground, limestone; colour + normal map each) blended over the terrain by land cover.
//
// Two textures per piece of ground say WHAT is where, both built by lib/patch.ts `groundTexture`:
// - the macro colour map (3.75 m texels): the land's colour seen from far (palette per cover, relief light, large
//   patches). Its alpha is 1 on land and 0 on water (no ground detail under water).
// - the control map (same size): how much of each material is at that point (R grass, G litter, B soil, A rock; what
//   is left to 1 is stony ground).
// The shader patch below (`groundPatch`, added to every detailed ground material) then draws, per pixel:
//   colour = macro colour × (the material's texture ÷ that texture's average colour)
// so up close the ground has real grain (stones, needles, straw) and from far it is exactly the macro colour, with no
// jump in between. Three things hide the tiling: each texture is sampled at three sizes (a 6.5 m tile near the camera,
// rotated 31 m and 170 m tiles for mid and far distance), materials meet along the brighter grains of each other instead of a straight fade
// ("height blend"), and the macro map varies the colour over hundreds of metres.
// The normal maps tilt the lit surface (small-scale relief: no height is invented, the mesh stays the DEM). Steep
// rock uses the texture from the side as well ("triplanar"), so cliffs are not smeared.
// Visual only. If the textures cannot be loaded the ground keeps its macro colour (uGroundOn = 0).

import * as THREE from "three";

const DIR = `${import.meta.env.BASE_URL}textures/ground`;
/** The layers, in the order of the texture arrays. The control map carries the first four of GRASS, LITTER, SOIL,
 * ROCK; STONY is the rest. */
export const GROUND_LAYERS = ["grass", "litter", "soil", "stony", "rock"] as const;
const LAYER_PX = 512;
// 🔴 visual numbers, chosen by eye (V2c): tile sizes, how strongly the normal maps tilt the light, roughness.
const NEAR_TILE_M = 6.5; // the grain itself (stones, straw), seen close up
const MID_TILE_M = 31; // the same texture 5× larger: structure at mid distance
const MID_TILE_B_M = 43; // a second mid tile, turned another way: the two are mixed by the far tile, so no grid shows
const FAR_TILE_M = 170; // … and 26× larger: variation over a hillside
const NEAR_FADE_M: [number, number] = [70, 520]; // the near tile fades out between these camera distances
const MID_FADE_M: [number, number] = [700, 4200];
const BUMP = [0.55, 0.7, 0.6, 0.75, 1.0]; // per layer
const ROUGHNESS = [0.95, 0.97, 0.93, 0.92, 0.82];

const blank = () => {
  const t = new THREE.DataArrayTexture(new Uint8Array(4 * GROUND_LAYERS.length).fill(128), 1, 1, GROUND_LAYERS.length);
  t.needsUpdate = true;
  return t;
};

/** Shared by every ground material: filled when the textures have loaded. */
export const GROUND_UNIFORMS = {
  uGroundColor: { value: blank() as THREE.DataArrayTexture },
  uGroundNormal: { value: blank() as THREE.DataArrayTexture },
  uGroundMean: { value: GROUND_LAYERS.map(() => new THREE.Vector3(1, 1, 1)) },
  uGroundOn: { value: 0 },
};

async function pixels(url: string): Promise<Uint8ClampedArray> {
  const image = new Image();
  image.src = url;
  await image.decode();
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = LAYER_PX;
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(image, 0, 0, LAYER_PX, LAYER_PX);
  return ctx.getImageData(0, 0, LAYER_PX, LAYER_PX).data;
}

function arrayTexture(layers: Uint8ClampedArray[], srgb: boolean): THREE.DataArrayTexture {
  const data = new Uint8Array(LAYER_PX * LAYER_PX * 4 * layers.length);
  layers.forEach((l, i) => data.set(l, i * LAYER_PX * LAYER_PX * 4));
  const t = new THREE.DataArrayTexture(data, LAYER_PX, LAYER_PX, layers.length);
  t.format = THREE.RGBAFormat;
  t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.magFilter = THREE.LinearFilter;
  t.minFilter = THREE.LinearMipmapLinearFilter;
  t.generateMipmaps = true;
  t.anisotropy = 8;
  t.needsUpdate = true;
  return t;
}

const toLinear = (v: number) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);

let started = false;
/** Load the textures once (called by Scene.tsx); the uniforms switch the detail on when they are ready. */
export function loadGroundDetail(): void {
  if (started) return;
  started = true;
  Promise.all(GROUND_LAYERS.flatMap((l) => [pixels(`${DIR}/${l}_color.jpg`), pixels(`${DIR}/${l}_normal.jpg`)]))
    .then((all) => {
      const colours = all.filter((_, i) => i % 2 === 0);
      const normals = all.filter((_, i) => i % 2 === 1);
      colours.forEach((px, layer) => {
        // The texture's average colour (linear light), every 4th pixel: the shader divides by it.
        const sum = [0, 0, 0];
        let count = 0;
        for (let i = 0; i < px.length; i += 16) {
          for (let k = 0; k < 3; k++) sum[k] += toLinear(px[i + k] / 255);
          count++;
        }
        GROUND_UNIFORMS.uGroundMean.value[layer].set(sum[0] / count, sum[1] / count, sum[2] / count);
      });
      GROUND_UNIFORMS.uGroundColor.value = arrayTexture(colours, true);
      GROUND_UNIFORMS.uGroundNormal.value = arrayTexture(normals, false);
      GROUND_UNIFORMS.uGroundOn.value = 1;
    })
    .catch(() => {
      GROUND_UNIFORMS.uGroundOn.value = 0; // no textures: the macro colour alone
    });
}

const f = (v: number) => v.toFixed(3);
const FRAG_HEAD = /* glsl */ `
  uniform sampler2D groundControl;
  uniform mediump sampler2DArray uGroundColor;
  uniform mediump sampler2DArray uGroundNormal;
  uniform vec3 uGroundMean[5];
  uniform float uGroundOn;
  varying vec3 vGroundPos;
  vec2 groundBump = vec2(0.0);
  float groundRough = -1.0;
  // One layer at one tile size, with explicit derivatives (it is sampled inside an if).
  vec4 gTex(mediump sampler2DArray t, vec2 uv, float layer, vec2 dx, vec2 dy) { return textureGrad(t, vec3(uv, layer), dx, dy); }
`;

const FRAG_DETAIL = /* glsl */ `
  {
    vec4 gCtl = texture2D(groundControl, vMapUv);
    float gOn = uGroundOn * texture2D(map, vMapUv).a;
    if (gOn > 0.0) {
      float gW[5];
      gW[0] = gCtl.r; gW[1] = gCtl.g; gW[2] = gCtl.b; gW[4] = gCtl.a;
      gW[3] = max(0.0, 1.0 - gCtl.r - gCtl.g - gCtl.b - gCtl.a);
      float gBumpK[5] = float[5](${BUMP.map(f).join(", ")});
      float gRoughK[5] = float[5](${ROUGHNESS.map(f).join(", ")});
      float gDist = length(vViewPosition);
      float gNear = 1.0 - smoothstep(${f(NEAR_FADE_M[0])}, ${f(NEAR_FADE_M[1])}, gDist);
      float gMid = 1.0 - smoothstep(${f(MID_FADE_M[0])}, ${f(MID_FADE_M[1])}, gDist);
      float gMidNear = 0.35 + 0.65 * smoothstep(25.0, 160.0, gDist); // very close, the enlarged texture would look smeared
      vec2 uvN = vGroundPos.xz / ${f(NEAR_TILE_M)};
      vec2 uvM = mat2(0.8, -0.6, 0.6, 0.8) * vGroundPos.xz / ${f(MID_TILE_M)};
      vec2 uvF = mat2(0.28, 0.96, -0.96, 0.28) * vGroundPos.xz / ${f(FAR_TILE_M)};
      vec2 uvB = mat2(-0.6, 0.8, -0.8, -0.6) * vGroundPos.xz / ${f(MID_TILE_B_M)} + 0.37;
      vec2 dxN = dFdx(uvN), dyN = dFdy(uvN), dxM = dFdx(uvM), dyM = dFdy(uvM), dxF = dFdx(uvF), dyF = dFdy(uvF), dxB = dFdx(uvB), dyB = dFdy(uvB);
      // Steep rock: the texture seen from the side too (triplanar), by how much the surface faces sideways.
      vec3 gFace = normalize(cross(dFdx(vGroundPos), dFdy(vGroundPos)));
      float gSteep = smoothstep(0.45, 0.75, 1.0 - abs(gFace.y));
      vec2 uvS = (abs(gFace.x) > abs(gFace.z) ? vGroundPos.zy : vGroundPos.xy) / ${f(MID_TILE_M)};
      vec2 dxS = dFdx(uvS), dyS = dFdy(uvS);
      vec3 gRatio[5];
      vec2 gN[5];
      float gS[5];
      float gTop = 0.0;
      for (int i = 0; i < 5; i++) {
        gRatio[i] = vec3(1.0); gN[i] = vec2(0.0); gS[i] = 0.0;
        if (gW[i] > 0.004) {
          float l = float(i);
          // The same texture at three sizes, each divided by its average colour, multiplied together: grain near the
          // camera, structure at mid distance, slow variation far away, and no size ever repeats visibly.
          vec3 far = gTex(uGroundColor, uvF, l, dxF, dyF).rgb / uGroundMean[i];
          // Two mid tiles of different size and direction, mixed by the far tile's brightness: the repeat of one never
          // lines up with the repeat of the other.
          float gPick = smoothstep(0.85, 1.15, dot(far, vec3(0.333)));
          vec3 mid = mix(gTex(uGroundColor, uvM, l, dxM, dyM).rgb, gTex(uGroundColor, uvB, l, dxB, dyB).rgb, gPick) / uGroundMean[i];
          vec3 near = gNear > 0.0 ? gTex(uGroundColor, uvN, l, dxN, dyN).rgb / uGroundMean[i] : vec3(1.0);
          vec2 nMid = gTex(uGroundNormal, uvM, l, dxM, dyM).xy * 2.0 - 1.0;
          vec2 nFar = gTex(uGroundNormal, uvF, l, dxF, dyF).xy * 2.0 - 1.0;
          vec2 nNear = gNear > 0.0 ? gTex(uGroundNormal, uvN, l, dxN, dyN).xy * 2.0 - 1.0 : vec2(0.0);
          if (i == 4 && gSteep > 0.0) mid = mix(mid, gTex(uGroundColor, uvS, l, dxS, dyS).rgb / uGroundMean[i], gSteep);
          gRatio[i] = mix(vec3(1.0), near, gNear) * mix(vec3(1.0), mid, 0.7 * gMid * gMidNear) * mix(vec3(1.0), far, 0.5);
          gN[i] = (nNear * gNear + nMid * gMid * gMidNear * 0.9 + nFar * 0.6) * gBumpK[i];
          // Height blend: where two materials meet, the one with the brighter grain wins.
          gS[i] = gW[i] + 0.3 * (dot(gRatio[i], vec3(0.333)) - 1.0);
          gTop = max(gTop, gS[i]);
        }
      }
      vec3 ratio = vec3(0.0);
      float total = 0.0;
      float rough = 0.0;
      for (int i = 0; i < 5; i++) {
        float w = gW[i] > 0.004 ? max(gS[i] - gTop + 0.18, 0.0) : 0.0;
        ratio += gRatio[i] * w; groundBump += gN[i] * w; rough += gRoughK[i] * w; total += w;
      }
      if (total > 0.0) {
        diffuseColor.rgb *= mix(vec3(1.0), ratio / total, gOn);
        groundBump *= gOn / total;
        groundRough = rough / total;
      }
    }
  }
`;

/**
 * Add the ground detail to a ground material's shader. Call it from onBeforeCompile AFTER any other replacement of
 * `#include <map_fragment>` (the terrain's fire code must come after the detail), and before `topoPatch`.
 * `control` is this piece of ground's control map (groundTexture(...).userData.control).
 */
export function groundPatch(shader: THREE.WebGLProgramParametersWithUniforms, control: THREE.Texture) {
  Object.assign(shader.uniforms, GROUND_UNIFORMS, { groundControl: { value: control } });
  shader.vertexShader = shader.vertexShader
    .replace("#include <common>", "#include <common>\nvarying vec3 vGroundPos;")
    .replace("#include <project_vertex>", "#include <project_vertex>\nvGroundPos = (modelMatrix * vec4(transformed, 1.0)).xyz;");
  shader.fragmentShader = shader.fragmentShader
    .replace("#include <common>", `#include <common>\n${FRAG_HEAD}`)
    .replace("#include <map_fragment>", `#include <map_fragment>\n${FRAG_DETAIL}`)
    .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\nif (groundRough >= 0.0) roughnessFactor = groundRough;")
    // The normal maps tilt the lit surface. Texture +u = world +X; the image's up (the normal map's +Y) = world −Z.
    .replace(
      "#include <normal_fragment_maps>",
      `#include <normal_fragment_maps>
      {
        vec3 gWorldN = inverseTransformDirection(normal, viewMatrix);
        gWorldN = normalize(gWorldN + vec3(groundBump.x, 0.0, -groundBump.y));
        normal = normalize((viewMatrix * vec4(gWorldN, 0.0)).xyz);
      }`,
    );
}
