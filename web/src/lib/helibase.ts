// The helibase layout (V3b, D192): one place that says where its pads are, so Logistics.tsx draws them and Units.tsx
// parks each helicopter on its own pad.
//
// The base is turned to the wind the episode starts with (its first frame): the pads stand in one row across the
// wind, so each helicopter lands and takes off into the wind without flying over another one, and the hangar, fuel
// bowser and water tank stand behind the row, downwind, out of the departure path. Local frame of the base: −Z = into
// the wind (where the helicopters face), +X = to their right.
//
// Truth: the simulator records every helicopter at the base point itself (meta.heli_base). Pad k is drawn
// (k − 1) × PAD_SPACING_M across the wind from that point, so a parked helicopter is ≤ 22 m from its record (within one
// 30 m cell, the truth check's rule). Pad spacing 22 m = the rotor (14.6 m) + 7.4 m between turning rotor tips, half a
// rotor diameter (🔴 viewer assumption, docs/knowledge/assumptions.md; the limit is the one-cell truth rule).

import type { MapFile } from "./data";
import type { Replay } from "./replay";

export const PAD_SPACING_M = 22; // 🔴 also Units.tsx SPREAD_M.heli
export const PAD_COUNT = 3; // one per helicopter slot (v2 fleet: up to 3 helicopters)
export const PAD_M = 15; // landing deck side (TLOF ≥ 0.83 × rotor D = 12.1 m) 🔴
export const DECK_H_M = 0.3; // the deck's height above the hardstand 🔴

export interface HelibaseLayout {
  x: number; // episode metres: the recorded base point
  y: number;
  heading: number; // track heading the helicopters face (into the wind; 0 = south, π/2 = east, lib/tracks.ts)
  turn: number; // world rotation.y of the base's local frame (local −Z = into the wind)
  windFrom: number; // degrees, meteorological (the episode's first frame)
}

/** The base layout of an episode, or null without a helibase. */
export function helibaseLayout(map: MapFile, replay: Replay): HelibaseLayout | null {
  const hb = map.meta.heli_base;
  if (!hb) return null;
  const windFrom = replay.frames[0]?.wind?.dir ?? 270;
  // Facing into the wind = pointing to where it comes from: (sin D, −cos D) in episode x/y = track heading π − D.
  const heading = Math.PI - (windFrom * Math.PI) / 180;
  return { x: hb[0], y: hb[1], heading, turn: heading + Math.PI, windFrom };
}

/** A point of the base's local frame (lx right of the row, lz behind it) in episode metres. */
export function baseToEpisode(l: HelibaseLayout, lx: number, lz: number): [number, number] {
  // Same turn as the models (rotation.y = turn): world x = lx cos t + lz sin t, world z = −lx sin t + lz cos t.
  const c = Math.cos(l.turn);
  const s = Math.sin(l.turn);
  return [l.x + lx * c + lz * s, l.y - lx * s + lz * c];
}

/** Local x of pad k (0 … PAD_COUNT − 1): the row is centred on the base point. */
export const padX = (k: number) => (k - (PAD_COUNT - 1) / 2) * PAD_SPACING_M;
