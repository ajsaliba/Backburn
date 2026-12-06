// The 3D canvas: camera + navigation + every scene layer.

import { PerformanceMonitor } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";
import { memo, useMemo, useRef } from "react";
import * as THREE from "three";
import { loadGroundDetail } from "../lib/groundMaterial";
import type { CameraBus } from "../lib/camera";
import type { MapFile } from "../lib/data";
import { FLAGS, reactCommits } from "../lib/perf";
import { AUTO_BOUNDS, QUALITY, type Quality } from "../lib/quality";
import type { Replay } from "../lib/replay";
import { makeTerrainInfo } from "../lib/terrain";
import { buildTracks } from "../lib/tracks";
import { stationSpot } from "../lib/waterPoints";
import { SCENE_WATER } from "../lib/probe";
import CameraRig from "./CameraRig";
import IgnitionMarker from "./IgnitionMarker";
import Director, { type Playhead } from "./Director";
import Effects from "./Effects";
import Environment from "./Environment";
import Fire from "./Fire";
import FireLines from "./FireLines";
import { FireHistory, Peaks } from "./FireHistory";
import Logistics from "./Logistics";
import PerfProbe from "./PerfProbe";
import PostFx from "./PostFx";
import Roads from "./Roads";
import SectorGrid from "./SectorGrid";
import BrainOverlay from "./BrainOverlay";
import SensorView from "./SensorView";
import type { SensorMode } from "../lib/selection";
import { TOPO } from "../lib/mapMode";
import { useThree } from "@react-three/fiber";
import { useEffect } from "react";
import Terrain from "./Terrain";
import UnitPaths from "./UnitPaths";
import Units from "./Units";
import UnitShadows from "./UnitShadows";
import RenderPump from "./RenderPump";
import { setLayers, type ColourLayer } from "../lib/layers";
import WindFlow from "./WindFlow";
import Vegetation from "./Vegetation";
import WaterFx from "./WaterFx";
import World from "./World";

export interface SceneOptions {
  exaggeration: number;
  brain?: boolean; // Brain mode (D241): the explained unit's sector probabilities + every unit's order arc
  showSectors: boolean;
  showHistory: boolean; // perimeter isochrones, spread path, ignitions (D128)
  showPeaks: boolean;
  map2d: boolean; // 2D topographic map mode (D130)
  showWind: boolean; // wind streamlines (D131)
  showLabels: boolean;
  showVegetation: boolean;
  bloom: boolean;
  quality: Quality | "auto"; // Display menu; "auto" = picked by PerformanceMonitor
  // VIEWER_PLAN V1: the truth view and the layer toggles
  truth: boolean; // the raw truth view covers the 3D / 2D view
  truthInset: boolean; // a small truth view in the corner of the 3D / 2D view
  colour: ColourLayer; // normal, or the heat / arrival colour layer
  showWet: boolean;
  showFirebreaks: boolean;
  showRoads: boolean;
  showPaths: boolean; // every unit's recorded path so far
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
  sensor: SensorMode; // followed aircraft's camera picture (D129)
}

// memo: the HUD re-renders App a few times per second; with stable props the 3D tree is NOT re-rendered by it
// (Phase 7 target: 0 React commits inside the canvas during playback — per-frame work happens in useFrame).
export default memo(function Scene({ map, replay, playhead, options, bus, hover, onTick, level, onAuto, onContextLost, sensor }: Props) {
  const q = QUALITY[level];
  // V6: a canvas being unmounted (episode switch) loses its context on purpose (R3F forceContextLoss): not a GPU reset.
  const unmounting = useRef(false);
  useEffect(() => () => void (unmounting.current = true), []);
  if (FLAGS.perf) reactCommits.scene += 1; // ?perf=1: how often the 3D tree re-renders (dev StrictMode counts twice)
  // Each Civil Defence station stands on a levelled pad (V2 2026-11-15: on a slope the building floated on one side).
  const stations = replay.header.places?.stations;
  const info = useMemo(
    () => makeTerrainInfo(map, options.exaggeration, (stations ?? []).map((st) => stationSpot(map, st.x, st.y))),
    [map, options.exaggeration, stations],
  );
  loadGroundDetail(); // the ground's material textures, once (lib/groundMaterial.ts)
  // Built once per episode / relief setting: every unit's smooth track (Units draws them, WaterFx aims from them).
  const tracks = useMemo(() => buildTracks(replay, info, map), [replay, info, map]);
  SCENE_WATER.tracks = tracks; // the draw check reads the drop hovers (lib/probe.ts)
  const labels = options.showLabels && FLAGS.labels && !options.truth; // the truth view covers the scene: no labels over it // URL flags (lib/perf.ts) can only switch layers off
  const flat = options.map2d;
  const glow = options.bloom && q.bloom && FLAGS.bloom && !flat;
  TOPO.uMap.value = flat ? 1 : 0;
  TOPO.uExag.value = info.exaggeration;
  TOPO.uMinElev.value = info.minElev;
  TOPO.uHalf.value = info.half;
  setLayers({ colour: options.colour, wet: options.showWet, firebreaks: options.showFirebreaks });
  return (
    <Canvas
      shadows={FLAGS.shadows && q.shadows && (FLAGS.shadowType ?? true)}
      camera={{ position: [0, 2600, 3400], fov: 42, near: 2, far: 40000 }}
      dpr={FLAGS.dpr ?? q.dpr}
      gl={{ toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 0.9, powerPreference: "high-performance" }}
      onCreated={({ gl }) => {
        // If the GPU driver resets, the browser drops the WebGL context: say so instead of showing a frozen image.
        // three.js calls preventDefault() on "lost", so the browser may restore the context; we then hide the note.
        gl.domElement.addEventListener("webglcontextlost", () => !unmounting.current && onContextLost(true));
        gl.domElement.addEventListener("webglcontextrestored", () => onContextLost(false));
      }}
    >
      <Director replay={replay} playhead={playhead} onTick={onTick} />
      {!FLAGS.perf && <RenderPump playhead={playhead} bus={bus} />}
      <Environment replay={replay} playhead={playhead} info={info} map={map} />
      <Terrain map={map} info={info} replay={replay} bus={bus} hover={hover} playhead={playhead} />
      {options.showRoads && <Roads map={map} info={info} />}
      {!flat && <FireLines replay={replay} info={info} playhead={playhead} />}
      {onAuto && <PerformanceMonitor bounds={() => AUTO_BOUNDS} onDecline={onAuto.decline} onIncline={onAuto.incline} />}
      {FLAGS.world && (
        <World
          map={map}
          info={info}
          replay={replay}
          trees={q.worldTrees && !flat}
          vegetation={options.showVegetation && FLAGS.trees && !flat}
          detailM={q.worldDetailM}
          detailTrees={q.worldDetailTrees}
          treeShadows={q.treeShadows}
        />
      )}
      <Logistics map={map} info={info} replay={replay} playhead={playhead} showLabels={labels} tracks={tracks} />
      {options.showVegetation && FLAGS.trees && !flat && <Vegetation map={map} info={info} replay={replay} maxTrees={q.maxTrees} treeShadows={q.treeShadows} nearM={q.modelTreesM} />}
      {FLAGS.flames && !flat && <Fire map={map} info={info} replay={replay} playhead={playhead} />}
      <IgnitionMarker bus={bus} />
      {FLAGS.shadows && q.shadows && FLAGS.unitShadows && <UnitShadows bus={bus} enabled={!flat} />}
      <Units map={map} replay={replay} playhead={playhead} info={info} bus={bus} showLabels={labels} tracks={tracks} />
      <WaterFx replay={replay} playhead={playhead} info={info} tracks={tracks} />
      <Effects replay={replay} playhead={playhead} info={info} />
      {options.showHistory && FLAGS.history && !options.truth && <FireHistory replay={replay} info={info} playhead={playhead} />}
      {options.showPeaks && labels && <Peaks info={info} />}
      {options.showWind && <WindFlow replay={replay} info={info} playhead={playhead} />}
      {options.showPaths && <UnitPaths replay={replay} info={info} playhead={playhead} />}
      {options.showSectors && <SectorGrid info={info} replay={replay} playhead={playhead} />}
      {options.brain && <BrainOverlay info={info} replay={replay} playhead={playhead} />}
      <CameraRig info={info} replay={replay} bus={bus} map2d={flat} />
      <ToneMap flat={flat} />
      {glow && <PostFx />}
      <SensorView bus={bus} info={info} mode={flat ? "off" : sensor} postFx={glow} />
      {FLAGS.perf && <PerfProbe level={level} />}
    </Canvas>
  );
});

/** The 2D map writes display colours: tone mapping off while it is shown (three recompiles the materials once). */
function ToneMap({ flat }: { flat: boolean }) {
  const gl = useThree((s) => s.gl);
  useEffect(() => {
    gl.toneMapping = flat ? THREE.NoToneMapping : THREE.ACESFilmicToneMapping;
  }, [gl, flat]);
  return null;
}
