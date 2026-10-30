// The commander's decision at any moment of the replay, for the decision log panel (VIEWER_V2_GUIDE).
//
// Format v2 records it: on every decision minute `frame.decision.units[]` has, per unit, its order, whether it is new,
// its target, ETA and a short reason code. Files from before Phase 4g have no `decision`; their frames still carry
// each unit's current order, so the log shows the orders at each decision minute and which ones changed — and says
// that the reason, target and ETA were not recorded. Nothing is guessed.

import { DECISION_EVERY_MIN } from "../contract";
import type { DecisionEntry } from "./episode";
import type { Replay } from "./replay";

export interface Decision {
  frame: number; // frame index of the decision minute
  t: number; // sim-minute
  k: number; // decision number (0 = the first, at t = 0)
  units: DecisionEntry[];
  recorded: boolean; // false = read from the frames' orders (no reason / target / ETA in the file)
}

const sameOrder = (a: [number, string], b: [number, string]) => a[0] === b[0] && a[1] === b[1];

/** The latest decision at or before frame `frame` (null before the first one). */
export function decisionAt(replay: Replay, frame: number): Decision | null {
  const frames = replay.frames;
  const recorded = frames.some((fr) => fr.decision); // a v2 file: only the recorded decisions count
  for (let i = Math.min(frame, frames.length - 1); i >= 0; i--) {
    const f = frames[i];
    if (f.decision) return { frame: i, t: f.t, k: f.decision.k, units: f.decision.units, recorded: true };
    if (!recorded && f.t % DECISION_EVERY_MIN === 0) {
      // The previous decision minute's orders tell which orders are new.
      const prev = frames.slice(0, i).reverse().find((fr) => fr.t % DECISION_EVERY_MIN === 0);
      const units = f.units.map((u, ui) => ({ id: u.id, order: u.order, new_order: prev ? !sameOrder(prev.units[ui].order, u.order) : true }));
      return { frame: i, t: f.t, k: Math.round(f.t / DECISION_EVERY_MIN), units, recorded: false };
    }
  }
  return null;
}
