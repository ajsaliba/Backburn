// "Unit paths" layer (VIEWER_PLAN V1): where every unit has been so far, straight from the episode.
//
// One line per unit through its RECORDED points: the per-minute `path` of format v2 (road cells for trucks, points
// with height for aircraft), or the 1-minute positions in older files. Nothing is routed or smoothed here; the line
// grows with the playhead (a draw range, no geometry rebuilt while playing). Ground units lie on the terrain,
// aircraft at their recorded height above the ground.

import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { UNIT_COLORS } from "../lib/colors";
import type { Replay } from "../lib/replay";
import { SYMBOL_LAYER } from "../lib/selection";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

const LIFT_M = 2.5; // above the ground, so the terrain does not hide the line

interface Props {
  replay: Replay;
  info: TerrainInfo;
  playhead: React.MutableRefObject<Playhead>;
}

export default function UnitPaths({ replay, info, playhead }: Props) {
  const lines = useMemo(() => {
    return replay.frames[0].units.map((first, ui) => {
      const xyz: number[] = [];
      const upTo: number[] = []; // points of the line up to and including each frame
      const add = (x: number, y: number, agl = 0) => xyz.push(toWorldX(info, x), groundY(info, x, y) + agl + LIFT_M, toWorldZ(info, y));
      replay.frames.forEach((frame, f) => {
        const u = frame.units[ui];
        if (f > 0 && u.path?.length) for (const p of u.path) add(p[0], p[1], p[2] ?? 0);
        else add(u.x, u.y);
        upTo.push(xyz.length / 3);
      });
      const geometry = new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(xyz, 3));
      const material = new THREE.LineBasicMaterial({ color: UNIT_COLORS[first.type], transparent: true, opacity: 0.85, depthTest: false });
      const line = new THREE.Line(geometry, material);
      line.frustumCulled = false;
      line.renderOrder = 4;
      line.layers.set(SYMBOL_LAYER); // a map symbol: the sensor camera does not see it
      return { line, upTo };
    });
  }, [replay, info]);

  useEffect(
    () => () =>
      lines.forEach(({ line }) => {
        line.geometry.dispose();
        (line.material as THREE.Material).dispose();
      }),
    [lines],
  );

  useFrame(() => {
    const frame = Math.min(Math.floor(playhead.current.position), replay.frames.length - 1);
    for (const { line, upTo } of lines) line.geometry.setDrawRange(0, upTo[frame]);
  });

  return (
    <group>
      {lines.map(({ line }, k) => (
        <primitive key={k} object={line} />
      ))}
    </group>
  );
}
