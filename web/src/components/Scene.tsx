// The 3D canvas: camera + navigation + every scene layer.

import { PerformanceMonitor } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { memo, useMemo } from "react";
import * as THREE from "three";
import type { CameraBus } from "../lib/camera";
import type { MapFile } from "../lib/data";
import { FLAGS, reactCommits } from "../lib/perf";
import { AUTO_BOUNDS, QUALITY, type Quality } from "../lib/quality";
import type { Replay } from "../lib/replay";
import { makeTerrainInfo } from "../lib/terrain";
import CameraRig from "./CameraRig";
import Director, { type Playhead } from "./Director";
import Effects from "./Effects";
import Environment from "./Environment";
import Fire from "./Fire";
import Logistics from "./Logistics";
import PerfProbe from "./PerfProbe";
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
  quality: Quality | "auto"; // Display menu; "auto" = picked by PerformanceMonitor
}

interface Props {
  map: MapFile;
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  options: SceneOptions;
  bus: CameraBus;
  hover: React.RefObject<HTMLDivElement>;
  onTick: (frame: number) => void;
  level: Quality; // the preset in use (options.quality, or the auto pick)
  onAuto?: { decline: () => void; incline: () => void }; // only in auto mode
  onContextLost: (lost: boolean) => void; // GPU reset: App shows a message (VIEWER_BRIEF V1)
}

// memo: the HUD re-renders App a few times per second; with stable props the 3D tree is NOT re-rendered by it
// (Phase 7 target: 0 React commits inside the canvas during playback — per-frame work happens in useFrame).
export default memo(function Scene({ map, replay, playhead, options, bus, hover, onTick, level, onAuto, onContextLost }: Props) {
  const q = QUALITY[level];
  if (FLAGS.perf) reactCommits.scene += 1; // ?perf=1: how often the 3D tree re-renders (dev StrictMode counts twice)
  const info = useMemo(() => makeTerrainInfo(map, options.exaggeration), [map, options.exaggeration]);
  const labels = options.showLabels && FLAGS.labels; // URL flags (lib/perf.ts) can only switch layers off
  return (
    <Canvas
      shadows={FLAGS.shadows && q.shadows && (FLAGS.shadowType ?? true)}
      camera={{ position: [0, 2600, 3400], fov: 42, near: 2, far: 40000 }}
      dpr={FLAGS.dpr ?? q.dpr}
      gl={{ toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 0.9, powerPreference: "high-performance" }}
      onCreated={({ gl }) => {
        // If the GPU driver resets, the browser drops the WebGL context: say so instead of showing a frozen image.
        // three.js calls preventDefault() on "lost", so the browser may restore the context; we then hide the note.
        gl.domElement.addEventListener("webglcontextlost", () => onContextLost(true));
        gl.domElement.addEventListener("webglcontextrestored", () => onContextLost(false));
      }}
    >
      <Director replay={replay} playhead={playhead} onTick={onTick} />
      <Environment replay={replay} playhead={playhead} info={info} map={map} />
      <Terrain map={map} info={info} replay={replay} bus={bus} hover={hover} playhead={playhead} />
      {onAuto && <PerformanceMonitor bounds={() => AUTO_BOUNDS} onDecline={onAuto.decline} onIncline={onAuto.incline} />}
      {FLAGS.world && <World map={map} info={info} trees={q.worldTrees} />}
      <Logistics map={map} info={info} replay={replay} playhead={playhead} showLabels={labels} />
      {options.showVegetation && FLAGS.trees && <Vegetation map={map} info={info} replay={replay} maxTrees={q.maxTrees} treeShadows={q.treeShadows} />}
      {FLAGS.flames && <Fire map={map} info={info} replay={replay} playhead={playhead} />}
      <Units map={map} replay={replay} playhead={playhead} info={info} bus={bus} showLabels={labels} />
      <Effects replay={replay} playhead={playhead} info={info} />
      {options.showSectors && <SectorGrid info={info} replay={replay} playhead={playhead} />}
      <CameraRig info={info} replay={replay} bus={bus} />
      {options.bloom && q.bloom && FLAGS.bloom && <PostFx />}
      {FLAGS.perf && <PerfProbe level={level} />}
    </Canvas>
  );
});
