// The 3D canvas: camera + orbit controls + every scene layer.

import { OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { useMemo } from "react";
import type { MapFile } from "../lib/data";
import type { Replay } from "../lib/replay";
import { makeTerrainInfo } from "../lib/terrain";
import Director, { type Playhead } from "./Director";
import Effects from "./Effects";
import Environment from "./Environment";
import SectorGrid from "./SectorGrid";
import Terrain from "./Terrain";
import Units from "./Units";
import Vegetation from "./Vegetation";

export interface SceneOptions {
  exaggeration: number;
  showSectors: boolean;
  showLabels: boolean;
  showVegetation: boolean;
}

interface Props {
  map: MapFile;
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  options: SceneOptions;
  onTick: (frame: number) => void;
}

export default function Scene({ map, replay, playhead, options, onTick }: Props) {
  const info = useMemo(() => makeTerrainInfo(map, options.exaggeration), [map, options.exaggeration]);
  return (
    <Canvas shadows camera={{ position: [0, 2600, 3400], fov: 42, near: 5, far: 30000 }} dpr={[1, 2]}>
      <Director replay={replay} playhead={playhead} onTick={onTick} />
      <Environment replay={replay} playhead={playhead} info={info} map={map} />
      <Terrain map={map} info={info} replay={replay} />
      {options.showVegetation && <Vegetation map={map} info={info} replay={replay} />}
      <Units replay={replay} playhead={playhead} info={info} showLabels={options.showLabels} />
      <Effects replay={replay} playhead={playhead} info={info} />
      {options.showSectors && <SectorGrid info={info} replay={replay} playhead={playhead} />}
      <OrbitControls makeDefault maxPolarAngle={Math.PI / 2.15} minDistance={150} maxDistance={9000} target={[0, 150, 0]} />
    </Canvas>
  );
}
