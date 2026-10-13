// The 3D canvas: camera + navigation + every scene layer.

import { Canvas } from "@react-three/fiber";
import { useMemo } from "react";
import * as THREE from "three";
import type { CameraBus } from "../lib/camera";
import type { MapFile } from "../lib/data";
import type { Replay } from "../lib/replay";
import { makeTerrainInfo } from "../lib/terrain";
import CameraRig from "./CameraRig";
import Director, { type Playhead } from "./Director";
import Effects from "./Effects";
import Environment from "./Environment";
import Fire from "./Fire";
import Logistics from "./Logistics";
import PostFx from "./PostFx";
import SectorGrid from "./SectorGrid";
import Terrain from "./Terrain";
import Units from "./Units";
import Vegetation from "./Vegetation";
import World from "./World";

export interface SceneOptions {
  exaggeration: number;
  showSectors: boolean;
  showLabels: boolean;
  showVegetation: boolean;
  bloom: boolean;
}

interface Props {
  map: MapFile;
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  options: SceneOptions;
  bus: CameraBus;
  hover: React.RefObject<HTMLDivElement>;
  onTick: (frame: number) => void;
}

export default function Scene({ map, replay, playhead, options, bus, hover, onTick }: Props) {
  const info = useMemo(() => makeTerrainInfo(map, options.exaggeration), [map, options.exaggeration]);
  return (
    <Canvas
      shadows
      camera={{ position: [0, 2600, 3400], fov: 42, near: 2, far: 40000 }}
      dpr={[1, 2]}
      gl={{ toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 0.9 }}
    >
      <Director replay={replay} playhead={playhead} onTick={onTick} />
      <Environment replay={replay} playhead={playhead} info={info} map={map} />
      <Terrain map={map} info={info} replay={replay} bus={bus} hover={hover} />
      <World map={map} info={info} />
      <Logistics map={map} info={info} replay={replay} playhead={playhead} showLabels={options.showLabels} />
      {options.showVegetation && <Vegetation map={map} info={info} replay={replay} />}
      <Fire map={map} info={info} replay={replay} playhead={playhead} />
      <Units map={map} replay={replay} playhead={playhead} info={info} bus={bus} showLabels={options.showLabels} />
      <Effects replay={replay} playhead={playhead} info={info} />
      {options.showSectors && <SectorGrid info={info} replay={replay} playhead={playhead} />}
      <CameraRig info={info} replay={replay} bus={bus} />
      {options.bloom && <PostFx />}
    </Canvas>
  );
}
