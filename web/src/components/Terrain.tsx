// Terrain mesh from the DEM heightmap, coloured by land cover, with fire states painted on top.
//
// One vertex per cell centre (128 × 128). Colours live in a 128×128 DataTexture (one texel per cell):
// land cover, overwritten by BURNED (charcoal), WET (blue), FIREBREAK (brown). BURNING cells are
// written into a second texture used as the emissive map, so they glow; the glow flickers in useFrame.
// Textures are only rewritten when the replay state actually changed (replay.version).

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { CELL_STATES } from "../contract";
import { LANDCOVER_RGB, STATE_RGB } from "../lib/colors";
import type { MapFile } from "../lib/data";
import type { Replay } from "../lib/replay";
import { mulberry32, type TerrainInfo } from "../lib/terrain";

interface Props {
  map: MapFile;
  info: TerrainInfo;
  replay: Replay;
}

export default function Terrain({ map, info, replay }: Props) {
  const { n, cell, half, minElev, exaggeration, heights } = info;
  const lastVersion = useRef(-1);
  const material = useRef<THREE.MeshStandardMaterial>(null);

  const geometry = useMemo(() => {
    const positions = new Float32Array(n * n * 3);
    const uvs = new Float32Array(n * n * 2);
    for (let r = 0; r < n; r++) {
      for (let c = 0; c < n; c++) {
        const i = r * n + c;
        positions[3 * i] = (c + 0.5) * cell - half;
        positions[3 * i + 1] = (heights[i] - minElev) * exaggeration;
        positions[3 * i + 2] = (r + 0.5) * cell - half;
        uvs[2 * i] = (c + 0.5) / n;
        uvs[2 * i + 1] = (r + 0.5) / n; // texture row r = map row r
      }
    }
    const index: number[] = [];
    for (let r = 0; r < n - 1; r++) {
      for (let c = 0; c < n - 1; c++) {
        const a = r * n + c;
        index.push(a, a + n, a + 1, a + 1, a + n, a + n + 1);
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    g.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
    g.setIndex(index);
    g.computeVertexNormals();
    return g;
  }, [n, cell, half, minElev, exaggeration, heights]);

  // Base colours per cell (land cover with a little seeded variation so it doesn't look flat).
  const baseColors = useMemo(() => {
    const rand = mulberry32(7);
    const out = new Uint8Array(n * n * 3);
    for (let i = 0; i < n * n; i++) {
      const rgb = LANDCOVER_RGB[map.layers.landcover[i]] ?? [150, 140, 120];
      const jitter = 0.92 + rand() * 0.16;
      for (let k = 0; k < 3; k++) out[3 * i + k] = Math.min(255, rgb[k] * jitter);
    }
    return out;
  }, [map, n]);

  const [colorTex, glowTex] = useMemo(() => {
    const make = () => {
      const tex = new THREE.DataTexture(new Uint8Array(n * n * 4), n, n, THREE.RGBAFormat);
      tex.magFilter = THREE.LinearFilter;
      tex.minFilter = THREE.LinearFilter;
      tex.colorSpace = THREE.SRGBColorSpace;
      return tex;
    };
    return [make(), make()];
  }, [n]);

  const paint = () => {
    const color = colorTex.image.data as Uint8Array;
    const glow = glowTex.image.data as Uint8Array;
    for (let i = 0; i < n * n; i++) {
      const name = CELL_STATES[replay.state[i]];
      const override = STATE_RGB[name];
      const rgb = override ?? [baseColors[3 * i], baseColors[3 * i + 1], baseColors[3 * i + 2]];
      color[4 * i] = rgb[0];
      color[4 * i + 1] = rgb[1];
      color[4 * i + 2] = rgb[2];
      color[4 * i + 3] = 255;
      const burning = name === "BURNING";
      glow[4 * i] = burning ? 255 : 0;
      glow[4 * i + 1] = burning ? 110 : 0;
      glow[4 * i + 2] = burning ? 20 : 0;
      glow[4 * i + 3] = 255;
    }
    colorTex.needsUpdate = true;
    glowTex.needsUpdate = true;
  };

  useFrame(({ clock }) => {
    if (replay.version !== lastVersion.current) {
      paint();
      lastVersion.current = replay.version;
    }
    if (material.current) {
      const t = clock.elapsedTime;
      material.current.emissiveIntensity = 1.6 + 0.5 * Math.sin(t * 11) + 0.3 * Math.sin(t * 23.7);
    }
  });

  return (
    <mesh geometry={geometry} receiveShadow>
      <meshStandardMaterial
        ref={material}
        map={colorTex}
        emissiveMap={glowTex}
        emissive="#ffffff"
        roughness={0.95}
        metalness={0}
      />
    </mesh>
  );
}
