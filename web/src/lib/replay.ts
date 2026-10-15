// Replay engine: turns the sparse frame diffs of an episode into the full cell state at any frame.
//
// Frames only list the cells that changed (PROJECT.md §10.2). Playing forward we apply diffs one by
// one; to scrub backwards fast we keep a full copy of the state every KEYFRAME_EVERY frames and
// replay from the nearest one. Lives outside React state: the 3D scene reads it inside useFrame.
//
// Fire timing (VIEWER_BRIEF V5): from the same diffs we also keep, per cell, the minute it first ignited and the
// minute it first stopped BURNING (burned out, or put out by water), so the scene can draw a continuous front and tell
// flaming from smouldering cells (lib/fireTiming.ts).

import { CELL_STATES, MAP_CELLS, type EpisodeFile, type EpisodeFrame } from "../contract";
import { flamingMinutes } from "./fireTiming";
import type { FrameSource } from "./frameSource";

const KEYFRAME_EVERY = 20;
export const STATE_CODE: Record<string, number> = Object.fromEntries(CELL_STATES.map((s, i) => [s, i]));

/** The ReplaySource of lib/frameSource.ts: a whole recorded episode. */
export class Replay implements FrameSource {
  readonly complete = true;
  readonly frames: EpisodeFrame[];
  readonly startHour: number;
  readonly config: Record<string, unknown>; // episode header config (scenario, fleet, crew routing)
  readonly state = new Uint8Array(MAP_CELLS * MAP_CELLS); // current cell states
  /** Cells changed by the last seek (for incremental tree updates); null = everything changed. */
  changed: number[] | null = null;
  version = 0; // bumps whenever `state` changes
  /** Number of BURNING cells at each frame (for the side panel; independent of `state`). */
  readonly burningAt: Int32Array;
  /** Minute each cell first became BURNING (−1 = never in this episode). */
  readonly igniteT: Float32Array;
  /** Minute each cell first stopped BURNING after igniting (Infinity = still burning at the end). */
  readonly leaveT: Float32Array;
  /** Flaming minutes per cell (from its land cover). */
  readonly flameMin: Float32Array;
  /** Frame index → cells whose flaming ends at that frame (they turn smouldering), for incremental restyling. */
  private smoulderAt = new Map<number, number[]>();
  private current = -1;
  private keyframes = new Map<number, Uint8Array>();
  private base: Uint8Array;

  constructor(episode: EpisodeFile, nonfuel: Uint8Array, landcover?: ArrayLike<number>) {
    this.frames = episode.frames;
    this.startHour = episode.header.start_hour;
    this.config = episode.header.config ?? {};
    this.base = new Uint8Array(MAP_CELLS * MAP_CELLS);
    for (let i = 0; i < nonfuel.length; i++) this.base[i] = nonfuel[i] ? STATE_CODE.NONFUEL : STATE_CODE.UNBURNED;
    // Build keyframes once (cheap: ~360 frames × a few dozen diffs).
    const s = this.base.slice();
    this.burningAt = new Int32Array(this.frames.length);
    const n = MAP_CELLS * MAP_CELLS;
    this.igniteT = new Float32Array(n).fill(-1);
    this.leaveT = new Float32Array(n).fill(Infinity);
    this.flameMin = Float32Array.from({ length: n }, (_, i) => flamingMinutes(landcover ? landcover[i] : -1));
    let burning = 0;
    this.frames.forEach((frame, i) => {
      for (const [idx, name] of frame.fire) {
        const code = STATE_CODE[name];
        if (code === STATE_CODE.BURNING && this.igniteT[idx] < 0) this.igniteT[idx] = frame.t;
        else if (s[idx] === STATE_CODE.BURNING && this.igniteT[idx] >= 0 && this.leaveT[idx] === Infinity) this.leaveT[idx] = frame.t;
        burning += (code === STATE_CODE.BURNING ? 1 : 0) - (s[idx] === STATE_CODE.BURNING ? 1 : 0);
        s[idx] = code;
      }
      this.burningAt[i] = burning;
      if (i % KEYFRAME_EVERY === 0) this.keyframes.set(i, s.slice());
    });
    // Frame at which each cell's flaming time is over (frames come every minute: frame index ≈ t).
    for (let c = 0; c < n; c++) {
      if (this.igniteT[c] < 0) continue;
      const end = this.igniteT[c] + this.flameMin[c];
      if (end >= this.leaveT[c]) continue; // went out (or was put out) while still flaming
      const f = this.frames.findIndex((fr) => fr.t >= end);
      if (f < 0) continue;
      const list = this.smoulderAt.get(f) ?? [];
      list.push(c);
      this.smoulderAt.set(f, list);
    }
    this.seek(0);
  }

  get length(): number {
    return this.frames.length;
  }

  /** Integer frame that `state` currently shows. */
  get frame(): number {
    return this.current;
  }

  /** Bring `state` to frame `index` (integer). Returns true if anything changed. */
  seek(index: number): boolean {
    const target = Math.max(0, Math.min(this.frames.length - 1, Math.floor(index)));
    if (target === this.current) return false;
    if (target === this.current + 1) {
      const diffs = this.frames[target].fire;
      for (const [idx, name] of diffs) this.state[idx] = STATE_CODE[name];
      this.changed = diffs.map(([idx]) => idx).concat(this.smoulderAt.get(target) ?? []);
    } else {
      const key = target - (target % KEYFRAME_EVERY);
      this.state.set(this.keyframes.get(key)!);
      for (let i = key + 1; i <= target; i++) for (const [idx, name] of this.frames[i].fire) this.state[idx] = STATE_CODE[name];
      this.changed = null;
    }
    this.current = target;
    this.version++;
    return true;
  }

  /** Sim minutes since ignition at a fractional frame position (continuous between frames). */
  timeAt(position: number): number {
    const i = Math.max(0, Math.min(this.frames.length - 1, Math.floor(position)));
    const j = Math.min(this.frames.length - 1, i + 1);
    return this.frames[i].t + (this.frames[j].t - this.frames[i].t) * (position - i);
  }

  /** Is this BURNING cell past its flaming time at the current frame (smouldering, kept alive by the D2 rule)? */
  smouldering(cell: number): boolean {
    if (this.state[cell] !== STATE_CODE.BURNING || this.igniteT[cell] < 0) return false;
    return this.frames[this.current].t - this.igniteT[cell] >= this.flameMin[cell];
  }

  /** Sim clock (hours, 0–24) at a fractional frame position. */
  hourAt(position: number): number {
    const i = Math.max(0, Math.min(this.frames.length - 1, Math.floor(position)));
    return (this.startHour + this.frames[i].t / 60 + (position - i) / 60) % 24;
  }
}

/** Linear interpolation of a unit's position between two frames (smooth motion between sim minutes). */
export function unitPosition(frames: EpisodeFrame[], unitIndex: number, position: number): { x: number; y: number } {
  const i = Math.max(0, Math.min(frames.length - 1, Math.floor(position)));
  const j = Math.min(frames.length - 1, i + 1);
  const a = frames[i].units[unitIndex];
  const b = frames[j].units[unitIndex];
  const f = position - i;
  return { x: a.x + (b.x - a.x) * f, y: a.y + (b.y - a.y) * f };
}
